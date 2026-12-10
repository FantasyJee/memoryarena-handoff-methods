"""Unpack the complete static snapshot and its terminal-failure supplement."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tarfile
import zstandard

NORMAL_REPO = Path(__file__).resolve().parents[1]
REPO = Path('\\\\?\\' + str(NORMAL_REPO)) if os.name == 'nt' else NORMAL_REPO


def extract(tar):
    for item in tar:
        parts = PurePosixPath(item.name).parts
        if (not parts or parts[0] != 'memoryarena-handoff-methods' or '..' in parts or
                '\\' in item.name or ':' in item.name or not (item.isfile() or item.isdir())):
            raise ValueError('Unexpected archive entry')
        if len(parts) > 1 and parts[1] not in {'snapshot', 'catalog', 'provenance'}:
            raise ValueError('Archive cannot overwrite repository tools or documentation')
        if len(parts) == 1:
            continue
        item.name = '/'.join(parts[1:])
        tar.extract(item, REPO)


def finalize_catalog():
    main = REPO / 'provenance/source-manifest.json'
    manifest = json.loads(main.read_text(encoding='utf-8'))
    supplement = json.loads((REPO / 'provenance/failure-supplement-source-manifest.json').read_text(encoding='utf-8'))
    entries = {e['path']: e for e in manifest['entries']}
    entries.update({e['path']: e for e in supplement['entries']})
    manifest['entries'] = sorted(entries.values(), key=lambda e: e['path'])
    main.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    failures = json.loads((REPO / 'catalog/terminal-failures.json').read_text(encoding='utf-8'))
    failure_branches = {x['branch_path'] for x in failures}
    counts = {}
    for path in (REPO / 'catalog/jobs').glob('*.json'):
        jobs = json.loads(path.read_text(encoding='utf-8'))
        for job in jobs:
            job['method_failure_present'] = job['branch_path'] in failure_branches
        counts[path.stem] = sum(j['method_failure_present'] for j in jobs)
        path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    path = REPO / 'catalog/runs.json'
    runs = json.loads(path.read_text(encoding='utf-8'))
    for run in runs:
        run['method_failures'] = counts[run['run_id']]
    path.write_text(json.dumps(runs, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return len(manifest['entries'])


def main():
    meta = json.loads((REPO / 'archives/manifest.json').read_text(encoding='utf-8'))
    for entry in meta['archives']:
        path = REPO / entry['path']
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256']:
            raise ValueError('Archive SHA mismatch: ' + entry['path'])
        if path.suffix == '.zst':
            with path.open('rb') as f, zstandard.ZstdDecompressor(max_window_size=256 * 1024 * 1024).stream_reader(f) as reader:
                with tarfile.open(fileobj=reader, mode='r|') as tar:
                    extract(tar)
        else:
            with tarfile.open(path) as tar:
                extract(tar)
    print(json.dumps({'status': 'unpacked', 'source_files': finalize_catalog(), 'model_calls': 0, 'judge_calls': 0}))


if __name__ == '__main__':
    main()
