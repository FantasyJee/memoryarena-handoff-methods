from pathlib import Path
import time
from paper_protocol import read,atomic
from teachback_protocol import is_method,MODES
from teachback_runtime import validate_saved
from teachback_failures import verify_terminal,shared_questions
def audit_method(root):
    root=Path(root);m=read(root/'manifest.json');state=read(root/'state.json');jobs=[j for j in m['jobs'] if is_method(j)];valid=[];failures=[];blocked=[];issues=[];pairs=[]
    for j in jobs:
        b=Path(j['branch_dir']);s=state[str(b)]['state']
        try:
            if s in ['handoff_generation_failed','blocked_shared_handoff']:
                verify_terminal(j,s);(failures if s=='handoff_generation_failed' else blocked).append(str(b));continue
            if not (b/'receiver-edit/result.json').exists():continue
            cp=read(Path(j['source_dir'])/'memory-checkpoint.json');work,result=validate_saved(j,cp);source=Path(j['shared_questions_from'])/'receiver-edit'
            if str(source)!=str(b/'receiver-edit'):shared_questions(read(source.parent/'spec.json'),cp)
            if read(source/'dialogue/questions/request.json')!=read(b/'receiver-edit/dialogue/questions/request.json') or read(source/'dialogue/questions/response.json')!=read(b/'receiver-edit/dialogue/questions/response.json'):raise RuntimeError('Shared questions differ')
            if MODES[j['transfer']][1] and result['question_count']:
                other=Path(j['branch_dir'].replace('_meeting','_self'))/'receiver-edit';stage='answers' if result['variant']=='plain' else 'draft_cards'
                a=read(other/'dialogue'/stage/'request.json');c=read(b/'receiver-edit/dialogue'/stage/'request.json');a.pop('model');c.pop('model')
                if a!=c:raise RuntimeError('Initial paired answering requests differ beyond model')
                pairs.append(dict(branch=str(b),variant=result['variant'],first_answer_only_model_differs=True,downstream_requests_depend_on_each_branch_answers=True))
            valid.append(str(b))
        except Exception as e:issues.append(dict(branch=str(b),error=str(e)))
    resolved=len(valid)+len(failures)+len(blocked)==len(jobs)
    x=dict(at=time.time(),status='needs_attention' if issues else ('passed_with_generation_failures' if failures or blocked else 'passed') if resolved else 'in_progress',expected_branches=len(jobs),valid_method_branches=len(valid),valid_branches=valid,failures=issues,validation_issue_count=len(issues),failed_method_branches=len(issues),recorded_handoff_failures=failures,blocked_shared_handoffs=blocked,all_method_conditions_resolved=resolved,paired_evidence=pairs,score_used_for_gate=False)
    atomic(root/'method-gate.json',x);return x
