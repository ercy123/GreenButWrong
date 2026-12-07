"""A real three-task pipeline whose green status does not guarantee correct data."""
from datetime import datetime, timezone
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from airflow.sdk import dag, task, get_current_context


def run_directory():
    conf = get_current_context()['dag_run'].conf or {}
    run_id = conf.get('run_id', '')
    if not isinstance(run_id, str) or not re.fullmatch(r'[0-9a-f]{32}', run_id):
        raise ValueError('A laboratory run_id is required')
    root = Path('/opt/greenbutwrong/runs').resolve()
    candidate = (root / run_id).resolve()
    if candidate.parent != root or not candidate.is_dir():
        raise ValueError('Run directory is outside the laboratory')
    return candidate


@dag(dag_id='greenbutwrong_orders', schedule=None,
     start_date=datetime(2026, 12, 1, tzinfo=timezone.utc), catchup=False,
     max_active_runs=1, tags=['GreenButWrong', 'data-quality'],
     description='All tasks can pass while the resulting business data is wrong.')
def orders_pipeline():
    @task
    def snapshot_source():
        directory = run_directory()
        source = directory / 'source.csv'
        with source.open(encoding='utf-8', newline='') as handle:
            rows = sum(1 for _ in csv.DictReader(handle))
        return {'source_rows': rows, 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest()}

    @task
    def load_partition(source_snapshot):
        directory = run_directory()
        env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'LC_ALL', 'GBW_POSTGRES_DSN')}
        process = subprocess.run([sys.executable, '-I', '/opt/greenbutwrong/rescue/worker.py'],
                                 cwd=directory, env=env, capture_output=True, text=True, timeout=45)
        result = {'returncode': process.returncode, 'stdout': process.stdout[-12000:], 'stderr': process.stderr[-4000:]}
        (directory / 'airflow-worker-result.json').write_text(json.dumps(result), encoding='utf-8')
        if process.returncode:
            raise RuntimeError('ETL worker failed; inspect the local run evidence')
        return {'process_exit': 0, 'observed_source_rows': source_snapshot['source_rows']}

    @task
    def publish_report(worker_status):
        # An intentionally ordinary pipeline success check. The independent agent verifier checks semantics.
        directory = run_directory()
        summary = {'published_at': datetime.now(timezone.utc).isoformat(), 'worker': worker_status,
                   'dag_run_id': get_current_context()['dag_run'].run_id,
                   'task_success_is_not_data_correctness': True}
        (directory / 'airflow-published.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        return summary

    publish_report(load_partition(snapshot_source()))


orders_pipeline()
