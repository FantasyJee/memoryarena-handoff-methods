"""Export selected historical methods from storage; never run experiment code."""
import collections
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import tarfile
import time

BASE = Path('/data1/TY/new-model-old-habits')
STAMP = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
OUT = Path('/tmp/nmoh-methods-export-' + STAMP)
RUNS = {
    '181-paper-swap50-v5-cohort5': {'none', 'raw'},
    '181-paper-swap50-v5-cohort10-extension': {'none', 'raw'},
    '175-handoff-v5-summary-delta-v51b-cohort5': {'none', 'meeting_delta_v51'},
    '175-handoff-v5-summary-delta-v51b-extension-cohort5': {'none', 'meeting_delta_v51'},
    '175-handoff-v51b-summary-only-cohort10': {'none', 'summary_only_v51'},
    '175-raw-teachback-v2b-pilot': {'none', 'raw', 'understanding_v2_plain_meeting', 'understanding_v2_card_meeting'},
    '175-raw-teachback-v2b-cohort10-extension': {'none', 'raw', 'understanding_v2_plain_meeting', 'understanding_v2_card_meeting'},
    '181-raw27b-to4b-repeat-cohort10-20261122': {'none', 'raw'},
    '175-raw27b-to4b-repeat-matched38-20261124': {'none', 'raw'},
    '181-v2b-plain-meeting-replay-20261125': {'none', 'understanding_v2_plain_meeting'},
    '181-forward-v51b-raw-tradeoff-20261125': {'none', 'raw', 'meeting_delta_v51'},
}
ALIASES = [
    ('/workspace/TY/nmoh-storage188-data1', '/data1'),
    ('/workspace/TY/nmoh-storage188-data3', '/data3'),
    ('/home/server/TY-storage188-data1', '/data1'),
    ('/home/server/TY-storage188-data3', '/data3'),
    ('/home/server/TY-storage88-data1', '/data1'),
    ('/home/server/TY-storage88-data3', '/data3'),
    ('/workspace/TY/new-model-old-habits', str(BASE)),
]
SKIP = {'.git', '__pycache__', 'node_modules', '.venv', 'site-packages', 'api-traces',
        'results', 'output', 'outputs', 'logs', 'cache', 'data', '.pytest_cache'}
EXTENSIONS = {'.py', '.sh', '.json', '.yaml', '.yml', '.toml', '.ini', '.cfg', '.jinja',
              '.md', '.txt', '.lock', '.patch', '.diff', '.csv', '.tsv'}
BRANCH_FILES = {'spec.json', 'config.json', 'cohort.json', 'outcome.json', 'protocol-check.json',
                'native-first-suffix-input.json', 'transfer.json', 'memory-checkpoint.json',
                'prefix-wraps.json', 'prefix-outcomes.json', 'handoff-precomputed.json',
                'session-progress.json', 'method-failure.json', 'failure.json'}
SECRET_PATTERNS = [re.compile(rb'-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----'),
                   re.compile(rb'\b(?:sk-[A-Za-z0-9_-]{25,}|gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{30,})')]
entries = []
missing = []
skipped = []
secret_paths = []
seen = set()


def host_path(path):
    value = os.path.normpath(str(path))
    for _ in range(60):
        for a, b in ALIASES:
            if value == a or value.startswith(a + '/'):
                value = b + value[len(a):]
                break
        parts = Path(value).parts
        current = Path(parts[0])
        for i, part in enumerate(parts[1:], 1):
            current /= part
            if current.is_symlink():
                target = os.readlink(current)
                target = target if target.startswith('/') else str(current.parent / target)
                value = os.path.normpath(os.path.join(target, *parts[i + 1:]))
                break
        else:
            if not (value == str(BASE) or value.startswith(str(BASE) + '/') or
                    value.startswith('/data3/TY/new-model-old-habits/')):
                raise RuntimeError('Outside project: ' + value)
            return Path(value)
    raise RuntimeError('Symlink cycle: ' + str(path))


def read(path):
    return json.loads(host_path(path).read_text())


