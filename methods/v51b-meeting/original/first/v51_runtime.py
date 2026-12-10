"""V5.1 validates and transfers Summary-only plus evidence-grounded Delta context."""
from pathlib import Path
from paper_protocol import read, digest
from paper_v5_protocol import history_messages


def validate_saved(spec, checkpoint):
    root = Path(spec['branch_dir']) / 'receiver-edit'
    working = read(root / 'working-context.json')
    result = read(root / 'result.json')
    if working.get('source_native_sha256') != checkpoint.get('native_sha256'):
        raise RuntimeError('V5.1 source identity changed')
    if digest(history_messages(working)) != result['working_native_sha256']:
        raise RuntimeError('V5.1 summary-only history hash mismatch')
    if not working.get('summary_only_context'):
        raise RuntimeError('V5.1 context is not summary-only')
    return working, result


def revise(spec, checkpoint):
    return validate_saved(spec, checkpoint)[0]
