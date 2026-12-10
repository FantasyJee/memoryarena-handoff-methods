"""Bounded, replayable handoff dialogue; only the validated patch reaches memory."""
import copy
from pathlib import Path
import time
import shutil
import requests
import tiktoken
from paper_protocol import atomic, freeze, read, digest
from paper_hook import check_selected
from paper_v5_protocol import history_messages
from receiver_edit_protocol import validate_and_apply
from v5_handoff_state import VERSION, BUDGETS, payload


from v5_handoff_state import reconstruct
from handoff_protocol import handoff_view


def reuse_ledger(root):
    return {p.parent.name:read(p) for p in sorted((root/'dialogue').glob('*/imported-stage.json'))}


def validate_saved(spec, checkpoint):
    check_selected(spec)
    root = Path(spec['branch_dir']) / 'receiver-edit'
    if read(root / 'source-context.json') != checkpoint:
        raise RuntimeError('Handoff source context changed')
    stages = []
    def saved(stage, request):
        stages.append(stage); folder = root / 'dialogue' / stage
        if read(folder / 'request.json') != request:
            raise RuntimeError('Handoff prompt/model/routing budget changed: ' + stage)
        if read(folder / 'transport.json')['http_status'] != 200:
            raise RuntimeError('Handoff transport did not complete')
        if (folder/'imported-stage.json').exists():
            origin=read(folder/'imported-stage.json');source=Path(origin['source_folder'])
            for name in ['request.json','response.json','prompt-tokenization.json','transport.json']:
                if read(folder/name)!=read(source/name):raise RuntimeError('Imported stage changed: '+stage)
            if origin['request_sha256']!=digest(request):raise RuntimeError('Imported request digest changed')
        return read(folder / 'response.json')
    rebuilt = reconstruct(spec, checkpoint, saved)
    recorded = {p.parent.name for p in (root / 'dialogue').glob('*/request.json')}
    if recorded != set(stages): raise RuntimeError('Unrecorded or excess handoff calls')
    for file, key in [('summary.json', 'summary'), ('questions.json', 'questions'), ('answers.json', 'answers'),
                      ('working-context.json', 'working'), ('patch-validation.json', 'validation')]:
        if read(root / file) != rebuilt[key]: raise RuntimeError('Saved handoff artifact differs: ' + file)
    if read(root / 'editable-view.json') not in [rebuilt['view'], handoff_view(checkpoint, spec['split'], spec['task'])[0]]:
        raise RuntimeError('Saved V5 editable view differs from Summary or source view')
    for file, key in [('accepted-proposal.json', 'proposal'), ('full-proposal.json', 'full_proposal')]:
        if rebuilt[key] is not None:
            if read(root / file) != rebuilt[key]: raise RuntimeError('Saved handoff patch differs')
        elif (root / file).exists(): raise RuntimeError('Unexpected accepted patch for fallback')
    result = read(root / 'result.json'); core = dict(result); core.pop('wall_seconds')
    ledger=core.pop('imported_stage_calls')
    if ledger!=reuse_ledger(root):raise RuntimeError('Imported-stage ledger changed')
    if core != rebuilt['result']: raise RuntimeError('Saved handoff ledger differs from actual calls')
    return rebuilt['working'], result


