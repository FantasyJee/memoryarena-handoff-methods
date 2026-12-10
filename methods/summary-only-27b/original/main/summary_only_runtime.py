"""Deterministic ablation: identical saved V5.1b Summary, no delivered Delta."""
import copy
import hashlib
from pathlib import Path
import time
from paper_protocol import read, freeze, digest
from paper_v5_protocol import history_messages
from v51_runtime import project

VERSION='handoff-summary-only-v51b'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def reconstruct(spec,checkpoint):
    if spec['transfer']!='summary_only_v51':raise RuntimeError('Wrong Summary-only transfer identity')
    provenance=spec['summary_only_provenance']
    for path,expected in provenance['files'].items():
        if sha(path)!=expected:raise RuntimeError('Frozen paired handoff artifact changed: '+path)
    original=read(provenance['source_spec'])
    root=Path(original['branch_dir'])/'receiver-edit'
    summary=read(root/'summary.json');working=read(root/'working-context.json');result=read(root/'result.json')
    if (original['task'],original['chain_id'],original['source_model'],original['target_model'],original['split'],original['row_fingerprint']) != (spec['task'],spec['chain_id'],spec['source_model'],spec['target_model'],spec['split'],spec['row_fingerprint']):
        raise RuntimeError('Paired scientific condition differs')
    if read(root/'source-context.json')!=checkpoint:raise RuntimeError('Paired source checkpoint changed')
    if result['source_native_sha256']!=checkpoint['native_sha256'] or not result['summary_only_context']:
        raise RuntimeError('Unverified source or original handoff format')
    expected=project(original,checkpoint,summary,read(root/'full-proposal.json'))
    if expected['blocks']!=working['blocks'] or history_messages(expected)!=history_messages(working):
        raise RuntimeError('Original V5.1b context cannot be reconstructed')
    if result['working_native_sha256']!=digest(history_messages(working)):
        raise RuntimeError('Original working history identity changed')
    blocks=working['blocks']
    if not blocks or not blocks[-1]['text'].startswith('V5.1 HANDOFF DELTA\n'):
        raise RuntimeError('No unique terminal meeting Delta block')
    kept=copy.deepcopy(blocks[:-1])
    retained=[b['session'] for b in kept if not b.get('background')]
    if retained!=[s['session'] for s in summary['sessions']]:raise RuntimeError('Summary coverage changed')
    if any(not b.get('background') and (b.get('kind')!='summary' or 'native_messages' in b) for b in kept):
        raise RuntimeError('Raw history appeared in Summary-only input')
    output=copy.deepcopy(working)
    output.update(blocks=kept,context='\n'.join(b['text'] for b in kept),handoff_delta_inserted=False)
    output['sha256']=digest(output['context']);output['native_sha256']=digest(history_messages(output))
    before,after=history_messages(working),history_messages(output)
    if len(before)!=len(after) or before[:-1]!=after[:-1] or before[-1]['role']!=after[-1]['role']:
        raise RuntimeError('Ablation modified messages outside final handoff')
    if before[-1]['content']!=after[-1]['content']+'\n\n'+blocks[-1]['text']:
        raise RuntimeError('Ablation changed more than the Delta appendix')
    return output,summary,blocks[-1]


def expected_result(spec,checkpoint,working):
    return dict(version=VERSION,mode=spec['transfer'],status='applied',application_kind='summary_only_no_delta',
        source_model=spec['source_model'],editor_model=spec['target_model'],answer_model=None,
        source_native_sha256=checkpoint['native_sha256'],source_context_sha256=checkpoint['sha256'],
        working_native_sha256=working['native_sha256'],working_context_sha256=working['sha256'],
        method_execution_status='completed_summary_only',summary_generated=False,summary_reused=True,
        summary_only_context=True,raw_history_archived_only=True,handoff_delta_inserted=False,
        summary_unchanged=True,delta_removed=True,question_count=0,answer_count=0,
        calls=[],imported_stage_calls={},attempt_count=0,max_calls=0,usage={},wall_seconds=0,
        no_new_handoff_calls=True,task_tools_called=0,judge_inputs_used=False,future_sessions_used=False,
        paired_handoff=spec['summary_only_provenance']['source_spec'],semantic_correctness_verified=False)


def validate_saved(spec,checkpoint):
    root=Path(spec['branch_dir'])/'receiver-edit'
    expected,summary,delta=reconstruct(spec,checkpoint)
    if read(root/'source-context.json')!=checkpoint or read(root/'summary.json')!=summary:
        raise RuntimeError('Saved source or Summary changed')
    working,result=read(root/'working-context.json'),read(root/'result.json')
    if working!=expected or result!=expected_result(spec,checkpoint,expected):
        raise RuntimeError('Saved Summary-only input or execution evidence changed')
    if list((root/'dialogue').glob('*/request.json')) or list((root/'attempts').glob('*/request.json')):
        raise RuntimeError('Summary-only ablation must not generate discussion or new Summary')
    return working,result


def revise(spec,checkpoint):
    from paper_hook import check_selected
    check_selected(spec)
    root=Path(spec['branch_dir'])/'receiver-edit';root.mkdir(parents=True,exist_ok=True)
    if (root/'result.json').exists():return validate_saved(spec,checkpoint)[0]
    working,summary,delta=reconstruct(spec,checkpoint)
    freeze(root/'source-context.json',checkpoint);freeze(root/'summary.json',summary)
    freeze(root/'working-context.json',working)
    freeze(root/'patch-validation.json',dict(status='applied',application_kind='summary_only_no_delta',
        source_native_sha256=checkpoint['native_sha256'],summary_unchanged=True,delta_removed=True,
        removed_delta_sha256=digest(delta),new_handoff_calls=0))
    freeze(root/'result.json',expected_result(spec,checkpoint,working))
    return validate_saved(spec,checkpoint)[0]
