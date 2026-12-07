"""Paired catalog-order vs SIE-reranked runbook experiment; requires real SIE.

The input fixtures, planner model, tool definitions and top-three document budget
are identical. Alternate the order to reduce a systematic cold-start bias.
Each synthetic repair requires explicit --approve-lab opt-in.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import load_env
from rescue.airflow import AirflowExecutor
from rescue.engine import RescueService
from rescue.server import public_export


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approve-lab', action='store_true', help='Preapprove only the synthetic target-partition repairs')
    parser.add_argument('--airflow', action='store_true')
    parser.add_argument('--repeats', type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    load_env()
    if not args.approve_lab:
        parser.error('--approve-lab is required for this unattended experiment')
    if not os.environ.get('SIE_API_KEY', '').strip():
        parser.error('Set SIE_API_KEY in local .env; no offline or simulated comparison is produced')
    if os.environ.get('SIE_BASE_URL', 'https://api.superlinked.com').rstrip('/') != 'https://api.superlinked.com':
        parser.error('This measurement requires the actual SIE origin https://api.superlinked.com')
    executor = None
    if args.airflow:
        os.environ.setdefault('GBW_POSTGRES_DSN', 'postgresql://airflow:airflow-local@127.0.0.1:55439/warehouse')
        executor = AirflowExecutor(ROOT)
    rows = []
    evidence = []
    destination = ROOT / 'submission' / 'evidence' / 'ablation.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    settings = {'chat_model': os.environ.get('SIE_CHAT_MODEL', 'Qwen/Qwen3.8-27B-FP8'),
                'rerank_model': os.environ.get('SIE_RERANK_MODEL', 'Qwen/Qwen3-Reranker-4B'),
                'documents_per_plan': 3, 'repeats': args.repeats, 'temperature': 0,
                'executor': 'airflow' if args.airflow else 'python',
                'source': 'same deterministic fixture per paired case; no injected case name in model input'}
    for repeat in range(args.repeats):
        for case_index, case in enumerate(RescueService(ROOT).list_cases()):
            ordering = ('catalog', 'sie') if (repeat + case_index) % 2 == 0 else ('sie', 'catalog')
            for order in ordering:
                print(f"Pair {repeat + 1}: {case['id']} / {order}", flush=True)
                service = RescueService(ROOT, executor=executor, runbook_order=order)
                run = service.prepare(case['id'], 'live')
                if run['status'] == 'awaiting_approval':
                    run = service.approve(run['id'], run['approval_token'])
                requests = run.get('inference', {}).get('requests', [])
                token_values = [req['usage']['prompt_tokens'] for req in requests
                                if '/chat/completions' in req.get('endpoint', '') and 'prompt_tokens' in req.get('usage', {})]
                chat_requests = [req for req in requests if '/chat/completions' in req.get('endpoint', '')]
                rows.append({'repeat': repeat + 1, 'case_id': case['id'], 'runbook_order': order,
                             'run_id': run['id'], 'status': run['status'],
                             'verified': run.get('verification', {}).get('passed', False) if run.get('verification') else False,
                             'live_verified': run.get('inference', {}).get('live_verified', False),
                             'diagnosis_ms': run.get('metrics', {}).get('diagnosis_ms'),
                             'active_elapsed_ms': run.get('elapsed_ms'),
                             'chat_prompt_tokens': sum(token_values) if chat_requests and len(token_values) == len(chat_requests) else None,
                             'request_count': len(requests), 'error': run.get('error')})
                evidence.append(public_export(run))
                report = {'project': 'GreenButWrong', 'generated_at': datetime.now(timezone.utc).isoformat(),
                          'settings': settings, 'measurements': rows, 'runs': evidence,
                          'note': 'Paired controlled cases, not a general accuracy estimate. Null usage means the provider did not report a complete token measurement. First-call startup may affect latency.'}
                destination.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
                print(json.dumps(rows[-1]), flush=True)
    print(f'Evidence: {destination}')
    return 0 if all(row['verified'] and row['live_verified'] for row in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
