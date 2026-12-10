"""Progress and aggregation for one V5 Summary+Delta arm per chain."""
from collections import Counter
from pathlib import Path
import time
from paper_protocol import read, atomic


def save_progress(root, manifest, state):
    root=Path(root); rows=[]
    for job in manifest['jobs']:
        if job['transfer'] != 'meeting_delta_v51': continue
        status=dict(state[job['branch_dir']]); p=Path(job['branch_dir'])/'session-progress.json'
        if p.exists():status['session_progress']=read(p)
        rows.append({'task':job['task'],'chain_id':job['chain_id'],'source_model':job['source_model'],
                     'receiver_model':job['target_model'],'transfer':job['transfer'],**status})
    counts=dict(Counter(x['state'] for x in rows));atomic(root/'state.json',state)
    atomic(root/'progress.json',{'at':time.time(),'run_id':root.name,'expected_branches':20,
        'complete':counts.get('complete',0),'states':counts,'jobs':rows,'chains_per_subset':5,
        'experimental_arms':['meeting_delta_v51'],'nominal_fraction':.5,'full_dataset':False,
        'edit_version':'handoff-summary-delta-v51','summary_delta':True})


def summarize(root, manifest, state):
    from handoff_audit import audit_method
    root=Path(root); rows=[]
    for job in manifest['jobs']:
        if job['transfer'] == 'meeting_delta_v51' and state[job['branch_dir']]['state']=='complete':
            rows.append(read(Path(job['branch_dir'])/'outcome.json'))
    refs=read(Path(manifest['reference_run'])/'summary.json')['rows']
    selected={t:set(x) for t,x in manifest['selected_ids'].items()}
    refs=[x for x in refs if x['task'] in selected and x['chain_id'] in selected[x['task']]]
    atomic(root/'summary.json',{'at':time.time(),'run_id':root.name,'expected_branches':20,
        'complete_branches':len(rows),'rows':rows,'reference_rows':refs,'method_execution':audit_method(root),
        'reference_results_reused':True,'same_host_raw_generated_fresh':False,
        'whole_chain_metrics_used_for_comparison':False,'summary_delta_version':'handoff-summary-delta-v51',
        'new_model_calls':sum(len(x.get('receiver_edit',{}).get('calls',[])) for x in rows),
        'budget_matching':'Summary 8192 + questions 2048 + source answers 4096 + Delta 8192; actual FLOPs not claimed equal'})
