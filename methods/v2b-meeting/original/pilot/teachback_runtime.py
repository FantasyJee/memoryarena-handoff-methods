import time
from pathlib import Path
import requests
from paper_protocol import read,freeze,atomic,digest
from paper_hook import check_selected
from teachback_protocol import reconstruct
def validate_saved(spec,checkpoint):
    root=Path(spec['branch_dir'])/'receiver-edit'
    if read(root/'source-context.json')!=checkpoint:raise RuntimeError('Teach-back source changed')
    seen=[]
    def saved(stage,request):
        folder=root/'dialogue'/stage;seen.append(stage)
        if read(folder/'request.json')!=request or read(folder/'transport.json')['http_status']!=200:raise RuntimeError('Teach-back request or transport changed')
        if (folder/'imported-stage.json').exists():
            original=Path(read(folder/'imported-stage.json')['source_folder'])
            if read(original/'request.json')!=request or read(original/'response.json')!=read(folder/'response.json'):raise RuntimeError('Shared question changed')
        return read(folder/'response.json')
    built=reconstruct(spec,checkpoint,saved)
    if set(seen)!={p.parent.name for p in (root/'dialogue').glob('*/request.json')}:raise RuntimeError('Unexpected saved stage')
    for name,value in built['artifacts'].items():
        if read(root/name)!=value:raise RuntimeError('Artifact changed: '+name)
    if read(root/'working-context.json')!=built['working']:raise RuntimeError('Actor guidance changed')
    result=read(root/'result.json');core=dict(result);core.pop('wall_seconds');imports=core.pop('imported_stage_calls')
    if core!=built['result'] or imports!={p.parent.name:read(p) for p in (root/'dialogue').glob('*/imported-stage.json')}:raise RuntimeError('Teach-back ledger changed')
    return built['working'],result
def revise(spec,checkpoint):
    from teachback_failures import shared_questions
    check_selected(spec);root=Path(spec['branch_dir'])/'receiver-edit';root.mkdir(parents=True,exist_ok=True)
    if (root/'result.json').exists():return validate_saved(spec,checkpoint)[0]
    freeze(root/'source-context.json',checkpoint);started=time.time()
    def invoke(stage,request):
        folder=root/'dialogue'/stage;freeze(folder/'request.json',request)
        if (folder/'response.json').exists():
            if read(folder/'transport.json')['http_status']!=200:raise RuntimeError('Stored transport failure')
            return read(folder/'response.json')
        if (folder/'dispatch.json').exists():raise RuntimeError('Interrupted dispatch; preserve evidence without resampling')
        if stage in spec.get('import_stage_sources',{}):
            old=Path(spec['import_stage_sources'][stage])
            if read(old/'request.json')!=request or read(old/'transport.json')['http_status']!=200:raise RuntimeError('Prevalidated prior-stage request differs; do not resample')
            for name in ['response.json','transport.json','dispatch.json','prompt-tokenization.json']:freeze(folder/name,read(old/name))
            freeze(folder/'imported-stage.json',dict(source_folder=str(old),request_sha256=digest(request),response_sha256=digest(read(old/'response.json')),new_model_calls=0,prior_protocol_stage_reused_exactly=True))
            return read(old/'response.json')
        source=spec['shared_questions_from']
        if stage in ['questions','questions-repair'] and source!=spec['branch_dir']:
            ss=read(Path(source)/'spec.json');shared_questions(ss,checkpoint);old=Path(source)/'receiver-edit/dialogue'/stage
            if read(old/'request.json')!=request or read(old/'transport.json')['http_status']!=200:raise RuntimeError('Shared question request differs')
            for name in ['response.json','transport.json','dispatch.json','prompt-tokenization.json']:freeze(folder/name,read(old/name))
            freeze(folder/'imported-stage.json',dict(source_folder=str(old),request_sha256=digest(request),response_sha256=digest(read(old/'response.json')),new_model_calls=0))
            return read(folder/'response.json')
        http=requests.Session();http.trust_env=False;base=spec['backends'][request['model']].rstrip('/')
        response=http.post(base.removesuffix('/v1')+'/tokenize',json=dict(model=request['model'],messages=request['messages'],add_generation_prompt=True,chat_template_kwargs=request['chat_template_kwargs']),timeout=(10,180));response.raise_for_status();tokens=response.json()
        if tokens['count']+request['max_tokens']>tokens['max_model_len']:raise RuntimeError('Teach-back input exceeds model context')
        atomic(folder/'prompt-tokenization.json',tokens);atomic(folder/'dispatch.json',dict(at=time.time(),model=request['model'],request_sha256=digest(request)))
        response=http.post(base+'/chat/completions',json=request,headers={'Authorization':'Bearer local-inference'},timeout=(30,spec['api_timeout_seconds']))
        try:data=response.json()
        except ValueError:data={'text':response.text}
        atomic(folder/'response.json',data);atomic(folder/'transport.json',dict(http_status=response.status_code,ended_at=time.time()));response.raise_for_status();return data
    built=reconstruct(spec,checkpoint,invoke)
    for name,value in built['artifacts'].items():freeze(root/name,value)
    freeze(root/'working-context.json',built['working']);result=dict(built['result'],wall_seconds=time.time()-started,imported_stage_calls={p.parent.name:read(p) for p in (root/'dialogue').glob('*/imported-stage.json')});freeze(root/'result.json',result)
    freeze(root/'patch-validation.json',dict(status='applied',raw_preserved_exactly=True,original_quotes_verified=True,semantic_truth_verified=False))
    return validate_saved(spec,checkpoint)[0]
