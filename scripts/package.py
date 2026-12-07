"""Build a reviewable submission archive using an explicit file allowlist."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOP_FILES = {'README.md', 'LICENSE', 'app.py', 'requirements.txt', 'requirements-materials.txt',
             '.gitignore', '.dockerignore', '.env.example', 'compose.yaml', 'Dockerfile.airflow',
             'start.cmd', 'start-local.cmd'}
DIRECTORIES = {'rescue', 'web', 'dags', 'infra', 'scripts', 'tests', 'docs', 'submission'}
EXCLUDE_PARTS = {'__pycache__', '.git', '.venv', 'tmp', 'runs', '.pytest_cache'}


def check_evidence(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key.startswith('_') or key in {'approval_token', 'api_key', 'csrf_token'}:
                raise ValueError('Private capability or internal state found in shareable evidence: ' + key)
            check_evidence(item)
    elif isinstance(value, list):
        for item in value:
            check_evidence(item)


def gather():
    files = []
    # Check against the participant's configured key without ever displaying it.
    configured_secret = b''
    local_env = ROOT / '.env'
    if local_env.exists():
        for line in local_env.read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('SIE_API_KEY='):
                value = line.split('=', 1)[1].strip().strip('"').strip("'")
                if len(value) >= 8:
                    configured_secret = value.encode('utf-8')
    for path in sorted(ROOT.rglob('*')):
        relative = path.relative_to(ROOT)
        if any(part in EXCLUDE_PARTS for part in relative.parts) or path.suffix in {'.pyc', '.log', '.zip'}:
            continue
        if not path.is_file() or path.name in {'.env', 'MANIFEST.json'}:
            continue
        if relative.parts[0] not in DIRECTORIES and str(relative) not in TOP_FILES:
            continue
        if path.is_symlink() or ROOT not in path.resolve().parents:
            raise ValueError('Archive files must stay in the project without symbolic links')
        if configured_secret and configured_secret in path.read_bytes():
            raise ValueError('Configured secret found in an allowlisted file. Publication stopped.')
        if relative.parts[:2] == ('submission', 'evidence') and path.suffix == '.json':
            check_evidence(json.loads(path.read_text(encoding='utf-8')))
        if path.name == '.env.example':
            for line in path.read_text(encoding='utf-8').splitlines():
                if line.startswith('SIE_API_KEY=') and line.split('=', 1)[1].strip():
                    raise ValueError('.env.example must not contain a key')
        files.append(path)
    required = ['README.md', 'LICENSE', 'app.py', 'rescue/engine.py', 'submission/SUBMISSION_EN.md',
                'submission/evidence/rehearsal-airflow.json']
    names = {p.relative_to(ROOT).as_posix() for p in files}
    if set(required) - names:
        raise ValueError('Required files missing: ' + str(set(required) - names))
    if 'Superlinked has permission to republish this project as an example.' not in (ROOT / 'README.md').read_text(encoding='utf-8'):
        raise ValueError('Required republish permission is missing')
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    files = gather()
    if args.check_only:
        print(f'Publication checks passed for {len(files)} allowlisted files. Local .env and runtime state excluded.')
        return
    manifest = {'project': 'GreenButWrong', 'files': [
        {'path': path.relative_to(ROOT).as_posix(), 'bytes': path.stat().st_size,
         'sha256': hashlib.sha256(path.read_bytes()).hexdigest()} for path in files]}
    manifest_path = ROOT / 'submission' / 'MANIFEST.json'
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    destination = ROOT.parent / 'GreenButWrong_Submission.zip'
    with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in files + [manifest_path]:
            archive.write(path, 'GreenButWrong/' + path.relative_to(ROOT).as_posix())
    # Validate the finalized archive after central-directory and file buffers are closed.
    with zipfile.ZipFile(destination, 'r') as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError('Archive checksum failed: ' + bad)
    print(json.dumps({'archive': str(destination), 'files': len(files) + 1,
                      'bytes': destination.stat().st_size,
                      'sha256': hashlib.sha256(destination.read_bytes()).hexdigest()}, indent=2))


if __name__ == '__main__':
    main()
