"""Run the fixed laboratory DAG through the real Airflow 3 public API."""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen


class AirflowExecutor:
    dag_id = 'greenbutwrong_orders'

    def __init__(self, project_root: Path, *, base_url: str | None = None,
                 username: str | None = None, password: str | None = None,
                 poll_interval: float = 1.0, timeout: float = 180.0):
        self.project_root = Path(project_root).resolve()
        self.base_url = (base_url or os.environ.get('GBW_AIRFLOW_URL', 'http://127.0.0.1:18080')).rstrip('/')
        parsed = urlparse(self.base_url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError('Airflow URL must be an HTTP(S) origin without credentials')
        self.username = username or os.environ.get('GBW_AIRFLOW_USER', 'admin')
        self.password = password or os.environ.get('GBW_AIRFLOW_PASSWORD', 'greenbutwrong-demo')
        self.poll_interval = poll_interval
        self.timeout = timeout
        self._token = None

    def _request(self, path: str, payload=None, *, authenticate=True):
        if authenticate and not self._token:
            token = self._request('/auth/token', {'username': self.username, 'password': self.password}, authenticate=False)
            self._token = token['access_token']
        headers = {'Accept': 'application/json'}
        if authenticate:
            headers['Authorization'] = 'Bearer ' + self._token
        data = None if payload is None else json.dumps(payload).encode('utf-8')
        if data is not None:
            headers['Content-Type'] = 'application/json'
        request = Request(self.base_url + path, data=data, headers=headers)
        try:
            with urlopen(request, timeout=min(self.timeout, 30)) as response:
                return json.loads(response.read(2_000_000))
        except HTTPError as exc:
            if exc.code == 401:
                self._token = None
            raise RuntimeError(f'Airflow API HTTP {exc.code} for {path}; inspect the local Airflow service') from None
        except (URLError, TimeoutError, OSError):
            raise RuntimeError('Airflow service is unavailable or timed out') from None

    def health(self):
        return self._request('/api/v2/monitor/health')

    def __call__(self, case_dir: Path):
        case_dir = Path(case_dir).resolve()
        run_id = case_dir.name
        if not re.fullmatch(r'[0-9a-f]{32}', run_id) or case_dir.parent != self.project_root / 'runs':
            raise ValueError('Only a validated laboratory run directory can be executed')
        start = time.monotonic()
        dag_run_id = 'gbw_' + run_id[:12] + '_' + uuid.uuid4().hex[:12]
        path = '/api/v2/dags/' + self.dag_id + '/dagRuns'
        # This POST is intentionally never automatically retried: ambiguous outcomes must not double-load.
        self._request(path, {'dag_run_id': dag_run_id, 'logical_date': None, 'conf': {'run_id': run_id}})
        run_path = path + '/' + quote(dag_run_id, safe='')
        state = 'queued'
        while time.monotonic() - start < self.timeout:
            snapshot = self._request(run_path)
            state = snapshot.get('state', 'unknown')
            if state in ('success', 'failed'):
                break
            time.sleep(self.poll_interval)
        else:
            raise RuntimeError('Airflow DAG execution timed out; inspect the existing DAG run before retrying')
        tasks = self._request(run_path + '/taskInstances')
        task_states = {row['task_id']: row.get('state') for row in tasks.get('task_instances', [])}
        result_file = case_dir / 'airflow-worker-result.json'
        worker_result = {}
        if result_file.is_file():
            worker_result = json.loads(result_file.read_text(encoding='utf-8'))
        return {
            'returncode': 0 if state == 'success' and all(s == 'success' for s in task_states.values()) and task_states else 1,
            'stdout': worker_result.get('stdout', json.dumps({'dag_state': state})),
            'stderr': worker_result.get('stderr', '' if state == 'success' else 'Airflow task failed'),
            'elapsed_ms': round((time.monotonic() - start) * 1000, 2),
            'executor': 'airflow', 'dag_id': self.dag_id, 'dag_run_id': dag_run_id,
            'dag_state': state, 'task_states': task_states,
            'airflow_url': self.base_url + '/dags/' + self.dag_id + '/runs/' + quote(dag_run_id, safe=''),
        }
