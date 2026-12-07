"""Exercise the real dashboard HTTP API through approval and independent proof."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rescue.airflow import AirflowExecutor
from rescue.engine import RescueService
from rescue.server import create_server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--airflow', action='store_true')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='gbw-http-') as temp:
        runtime = ROOT if args.airflow else Path(temp)
        if args.airflow:
            os.environ.setdefault('GBW_POSTGRES_DSN', 'postgresql://airflow:airflow-local@127.0.0.1:55439/warehouse')
        else:
            os.environ.pop('GBW_POSTGRES_DSN', None)
        service = RescueService(runtime, executor=AirflowExecutor(ROOT) if args.airflow else None)
        server = create_server(runtime, service=service, port=0, executor_name='airflow' if args.airflow else 'python')
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f'http://127.0.0.1:{server.server_port}'
        token = ''

        def api(path, body=None):
            headers = {'Content-Type': 'application/json', 'Origin': origin, 'X-GBW-Token': token}
            request = Request(origin + path, headers=headers, data=None if body is None else json.dumps(body).encode())
            with urlopen(request, timeout=15) as response:
                return json.load(response)

        def job(path, body):
            identifier = api(path, body)['job_id']
            deadline = time.monotonic() + 240
            while time.monotonic() < deadline:
                result = api('/api/jobs/' + identifier)
                if result['status'] != 'running':
                    return result['result']
                time.sleep(0.2)
            raise AssertionError('HTTP job timed out')

        try:
            status = api('/api/status'); token = status['csrf_token']
            with urlopen(origin, timeout=3) as response:
                assert b'GreenButWrong' in response.read()
                assert "script-src 'self'" in response.headers['Content-Security-Policy']
            run = job('/api/runs', {'case_id': 'business_date', 'mode': 'offline'})
            assert run['status'] == 'awaiting_approval', run.get('error')
            assert run['baseline']['green_but_wrong']
            run = job('/api/runs/' + run['id'] + '/approve', {'approval_token': run['approval_token']})
            assert run['status'] == 'verified', run.get('error')
            assert run['verification']['passed'] and len(run['verification']['checks']) == 9
            blocked = job('/api/runs/' + run['id'] + '/block', {})
            assert blocked['safety']['decision'] == 'blocked'
            assert blocked['safety']['database_unchanged'] and blocked['safety']['config_unchanged']
            exported = api('/api/runs/' + run['id'] + '/export')
            assert 'approval_token' not in json.dumps(exported)
            assert all(not key.startswith('_') for key in exported)
            summary = {'status': 'passed', 'scope': 'real HTTP API -> engine -> executor -> database -> independent checks',
                       'executor': status['executor'], 'warehouse': status['warehouse'], 'run_id': run['id'],
                       'checks_passed': 9, 'unsafe_action': 'blocked', 'export_capabilities_removed': True,
                       'browser_visual_test': False}
            destination = ROOT / 'submission' / 'evidence' / 'http-smoke.json'
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(json.dumps(summary, indent=2), encoding='utf-8')
            print(json.dumps(summary, indent=2))
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=2)


if __name__ == '__main__':
    main()
