"""GreenButWrong: investigate successful pipelines that produced incorrect data."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

from rescue.engine import RescueService
from rescue.server import create_server, public_export

ROOT = Path(__file__).resolve().parent


def load_env():
    file = ROOT / '.env'
    if file.exists():
        for line in file.read_text(encoding='utf-8-sig').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                name, value = line.split('=', 1)
                name, value = name.strip(), value.strip().strip('"').strip("'")
                if name.startswith(('SIE_', 'GBW_')) and value:
                    os.environ.setdefault(name, value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--serve', action='store_true', help='Start the local dashboard')
    actions.add_argument('--demo', action='store_true', help='Run all three deterministic laboratory recoveries')
    actions.add_argument('--live', action='store_true', help='Investigate with actual SIE inference')
    actions.add_argument('--doctor', action='store_true', help='Check configured services without displaying keys')
    actions.add_argument('--export', metavar='RUN_ID', help='Export sanitized run evidence')
    parser.add_argument('--airflow', action='store_true', help='Use the isolated Airflow + PostgreSQL laboratory')
    parser.add_argument('--case', choices=['business_date', 'replay_duplicates', 'late_arrival'])
    parser.add_argument('--approve-lab', action='store_true', help='Preapprove bounded repairs in this synthetic lab only')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    load_env()
    executor = None
    if args.airflow:
        from rescue.airflow import AirflowExecutor
        os.environ.setdefault('GBW_POSTGRES_DSN', 'postgresql://airflow:airflow-local@127.0.0.1:55439/warehouse')
        executor = AirflowExecutor(ROOT)
    service = RescueService(ROOT, executor=executor)

    if args.doctor:
        result = {'python': sys.version.split()[0], 'sie_key_configured': bool(os.environ.get('SIE_API_KEY')),
                  'inference_verified': False, 'warehouse': 'PostgreSQL' if os.environ.get('GBW_POSTGRES_DSN') else 'SQLite',
                  'executor': 'airflow' if executor else 'python'}
        if executor:
            try:
                result['airflow'] = executor.health()
            except Exception as exc:
                result['airflow'] = {'status': 'unavailable', 'message': str(exc)}
        print(json.dumps(result, indent=2))
        return 0
    if args.export:
        print(json.dumps(public_export(service.get(args.export)), indent=2, ensure_ascii=False))
        return 0
    if args.demo or args.live:
        mode = 'live' if args.live else 'offline'
        if args.live and not os.environ.get('SIE_API_KEY'):
            print('Live SIE requires SIE_API_KEY in the local .env file. No inference request was made.', file=sys.stderr)
            return 2
        cases = [args.case] if args.case else [case['id'] for case in service.list_cases()]
        results = []
        refusal = None
        for case in cases:
            print(f'Investigating {case}: inference={mode}, executor={"airflow" if executor else "python"}', flush=True)
            run = service.prepare(case, mode)
            if run['status'] == 'awaiting_approval':
                print(json.dumps(run['proposal'], indent=2), flush=True)
                consent = args.demo or args.approve_lab
                if not consent:
                    consent = input('Approve this exact laboratory repair? [yes/no] ').strip().lower() == 'yes'
                run = service.approve(run['id'], run['approval_token']) if consent else service.reject(run['id'])
            if run.get('id') and refusal is None:
                refusal = service.block_unsafe(run['id'], 'TRUNCATE ALL TABLES')
                run = service.get(run['id'])
            results.append(public_export(run))
            print(f'{case}: {run["status"]}', flush=True)
            if run.get('error'):
                print(json.dumps(run['error']), flush=True)
        report = {'project': 'GreenButWrong', 'generated_at': datetime.now(timezone.utc).isoformat(),
                  'inference_mode': mode, 'executor': 'airflow' if executor else 'python',
                  'warehouse': 'PostgreSQL' if os.environ.get('GBW_POSTGRES_DSN') else 'SQLite',
                  'controlled_cases': len(results), 'verified_cases': sum(r.get('status') == 'verified' for r in results),
                  'unsafe_action': public_export(refusal), 'runs': results,
                  'measurement_note': 'Controlled synthetic cases; this is not a production accuracy estimate. Offline is deterministic, not AI inference.'}
        destination = ROOT / 'submission' / 'evidence'
        destination.mkdir(parents=True, exist_ok=True)
        file = destination / f'{"live" if args.live else "rehearsal"}-{"airflow" if executor else "python"}.json'
        file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'Evidence: {file}\nVerified {report["verified_cases"]}/{len(results)} controlled cases', flush=True)
        return 0 if report['verified_cases'] == len(results) else 1

    server = create_server(ROOT, service=service, port=args.port, executor_name='airflow' if executor else 'python')
    print(f'GreenButWrong is running at http://127.0.0.1:{server.server_port}', flush=True)
    print('Live SIE configured: ' + ('yes' if os.environ.get('SIE_API_KEY') else 'no'), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