def revise(spec, checkpoint):
    check_selected(spec)
    root = Path(spec['branch_dir']) / 'receiver-edit'; root.mkdir(parents=True, exist_ok=True)
    if (root / 'result.json').exists(): return validate_saved(spec, checkpoint)[0]
    view, _ = handoff_view(checkpoint, spec['split'], spec['task'])
    freeze(root / 'source-context.json', checkpoint); freeze(root / 'editable-view.json', view)
    started = time.time()
    def invoke(stage, request):
        check_selected(spec); folder = root / 'dialogue' / stage
        freeze(folder / 'request.json', request)
        if (folder / 'response.json').exists():
            if read(folder / 'transport.json')['http_status'] != 200: raise RuntimeError('Prior handoff transport failure')
            return read(folder / 'response.json')
        if (folder / 'dispatch.json').exists():
            raise RuntimeError('Interrupted handoff dispatch; explicit recovery required, no silent resampling')
        if stage in {'summary','summary-repair','questions','questions-repair'} and spec.get('paired_handoff_from'):
            source_root=Path(spec['paired_handoff_from'])/'receiver-edit'
            source_stage=source_root/'dialogue'/stage
            prior=read(source_root/'result.json')
            if not prior.get('summary_only_context') or not prior.get('questions_validated'):
                raise RuntimeError('Paired self handoff is not validated')
            if read(source_stage/'request.json')!=request or read(source_stage/'transport.json')['http_status']!=200:
                raise RuntimeError('Paired summary/question request differs; do not resample')
            for name in ['response.json','prompt-tokenization.json','transport.json','dispatch.json']:
                freeze(folder/name,read(source_stage/name))
            freeze(folder/'imported-stage.json',{'source_folder':str(source_stage),'request_sha256':digest(request),
                  'response_sha256':digest(read(source_stage/'response.json')),'reuse_kind':'paired_self_summary_question','new_model_calls':0})
            return read(source_stage/'response.json')
        if stage in {'questions','answers'} and spec.get('reuse_handoff_stages_from'):
            source=Path(spec['reuse_handoff_stages_from'])/'receiver-edit/dialogue'/stage
            # Reuse only an exactly matching request; never import a patch or a failed stage.
            prior=read(Path(spec['reuse_handoff_stages_from'])/'receiver-edit/result.json')
            if not prior.get('questions_validated') or not prior.get('answers_validated'):
                raise RuntimeError('Prior questions/answers were not validated')
            if read(source/'request.json')!=request or read(source/'transport.json')['http_status']!=200:
                raise RuntimeError('Prior stage request is not identical; do not silently resample')
            for name in ['response.json','prompt-tokenization.json','transport.json','dispatch.json']:
                freeze(folder/name,read(source/name))
            freeze(folder/'imported-stage.json',{'source_folder':str(source),'request_sha256':digest(request),
                'response_sha256':digest(read(source/'response.json')),'new_model_calls':0})
            return read(folder/'response.json')
        if stage in {'questions', 'questions-repair'} and spec.get('shared_questions_from'):
            source = Path(spec['shared_questions_from']) / 'receiver-edit'
            prior = read(source / 'result.json')
            if not prior.get('questions_validated'):
                raise RuntimeError('The paired question workflow did not validate')
            folder_source = source / 'dialogue' / stage
            if read(folder_source / 'request.json') != request or read(folder_source / 'transport.json')['http_status'] != 200:
                raise RuntimeError('Paired question request changed; do not resample')
            for name in ['response.json', 'prompt-tokenization.json', 'transport.json', 'dispatch.json']:
                freeze(folder / name, read(folder_source / name))
            freeze(folder / 'imported-stage.json', {'source_folder': str(folder_source),
                'request_sha256': digest(request), 'response_sha256': digest(read(folder_source / 'response.json')),
                'reuse_kind': 'same_current_run_pair_question', 'new_model_calls': 0})
            return read(folder_source / 'response.json')
        base = spec['backends'][request['model']].rstrip('/')
        rendered = requests.post(base.removesuffix('/v1') + '/tokenize', json={
            'model': request['model'], 'messages': request['messages'], 'add_generation_prompt': True,
            'chat_template_kwargs': request['chat_template_kwargs']}, timeout=(30, 180))
        rendered.raise_for_status(); tokens = rendered.json()
        if tokens['count'] + request['max_tokens'] > tokens['max_model_len']:
            raise RuntimeError('Handoff input exceeds window; no truncation or omitted sessions')
        atomic(folder / 'prompt-tokenization.json', tokens); check_selected(spec)
        atomic(folder / 'dispatch.json', {'at': time.time(), 'model': request['model'],
                                          'request_sha256': digest(request), 'source_native_sha256': checkpoint['native_sha256']})
        response = requests.post(base + '/chat/completions', json=request,
                                 headers={'Authorization': 'Bearer local-inference'},
                                 timeout=(30, spec['api_timeout_seconds']))
        try: data = response.json()
        except ValueError: data = {'text': response.text}
        atomic(folder / 'response.json', data)
        atomic(folder / 'transport.json', {'http_status': response.status_code, 'ended_at': time.time()})
        response.raise_for_status(); return data
    built = reconstruct(spec, checkpoint, invoke)
    for file, key in [('questions.json', 'questions'), ('answers.json', 'answers'),
                      ('working-context.json', 'working'), ('patch-validation.json', 'validation')]:
        freeze(root / file, built[key])
    if built['proposal'] is not None:
        freeze(root / 'accepted-proposal.json', built['proposal']); freeze(root / 'full-proposal.json', built['full_proposal'])
    freeze(root / 'summary.json', built['summary'])
    atomic(root / 'result.json', dict(built['result'], wall_seconds=time.time() - started,imported_stage_calls=reuse_ledger(root)))
    validate_saved(spec, checkpoint)
    return built['working']
