"""Verify source hashes and selected records, without any network or model call."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

REPO = Path(__file__).resolve().parents[1]
if os.name == 'nt':
    REPO = Path('\\\\?\\' + str(REPO))
PATTERNS = [re.compile(rb'-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----'),
            re.compile(rb'\b(?:sk-[A-Za-z0-9_-]{25,}|gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{30,})')]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def verify(repo):
    manifest = read(repo / 'provenance/source-manifest.json')
    errors = []
    suspicious = []
    scanned = set()
    all_entries = list(manifest['entries'])
    for name in ['local-reports-manifest.json', 'browsable-code-manifest.json']:
        all_entries += read(repo / 'provenance' / name)['entries']
    for entry in all_entries:
        path = repo / entry['path']
        if not path.is_file():
            errors.append({'path': entry['path'], 'error': 'missing'})
        else:
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != entry['sha256']:
                errors.append({'path': entry['path'], 'error': 'source_hash_mismatch'})
            if any(p.search(data) for p in PATTERNS):
                suspicious.append(entry['path'])
            scanned.add(entry['path'])
    for directory, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in {'.git', 'snapshot', '__pycache__'}]
        for name in names:
            path = Path(directory) / name
            relative = path.relative_to(repo).as_posix()
            if relative in scanned:
                continue
            if name.endswith('.env') or name.startswith(('id_rsa', 'id_ed25519')):
                suspicious.append(relative)
            elif any(p.search(path.read_bytes()) for p in PATTERNS):
                suspicious.append(relative)
    runs = []
    for cat in sorted((repo / 'catalog/jobs').glob('*.json')):
        jobs = read(cat)
        counts = {}
        for job in jobs:
            counts[job['transfer']] = counts.get(job['transfer'], 0) + 1
            root = repo / job['branch_path']
            for name in ['spec.json', 'config.json', 'cohort.json']:
                if not (root / name).is_file():
                    errors.append({'path': str(root / name), 'error': 'missing_job_input'})
            if job['outcome_present'] != (root / 'outcome.json').is_file():
                errors.append({'path': str(root), 'error': 'outcome_inventory_mismatch'})
            spec = read(root / 'spec.json')
            if (spec['task'], spec['chain_id'], spec['transfer'], spec['split']) != (job['task'], job['chain_id'], job['transfer'], job['split']):
                errors.append({'path': str(root), 'error': 'condition_identity_mismatch'})
        runs.append({'run_id': cat.stem, 'jobs': len(jobs), 'methods': counts})
    return {'status': 'passed' if not errors and not suspicious else 'failed',
            'source_files': len(manifest['entries']), 'source_bytes': sum(x['bytes'] for x in manifest['entries']),
            'errors': errors, 'credential_pattern_paths': suspicious, 'runs': runs,
            'model_calls': 0, 'judge_calls': 0}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = verify(REPO)
    text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.write_text(text, encoding='utf-8')
    print(text)
    sys.exit(0 if result['status'] == 'passed' else 1)
