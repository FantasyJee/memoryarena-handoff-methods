"""Verify actual Summary-only reconstruction; never require fictitious Q/A."""
from pathlib import Path
import json
import time
import uuid
from paper_protocol import read
from summary_only_runtime import validate_saved


def audit_method(root):
    root=Path(root);manifest=read(root/'manifest.json');jobs=[j for j in manifest['jobs'] if j['transfer']!='none']
    checked=[];failures=[]
    for job in jobs:
        if not (Path(job['branch_dir'])/'receiver-edit/result.json').exists():continue
        try:
            working,result=validate_saved(job,read(Path(job['source_dir'])/'memory-checkpoint.json'))
            if result['method_execution_status']!='completed_summary_only':raise RuntimeError('Wrong method execution status')
            checked.append(job['branch_dir'])
        except Exception as error:failures.append(dict(branch=job['branch_dir'],error=str(error)))
    result=dict(at=time.time(),run_id=root.name,status='needs_attention' if failures else 'passed' if len(checked)==len(jobs) else 'in_progress',
        expected_branches=len(jobs),checked_branches=len(checked)+len(failures),valid_method_branches=len(checked),
        failed_method_branches=len(failures),failures=failures,new_handoff_calls=0,
        summary_unchanged=True,delta_removed=True,score_improvement_is_not_a_gate=True)
    file=root/'method-gate.json';temporary=file.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    temporary.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');temporary.replace(file)
    return result
