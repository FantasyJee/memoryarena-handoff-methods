from pathlib import Path
from collections import Counter
import statistics,time
from paper_protocol import read,atomic
from teachback_protocol import MODES,is_method
from teachback_failures import TERMINAL_FAILURES
def save_progress(root,m,state):
    root=Path(root);rows=[]
    for j in m['jobs']:
        if not is_method(j):continue
        x=dict(state[j['branch_dir']]);p=Path(j['branch_dir'])/'session-progress.json'
        if p.exists():x['session_progress']=read(p)
        rows.append(dict(task=j['task'],chain_id=j['chain_id'],transfer=j['transfer'],**x))
    counts=dict(Counter(x['state'] for x in rows));atomic(root/'state.json',state)
    atomic(root/'progress.json',dict(at=time.time(),run_id=root.name,phase=m['phase'],expected_branches=m['new_expected_branches'],complete=counts.get('complete',0),states=counts,jobs=rows,expected_suffix_sessions=m['new_suffix_sessions'],historical_raw_conditions=m['historical_raw_conditions'],pilot_reused_conditions=m['pilot_reused_conditions'],combined_expected_methods=160,resolved_conditions=sum(n for s,n in counts.items() if s=='complete' or s in TERMINAL_FAILURES)))
def summarize(root,m,state):
    from handoff_audit import audit_method
    root=Path(root);rows=[read(Path(j['branch_dir'])/'outcome.json') for j in m['jobs'] if j['transfer']!='none' and state[j['branch_dir']]['state']=='complete'];groups={}
    for mode in ['raw']+list(MODES):
        cells={}
        for task in m['selected_ids']:
            found=[x for x in rows if x['task']==task and x['transfer']==mode];values=[100*statistics.mean(bool(s['correct']) for s in x['sessions'][x['prefix_sessions']:]) for x in found]
            cells[task]=dict(n=len(values),planned=len(m['selected_ids'][task]),PS=statistics.mean(values) if values else None)
        groups[mode]=dict(cells=cells,macro_PS=statistics.mean(c['PS'] for c in cells.values()) if all(c['n'] for c in cells.values()) else None)
    counts=Counter(state[j['branch_dir']]['state'] for j in m['jobs'] if is_method(j));done=counts['complete']+sum(counts[s] for s in TERMINAL_FAILURES);n=m['new_expected_branches']
    atomic(root/'summary.json',dict(at=time.time(),run_id=root.name,phase=m['phase'],new_expected_branches=n,complete=counts['complete'],resolved_conditions=done,all_complete=counts['complete']==n,all_conditions_resolved=done==n,failure_counts={s:counts[s] for s in TERMINAL_FAILURES},historical_raw_conditions=m['historical_raw_conditions'],rows=rows,groups=groups,whole_chain_metrics_used=False,missing_scores_imputed=False,method_execution=audit_method(root)))
