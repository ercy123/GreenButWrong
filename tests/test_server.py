import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rescue.server import create_server


class StubService:
    def list_cases(self):
        return [{'id': 'business_date', 'title': 'Wrong business date'}]

    def prepare(self, case_id, mode='offline'):
        return {'id': 'a' * 32, 'case_id': case_id, 'mode': mode, 'status': 'awaiting_approval', 'approval_token': 'test-approval'}

    def get(self, run_id):
        return {'id': run_id, 'status': 'awaiting_approval', 'approval_token': 'test-approval', 'trace': []}

    def approve(self, run_id, approval_token):
        return {'id': run_id, 'status': 'verified' if approval_token == 'test-approval' else 'error'}

    def reject(self, run_id):
        return {'id': run_id, 'status': 'rejected'}

    def block_unsafe(self, run_id, action):
        return {'blocked': True, 'unchanged': True}


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = create_server(Path(self.tmp.name), service=StubService(), port=0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.token = self.fetch('/api/status')['csrf_token']

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def fetch(self, path, body=None, headers=None):
        data = None if body is None else json.dumps(body).encode()
        headers = headers or {}
        if body is not None:
            headers = {'Content-Type': 'application/json', 'X-GBW-Token': self.token, **headers}
        with urlopen(Request(self.url + path, data=data, headers=headers), timeout=3) as response:
            return json.load(response)

    def wait_for(self, job):
        for _ in range(100):
            result = self.fetch('/api/jobs/' + job['job_id'])
            if result['status'] != 'running':
                return result['result']
            time.sleep(0.01)
        self.fail('job did not finish')

    def test_prepare_and_exact_approval_http_flow(self):
        run = self.wait_for(self.fetch('/api/runs', {'case_id': 'business_date', 'mode': 'offline'}))
        result = self.wait_for(self.fetch('/api/runs/' + run['id'] + '/approve', {'approval_token': run['approval_token']}))
        self.assertEqual(result['status'], 'verified')

    def test_export_omits_local_approval_token(self):
        result = self.fetch('/api/runs/' + 'a' * 32 + '/export')
        self.assertNotIn('approval_token', result)

    def test_other_origin_cannot_mutate(self):
        with self.assertRaises(HTTPError) as raised:
            self.fetch('/api/runs', {'case_id': 'business_date'}, {'Origin': 'https://unrelated.example'})
        self.assertEqual(raised.exception.code, 403)
        raised.exception.close()

    def test_missing_token_cannot_mutate(self):
        self.token = ''
        with self.assertRaises(HTTPError) as raised:
            self.fetch('/api/runs', {'case_id': 'business_date'})
        self.assertEqual(raised.exception.code, 403)
        raised.exception.close()

    def test_bad_case_is_rejected(self):
        with self.assertRaises(HTTPError) as raised:
            self.fetch('/api/runs', {'case_id': '../../etc', 'mode': 'offline'})
        self.assertEqual(raised.exception.code, 400)
        raised.exception.close()


if __name__ == '__main__':
    unittest.main()