def copy_file(source, relative=None, required=False):
    lexical = str(source)
    try:
        real = host_path(source)
        if not real.is_file():
            if required:
                missing.append(lexical)
            return
        relative = relative or 'snapshot/project/' + str(Path(lexical).relative_to(BASE))
        if relative in seen:
            return
        if real.stat().st_size > 80 * 1024 * 1024:
            skipped.append({'path': lexical, 'reason': 'external_large_asset', 'bytes': real.stat().st_size})
            return
        data = real.read_bytes()
        if any(p.search(data) for p in SECRET_PATTERNS):
            secret_paths.append(relative)
            return
        dest = OUT / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        seen.add(relative)
        entries.append(dict(path=relative, source_path=lexical, resolved_source_path=str(real),
                            bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
    except (OSError, ValueError) as e:
        if required:
            missing.append({'path': lexical, 'error': str(e)})


def tree(source, relative=None):
    real = host_path(source)
    if not real.is_dir():
        return
    for child in sorted(real.iterdir()):
        if child.name in SKIP or child.name.startswith('.env') or child.suffix in {'.pyc', '.log', '.env'}:
            continue
        logical = Path(source) / child.name
        target = str(Path(relative) / child.name) if relative else None
        actual = host_path(logical)
        if actual.is_dir():
            tree(logical, target)
        elif child.suffix in EXTENSIONS or child.name.startswith(('LICENSE', 'NOTICE', 'Dockerfile', 'Makefile')):
            copy_file(logical, target)


def write(relative, data):
    path = OUT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def main():
    OUT.mkdir(mode=0o700)
    tree(BASE / 'official-alignment')
    tree(BASE / 'runs/181-official-validation-20261108/upstream')
    runs = []
    for name, methods in RUNS.items():
        root = BASE / 'runs' / name
        manifest = read(root / 'manifest.json')
        selected = [j for j in manifest['jobs'] if j.get('transfer') in methods]
        for p in root.iterdir():
            if p.is_file() and p.suffix in {'.json', '.md'}:
                copy_file(p)
            elif p.is_dir() and (p.name in {'official-alignment', 'protocol', 'samples', 'source-configs', 'management'}
                                 or p.name.startswith('recovery-')):
                tree(p)
        indexes = []
        for job in selected:
            original = job['branch_dir']
            branch = host_path(original)
            # Preserve the path inside this run even if its source is imported by symlink.
            prefix = 'snapshot/project/runs/' + name + '/' + str(Path(original).relative_to(Path(job['run_root'])))
            if name == '181-forward-v51b-raw-tradeoff-20261125':
                marker = '/runs/' + name + '/'
                prefix = 'snapshot/project/runs/' + name + '/' + original.split(marker, 1)[1]
            for file in BRANCH_FILES:
                copy_file(branch / file, prefix + '/' + file, required=file in {'spec.json', 'config.json', 'cohort.json'})
            edit = branch / 'receiver-edit'
            tree(edit, prefix + '/receiver-edit')
            for field in ['sample_file', 'config', 'cohort']:
                source = host_path(job[field])
                if source.is_file() and str(source).startswith(str(BASE) + '/'):
                    copy_file(source, required=True)
            indexes.append(dict(task=job['task'], chain_id=job['chain_id'], transfer=job['transfer'],
                                split=job['split'], sessions=job['sessions'], source_model=job['source_model'],
                                target_model=job['target_model'], branch_path=prefix, original_branch=original,
                                outcome_present=(OUT / prefix / 'outcome.json').is_file(),
                                method_failure_present=(OUT / prefix / 'method-failure.json').is_file()))
        write('catalog/jobs/' + name + '.json', indexes)
        runs.append(dict(run_id=name, original_manifest_jobs=len(manifest['jobs']), exported_jobs=len(indexes),
                         methods=dict(collections.Counter(j['transfer'] for j in indexes)),
                         outcomes=sum(j['outcome_present'] for j in indexes),
                         method_failures=sum(j['method_failure_present'] for j in indexes)))
        print(json.dumps({'run': name, 'done': True, 'files': len(entries), 'bytes': sum(x['bytes'] for x in entries)}), flush=True)
    write('catalog/runs.json', runs)
    write('provenance/source-manifest.json', dict(exported_at=time.time(), source_host='fineserver / original 188, now 192.168.2.88',
          scope='Selected Qwen MemoryArena historical methods; static snapshots only', entries=entries))
    write('provenance/export-report.json', dict(status='passed' if not missing and not secret_paths else 'needs_review',
          files=len(entries), bytes=sum(e['bytes'] for e in entries), missing_required=missing,
          credential_pattern_paths=secret_paths, skipped=skipped, runs=runs, model_calls=0, judge_calls=0,
          omissions=['Weights, virtualenvs, caches, databases, bulk Actor/Judge HTTP traces, repeated per-session histories and output logs',
                     'Non-requested self arms and legacy paper Summary arms; original manifests retained unchanged']))
    archive = OUT.with_suffix('.tar.gz')
    with tarfile.open(archive, 'w:gz', compresslevel=5) as tar:
        tar.add(OUT, arcname='memoryarena-handoff-methods')
    print(json.dumps({'export_root': str(OUT), 'archive': str(archive), 'archive_bytes': archive.stat().st_size,
                      'files': len(entries), 'bytes': sum(e['bytes'] for e in entries),
                      'missing_required': len(missing), 'credential_pattern_paths': secret_paths}), flush=True)


if __name__ == '__main__':
    main()
