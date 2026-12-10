from pathlib import Path
import time
from paper_protocol import read,freeze,digest
from teachback_protocol import reconstruct,BUDGETS
TERMINAL_FAILURES={'handoff_generation_failed','blocked_shared_handoff','context_limit_exceeded'}
class QuestionsReady(Exception):pass
def saved_reader(spec,checkpoint,calls,only_questions=False):
    root=Path(spec['branch_dir'])/'receiver-edit'
    if read(root/'source-context.json')!=checkpoint:raise RuntimeError('Source evidence changed')
    def saved(stage,request):
        if only_questions and stage not in ['questions','questions-repair']:raise QuestionsReady()
        p=root/'dialogue'/stage
        if read(p/'request.json')!=request or read(p/'transport.json')['http_status']!=200:raise RuntimeError('Transport failure or request mismatch is not a generation failure')
        response=read(p/'response.json')
        if (p/'imported-stage.json').exists():
            old=Path(read(p/'imported-stage.json')['source_folder'])
            if read(old/'request.json')!=request or read(old/'response.json')!=response:raise RuntimeError('Shared evidence changed')
        calls.append(dict(stage=stage,request_sha256=digest(request),response_sha256=digest(response),http_status=200));return response
    return saved
def shared_questions(spec,checkpoint):
    calls=[]
    try:reconstruct(spec,checkpoint,saved_reader(spec,checkpoint,calls,True))
    except QuestionsReady:pass
    if {x['stage'] for x in calls}!={p.parent.name for p in (Path(spec['branch_dir'])/'receiver-edit/dialogue').glob('questions*/request.json')} or not calls:raise RuntimeError('Shared questions incomplete')
    return dict(status='passed',calls=calls,new_model_calls=0)
def evidence(spec,checkpoint):
    root=Path(spec['branch_dir']);calls=[]
    if (root/'outcome.json').exists() or (root/'receiver-edit/result.json').exists():raise RuntimeError('Successful condition cannot be a failure')
    try:reconstruct(spec,checkpoint,saved_reader(spec,checkpoint,calls))
    except RuntimeError as error:
        allowed={'Teachback '+stage+' generation failed':stage for stage in BUDGETS if stage!='repair'}
        if str(error) not in allowed:raise
        stage=allowed[str(error)]
    else:raise RuntimeError('Generation is valid')
    if not any(x['stage'].endswith('-repair') for x in calls):raise RuntimeError('Repair allowance not exhausted')
    if {x['stage'] for x in calls}!={p.parent.name for p in (root/'receiver-edit/dialogue').glob('*/request.json')}:raise RuntimeError('Extra or missing calls')
    return dict(classification='handoff_generation_failed',failed_stage=stage,calls=calls,source_native_sha256=checkpoint['native_sha256'],score=None,not_imputed_as_zero=True,rerun_authorized=False)
def record_failure(spec,checkpoint):
    value=evidence(spec,checkpoint);p=Path(spec['branch_dir'])/'handoff-failure.json'
    if p.exists():
        saved=read(p)
        if {k:v for k,v in saved.items() if k!='recorded_at'}!=value:raise RuntimeError('Failure evidence changed')
        return saved
    value['recorded_at']=time.time();freeze(p,value);return value
def verify_terminal(spec,status):
    root=Path(spec['branch_dir']);checkpoint=read(Path(spec['source_dir'])/'memory-checkpoint.json')
    if (root/'outcome.json').exists():raise RuntimeError('Failure has a fabricated outcome')
    if status=='handoff_generation_failed':
        saved=read(root/'handoff-failure.json')
        if {k:v for k,v in saved.items() if k!='recorded_at'}!=evidence(spec,checkpoint):raise RuntimeError('Failure is not reproducible')
        return saved
    if status=='blocked_shared_handoff':
        source=read(Path(spec['shared_questions_from'])/'spec.json');failure=verify_terminal(source,'handoff_generation_failed');saved=read(root/'shared-dependency-failure.json')
        if failure['failed_stage']!='questions' or saved['source_branch']!=source['branch_dir'] or saved['source_failure_sha256']!=digest(failure):raise RuntimeError('Shared dependency evidence mismatch')
        if (root/'receiver-edit').exists():raise RuntimeError('Blocked branch generated unexpected artifacts')
        return saved
    if status=='context_limit_exceeded':
        from context_failure import verify
        return verify(spec)
    raise RuntimeError('Unknown failure')
