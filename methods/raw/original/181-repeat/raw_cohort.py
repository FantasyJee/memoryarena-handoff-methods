import collections,statistics,time
from pathlib import Path
from paper_protocol import read,atomic
def save_progress(root,m,state):
    root=Path(root);rows=[]
    for j in m['jobs']:
        if j['transfer']!='raw':continue
        item=dict(state[j['branch_dir']]);p=Path(j['branch_dir'])/'session-progress.json'
        if p.exists():item['session_progress']=read(p)
        rows.append(dict(task=j['task'],chain_id=j['chain_id'],transfer='raw',**item))
    counts=dict(collections.Counter(x['state'] for x in rows));atomic(root/'state.json',state);atomic(root/'progress.json',dict(at=time.time(),expected_branches=40,complete=counts.get('complete',0),states=counts,jobs=rows,expected_suffix_sessions=132,source_prefixes_reused=40))
def summarize(root,m,state):
    root=Path(root);rows=[];pairs=[];counts=collections.Counter(state[j['branch_dir']]['state'] for j in m['jobs'] if j['transfer']=='raw')
    for j in m['jobs']:
        if j['transfer']!='raw' or state[j['branch_dir']]['state']!='complete':continue
        out=read(Path(j['branch_dir'])/'outcome.json');old=read(Path(j['historical_raw_branch'])/'outcome.json');new_ps=100*statistics.mean(bool(s['correct']) for s in out['sessions'][j['split']:]);old_ps=100*statistics.mean(bool(s['correct']) for s in old['sessions'][j['split']:]);rows.append(out);pairs.append(dict(task=j['task'],chain_id=j['chain_id'],new_suffix_PS=new_ps,old_suffix_PS=old_ps,delta=new_ps-old_ps,branch=j['branch_dir']))
    groups={}
    for t in m['selected_ids']:
        xs=[x for x in pairs if x['task']==t];groups[t]=dict(n=len(xs),new_PS=statistics.mean(x['new_suffix_PS'] for x in xs) if xs else None,old_matched_PS=statistics.mean(x['old_suffix_PS'] for x in xs) if xs else None)
    atomic(root/'summary.json',dict(at=time.time(),run_id=root.name,complete=counts['complete'],expected=40,resource_failures=counts['context_limit_exceeded'],all_complete=counts['complete']==40,all_conditions_resolved=counts['complete']+counts['context_limit_exceeded']==40,groups=groups,rows=rows,paired_suffix=pairs,whole_chain_metrics_used=False,old_results_unchanged=True))
