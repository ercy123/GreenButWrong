import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from rescue.airflow import AirflowExecutor


class AirflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.case = self.root / 'runs' / ('a' * 32)
        self.case.mkdir(parents=True)
        self.calls = []
        self.state = 'success'
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send_json(self, value):
                data = json.dumps(value).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                owner.calls.append((self.path, body))
                self.send_json({'access_token': 'local-test-token'} if self.path == '/auth/token' else {'dag_run_id': body['dag_run_id'], 'state': 'queued'})

            def do_GET(self):
                if self.path.endswith('/taskInstances'):
                    self.send_json({'task_instances': [{'task_id': 'load_partition', 'state': owner.state}]})
                else:
                    self.send_json({'state': owner.state})

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.runner = AirflowExecutor(self.root, base_url=f'http://127.0.0.1:{self.server.server_port}', poll_interval=0.01, timeout=2)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def test_triggers_real_dag_api_and_retains_task_proof(self):
        result = self.runner(self.case)
        self.assertEqual(result['returncode'], 0)
        self.assertEqual(result['executor'], 'airflow')
        self.assertEqual(result['task_states']['load_partition'], 'success')
        trigger = self.calls[1]
        self.assertEqual(trigger[0], '/api/v2/dags/greenbutwrong_orders/dagRuns')
        self.assertEqual(trigger[1]['conf']['run_id'], 'a' * 32)
        self.assertIsNone(trigger[1]['logical_date'])
        self.assertNotIn('local-test-token', json.dumps(result))

    def test_failed_dag_never_reports_worker_success(self):
        self.state = 'failed'
        result = self.runner(self.case)
        self.assertEqual(result['returncode'], 1)
        self.assertEqual(result['task_states']['load_partition'], 'failed')

    def test_path_escape_rejected_before_network(self):
        with self.assertRaises(ValueError):
            self.runner(self.root.parent / ('b' * 32))
        self.assertEqual(self.calls, [])

    def test_invalid_run_name_rejected_before_network(self):
        bad = self.root / 'runs' / 'not-a-run'
        bad.mkdir()
        with self.assertRaises(ValueError):
            self.runner(bad)
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
