"""Cohort accounting and paired suffix comparisons for the Delta ablation."""
from collections import Counter,defaultdict
from pathlib import Path
import statistics
import time
from paper_protocol import read,atomic


def ps(row):
    sessions=row['sessions'][row['prefix_sessions']:]
    return 100*statistics.mean(bool(x['correct']) for x in sessions)


def save_progress(root,manifest,state):
    root=Path(root);rows=[]
    for job in manifest['jobs']:
        if job['transfer']=='none':continue
        status=dict(state[job['branch_dir']]);file=Path(job['branch_dir'])/'session-progress.json'
        if file.exists():status['session_progress']=read(file)
        rows.append(dict(task=job['task'],chain_id=job['chain_id'],source_model=job['source_model'],
            receiver_model=job['target_model'],transfer=job['transfer'],**status))
    counts=dict(Counter(x['state'] for x in rows));atomic(root/'state.json',state)
    atomic(root/'progress.json',dict(at=time.time(),run_id=root.name,expected_branches=40,
        complete=counts.get('complete',0),states=counts,jobs=rows,reused_source_views=40,
        chains_per_subset=10,experimental_arms=['summary_only_v51'],nominal_fraction=.5,
        full_dataset=False,edit_version='handoff-summary-only-v51b',new_handoff_calls=0))


def summarize(root,manifest,state):
    from handoff_audit import audit_method
    root=Path(root);rows=[];paired=[]
    for job in manifest['jobs']:
        if job['transfer']=='none' or state[job['branch_dir']]['state']!='complete':continue
        row=read(Path(job['branch_dir'])/'outcome.json');rows.append(row)
        references={}
        for label,path in job['paired_results'].items():
            reference=read(path)
            if (row['task'],row['chain_id'],row['prefix_sessions'],row['total_sessions'])!=(reference['task'],reference['chain_id'],reference['prefix_sessions'],reference['total_sessions']):
                raise RuntimeError('Paired suffix range changed')
            references[label]=dict(suffix_PS_percent=ps(reference),
                delta_summary_only_minus_reference_pp=ps(row)-ps(reference),same_source_prefix=True)
        paired.append(dict(task=row['task'],chain_id=row['chain_id'],suffix_PS_percent=ps(row),references=references))
    grouped=defaultdict(list)
    for row in rows:grouped[row['task']].append(ps(row))
    by_task={task:dict(chains=len(values),suffix_PS_percent=statistics.mean(values)) for task,values in grouped.items()}
    atomic(root/'summary.json',dict(at=time.time(),run_id=root.name,expected_branches=40,
        complete_branches=len(rows),rows=rows,paired_suffix_comparisons=paired,by_task=by_task,
        macro_PS_percent=statistics.mean(v['suffix_PS_percent'] for v in by_task.values()) if len(by_task)==4 else None,
        partial_aggregate=len(rows)!=40,reference_results_reused=True,new_handoff_calls=0,
        whole_chain_metrics_used_for_comparison=False,method_execution=audit_method(root)))
