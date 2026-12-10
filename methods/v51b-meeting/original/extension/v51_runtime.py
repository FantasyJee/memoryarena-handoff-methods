"""Generate, project and reconstruct V5.1 Summary-only handoff contexts."""
import copy
from pathlib import Path
from paper_protocol import read, atomic, digest
from paper_v5_protocol import history_messages
from handoff_protocol import handoff_view


def project(spec, checkpoint, summary, proposal):
    """Same Summary/Delta layout as the completed five-chain V5.1b runs."""
    view, fields = handoff_view(checkpoint, spec['split'], spec['task'])
    blocks = copy.deepcopy([b for b in checkpoint['blocks'] if b.get('background')])
    if [item['session'] for item in summary['sessions']] != view['retained_sessions']:
        raise RuntimeError('Summary sessions differ from retained source sessions')
    for item in summary['sessions']:
        users = []
        for block in view['blocks']:
            if block.get('session') == item['session']:
                for message in block.get('messages', []):
                    if message.get('role') == 'user':
                        users.append('\n'.join(field['text'] for field in message.get('fields', [])))
        text = f"Session {item['session']} user request (verbatim fields):\n" + '\n'.join(users)
        text += '\n\nSession Summary:\n' + item['summary']
        for title, key in [('Observed facts','observed_facts'),('Uncertainties','uncertainties'),('Next actions','next_actions')]:
            text += '\n' + title + ':\n' + '\n'.join('- ' + x['text'] for x in item[key])
        blocks.append({'session':item['session'],'background':False,'kind':'summary','text':text})
    state = proposal['handoff_state']
    self_arm = spec['transfer'] == 'meeting_delta_v51_self'
    delta = 'V5.1 SELF HANDOFF DELTA' if self_arm else 'V5.1 HANDOFF DELTA'
    for title, key in [('Confirmed facts','confirmed_facts'),('Unfinished actions','unfinished_actions'),
                       ('Do not reuse','do_not_reuse'),('Downstream constraints','downstream_constraints')]:
        delta += '\n' + title + ':\n' + '\n'.join('- ' + x['text'] for x in state[key])
    delta += '\nRechecks:\n' + '\n'.join('- ' + x['question'] for x in state['recheck_dependencies'])
    delta += '\nEnvironment:\n' + state['environment_status']
    blocks.append({'session':max(view['retained_sessions']),'background':False,'kind':'summary','text':delta})
    work = copy.deepcopy(checkpoint)
    work.update(blocks=blocks, context='\n'.join(b['text'] for b in blocks), summary_only_context=True,
                raw_history_archived_only=True, source_native_sha256=checkpoint['native_sha256'])
    work['sha256'] = digest(work['context'])
    work['native_sha256'] = digest(history_messages(work))
    return work


def reconstruct_saved(spec, checkpoint):
    from v5_handoff_state import reconstruct
    root = Path(spec['branch_dir']) / 'receiver-edit'
    if read(root / 'source-context.json') != checkpoint:
        raise RuntimeError('Handoff source checkpoint changed')
    used = []
    def saved(stage, request):
        used.append(stage)
        folder = root / 'dialogue' / stage
        if read(folder / 'request.json') != request:
            raise RuntimeError('Saved stage input/model/budget changed: ' + stage)
        if read(folder / 'transport.json')['http_status'] != 200:
            raise RuntimeError('Saved stage transport did not complete: ' + stage)
        return read(folder / 'response.json')
    built = reconstruct(spec, checkpoint, saved)
    if set(used) != {p.parent.name for p in (root / 'dialogue').glob('*/request.json')}:
        raise RuntimeError('Excess or missing saved stage calls')
    for name, key in [('summary.json','summary'),('questions.json','questions'),('answers.json','answers'),
                      ('full-proposal.json','full_proposal')]:
        if read(root / name) != built[key]:
            raise RuntimeError('Saved stage artifact differs from response reconstruction: ' + name)
    return built


def materialize(spec, checkpoint, built):
    work = project(spec, checkpoint, built['summary'], built['full_proposal'])
    root = Path(spec['branch_dir']) / 'receiver-edit'
    old = read(root / 'result.json')
    result = dict(old, version='handoff-summary-delta-v51-self' if spec['transfer'].endswith('_self') else 'handoff-summary-delta-v51',
                  application_kind='summary_only_delta_self' if spec['transfer'].endswith('_self') else 'summary_only_delta',
                  source_native_sha256=checkpoint['native_sha256'], source_context_sha256=checkpoint['sha256'],
                  working_native_sha256=work['native_sha256'], working_context_sha256=work['sha256'],
                  summary_only_context=True, raw_history_archived_only=True,
                  answer_model=spec['target_model'] if spec['transfer'].endswith('_self') else spec['source_model'])
    atomic(root / 'working-context.json', work)
    atomic(root / 'patch-validation.json', {'status':'applied','application_kind':result['application_kind'],
                                          'summary_only_context':True,'reconstructed_from_saved_responses':True})
    atomic(root / 'result.json', result)
    return work


def validate_saved(spec, checkpoint):
    root = Path(spec['branch_dir']) / 'receiver-edit'
    built = reconstruct_saved(spec, checkpoint)
    expected = project(spec, checkpoint, built['summary'], built['full_proposal'])
    work, result = read(root / 'working-context.json'), read(root / 'result.json')
    if expected != work:
        raise RuntimeError('V5.1 context differs from Summary-only reconstruction')
    if any(not b.get('background') and (b.get('kind') != 'summary' or 'native_messages' in b) for b in work['blocks']):
        raise RuntimeError('V5.1 receiver context contains Raw history')
    for key, value in {'source_native_sha256':checkpoint['native_sha256'],
                       'working_native_sha256':work['native_sha256'],'working_context_sha256':work['sha256']}.items():
        if result.get(key) != value:
            raise RuntimeError('V5.1 context hash mismatch: ' + key)
    return work, result


def revise(spec, checkpoint):
    root = Path(spec['branch_dir']) / 'receiver-edit'
    if (root / 'result.json').exists():
        return validate_saved(spec, checkpoint)[0]
    from v5_handoff_runtime import revise as generate
    generate(spec, checkpoint)
    built = reconstruct_saved(spec, checkpoint)
    materialize(spec, checkpoint, built)
    return validate_saved(spec, checkpoint)[0]
