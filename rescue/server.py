"""Local-only dashboard API. Model calls run in background jobs, never the HTTP thread."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import copy
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import uuid


def public_export(value):
    """Remove local approval capabilities from shareable evidence."""
    if isinstance(value, dict):
        return {k: public_export(v) for k, v in value.items() if k not in {'approval_token', 'api_key', 'csrf_token'}}
    if isinstance(value, list):
        return [public_export(v) for v in value]
    return value


def create_server(project_root: Path, *, service=None, port=8765, executor_name='python'):
    project_root = Path(project_root).resolve()
    if service is None:
        from .engine import RescueService
        service = RescueService(project_root)
    web_root = Path(__file__).resolve().parent.parent / 'web'
    csrf = secrets.token_urlsafe(32)
    jobs, guard = {}, threading.Lock()
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='gbw')

    def submit_job(function, *args):
        job_id = uuid.uuid4().hex
        with guard:
            if sum(j['status'] == 'running' for j in jobs.values()) >= 4:
                raise ValueError('The laboratory is busy. Wait for the current investigation.')
            jobs[job_id] = {'status': 'running', 'result': None}

        def work():
            try:
                result = function(*args)
                status = 'done'
            except Exception as exc:
                # Never echo provider bodies, environment values or exception representations into the UI.
                result = {'status': 'error', 'error': {'code': type(exc).__name__, 'message': 'Operation failed. Inspect the saved run evidence or check service configuration.'}}
                status = 'error'
            with guard:
                jobs[job_id] = {'status': status, 'result': result}
                completed = [key for key, val in jobs.items() if val['status'] != 'running']
                for key in completed[:-100]:
                    jobs.pop(key, None)

        pool.submit(work)
        return {'job_id': job_id}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def valid_host(self):
            return self.headers.get('Host', '') in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')

        def respond(self, payload, status=200, *, content_type='application/json; charset=utf-8', attachment=False):
            body = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
            if attachment:
                self.send_header('Content-Disposition', 'attachment; filename="greenbutwrong-evidence.json"')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.valid_host():
                return self.respond({'error': 'Unrecognized host'}, 403)
            path = urlsplit(self.path).path
            try:
                if path == '/api/status':
                    return self.respond({'name': 'GreenButWrong', 'csrf_token': csrf, 'sie_configured': bool(os.environ.get('SIE_API_KEY', '').strip()),
                                         'executor': executor_name, 'warehouse': 'PostgreSQL' if os.environ.get('GBW_POSTGRES_DSN') else 'SQLite',
                                         'airflow_url': os.environ.get('GBW_AIRFLOW_URL', 'http://127.0.0.1:18080'), 'cases': service.list_cases()})
                if path == '/api/runs':
                    runs = []
                    for file in sorted((project_root / 'runs').glob('*/run.json'), key=lambda f: f.stat().st_mtime, reverse=True)[:30]:
                        data = json.loads(file.read_text(encoding='utf-8'))
                        runs.append({key: data.get(key) for key in ('id', 'case_id', 'mode', 'status', 'created_at', 'elapsed_ms')})
                    return self.respond({'runs': runs})
                match = re.fullmatch(r'/api/jobs/([0-9a-f]{32})', path)
                if match:
                    with guard:
                        job = copy.deepcopy(jobs.get(match[1]))
                    return self.respond(job or {'error': 'Job not found'}, 200 if job else 404)
                match = re.fullmatch(r'/api/runs/([0-9a-f]{32})(/export)?', path)
                if match:
                    result = service.get(match[1])
                    return self.respond(public_export(result) if match[2] else result, attachment=bool(match[2]))
                assets = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css'}
                if path in assets:
                    file = web_root / assets[path]
                    return self.respond(file.read_bytes(), content_type=(mimetypes.guess_type(file.name)[0] or 'text/plain') + '; charset=utf-8')
                self.respond({'error': 'Not found'}, 404)
            except (KeyError, FileNotFoundError, ValueError):
                self.respond({'error': 'Run or resource not found'}, 404)
            except Exception:
                self.respond({'error': 'Unable to read the requested resource'}, 500)

        def do_POST(self):
            if not self.valid_host() or not secrets.compare_digest(self.headers.get('X-GBW-Token', ''), csrf):
                return self.respond({'error': 'Local request token required'}, 403)
            origin = self.headers.get('Origin')
            if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}'):
                return self.respond({'error': 'Origin rejected'}, 403)
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                return self.respond({'error': 'JSON required'}, 415)
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 16384:
                    return self.respond({'error': 'Invalid body size'}, 413)
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('Object required')
                path = urlsplit(self.path).path
                if path == '/api/runs':
                    case_id, mode = body.get('case_id'), body.get('mode', 'offline')
                    if case_id not in {c['id'] for c in service.list_cases()} or mode not in ('offline', 'live'):
                        raise ValueError('Choose a supported case and mode')
                    return self.respond(submit_job(service.prepare, case_id, mode), 202)
                match = re.fullmatch(r'/api/runs/([0-9a-f]{32})/(approve|reject|block)', path)
                if not match:
                    return self.respond({'error': 'Not found'}, 404)
                run_id, action = match.groups()
                if action == 'approve':
                    token = body.get('approval_token')
                    if not isinstance(token, str) or len(token) > 512:
                        raise ValueError('An exact approval token is required')
                    job = submit_job(service.approve, run_id, token)
                elif action == 'reject':
                    job = submit_job(service.reject, run_id)
                else:
                    job = submit_job(service.block_unsafe, run_id, 'TRUNCATE ALL TABLES')
                self.respond(job, 202)
            except (ValueError, TypeError, json.JSONDecodeError):
                self.respond({'error': 'Invalid request or laboratory busy'}, 400)
            except Exception:
                self.respond({'error': 'Unable to start operation'}, 500)

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.daemon_threads = True
    original_close = server.server_close

    def close():
        pool.shutdown(wait=False, cancel_futures=True)
        original_close()

    server.server_close = close
    return server
