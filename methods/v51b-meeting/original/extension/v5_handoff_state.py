"""V5 summary + source-model meeting state machine."""
from __future__ import annotations
import copy
import json
import tiktoken
from paper_protocol import digest
from paper_v5_protocol import history_messages
from receiver_edit_protocol import validate_and_apply
from handoff_protocol import handoff_view, stage_schema, validate_questions, validate_answers, validate_decisions, parse_response
from v5_handoff_protocol import (VERSION, summary_messages, summary_schema, validate_summary,
    add_summary_to_view, v5_question_messages, v5_answer_messages, v5_patch_messages)

BUDGETS = {'summary': 8192, 'questions': 2048, 'answers': 4096, 'patch': 8192, 'repair': 8192}


def payload(model, messages, stage, schema, repair=False):
    return {'model': model, 'messages': copy.deepcopy(messages), 'temperature': 0,
            'max_tokens': BUDGETS['repair'] if repair else BUDGETS[stage],
            'chat_template_kwargs': {'enable_thinking': False}, 'return_token_ids': True,
            'response_format': {'type': 'json_schema', 'json_schema': {'name': 'v5_'+stage, 'strict': True, 'schema': schema}}}


def reconstruct(spec, checkpoint, invoke):
    view, fields = handoff_view(checkpoint, spec['split'], spec['task'])
    sessions = list(view['retained_sessions'])
    receiver, source = spec['target_model'], spec['source_model']
    encoder = tiktoken.get_encoding('o200k_base'); count = lambda x: len(encoder.encode(x, disallowed_special=()))
    calls=[]; errors=[]; usage={}; repair_used=False

    def stage(name, model, req_messages, schema, validator):
        nonlocal repair_used
        active=copy.deepcopy(req_messages); is_repair=False
        while True:
            label=name+'-repair' if is_repair else name
            req=payload(model, active, name, schema, is_repair); response=invoke(label, req)
            ids=response['choices'][0].get('token_ids')
            if not isinstance(ids,list) or any(type(x) is not int for x in ids) or len(ids)>req['max_tokens']:
                raise RuntimeError('Invalid token evidence for '+label)
            for k,v in response.get('usage',{}).items():
                if isinstance(v,(int,float)): usage[k]=usage.get(k,0)+v
            calls.append({'stage':label,'logical_stage':name,'model':model,'request_sha256':digest(req),
                          'response_sha256':digest(response),'output_tokens':len(ids),'max_tokens':req['max_tokens'],
                          'schema_sha256':digest(schema),'usage':response.get('usage',{})})
            try:return validator(parse_response(response))
            except (ValueError,TypeError,KeyError,IndexError) as e:
                errors.append({'stage':label,'error':type(e).__name__+': '+str(e)})
                if repair_used:return None
                repair_used=True;is_repair=True
                text=response['choices'][0]['message'].get('content') or ''
                active=copy.deepcopy(req_messages)+[{'role':'assistant','content':text},{'role':'user','content':'One shared repair remains. Correct the complete JSON using original field IDs only; preserve unknowns and next actions. Error: '+str(e)}]

    summary_value=stage('summary', receiver, summary_messages(view), summary_schema(fields,sessions), lambda x: validate_summary(x,fields,sessions))
    if summary_value is None: raise RuntimeError('V5 summary generation failed')
    summary_view=add_summary_to_view(view,summary_value)
    q_schema=stage_schema('questions',fields)
    questions=stage('questions',receiver,v5_question_messages(summary_view,summary_value),q_schema,lambda x: validate_questions(x,fields))
    if questions is None: raise RuntimeError('V5 question generation failed')
    a_schema=stage_schema('answers',fields,questions)
    answer_model = receiver if spec.get('transfer') == 'meeting_delta_v51_self' else source
    answers=stage('answers',answer_model,v5_answer_messages(summary_view,summary_value,questions),a_schema,lambda x: validate_answers(x,questions,fields))
    if answers is None: raise RuntimeError('V5 source answer generation failed')
    p_schema=stage_schema('patch',fields,questions)
    def validate_patch(obj):
        patch,state=validate_decisions(obj,questions,fields)
        bare={k:v for k,v in patch.items() if not k.startswith('_')}
        work,valid=validate_and_apply(checkpoint,bare,spec['split'],spec['task'],receiver,count)
        # Insert compact summaries plus the validated Delta into the working history as a protected handoff note.
        text='[V5 SESSION_SUMMARIES]\n'+'\n'.join(f"Session {x['session']}: {x['summary']}" for x in summary_value['sessions'])
        text+='\n[V5 HANDOFF_DELTA]\n'+json_state(state)
        patch['notes'].append({'session':max(sessions),'text':text,'evidence':state_evidence(state)})
        work,valid=validate_and_apply(checkpoint,{k:v for k,v in patch.items() if not k.startswith('_')},spec['split'],spec['task'],receiver,count)
        return patch,obj,work,valid,state
    patched=stage('patch',receiver,v5_patch_messages(summary_view,summary_value,questions,answers),p_schema,validate_patch)
    if patched is None: raise RuntimeError('V5 Delta generation failed')
    patch,full,working,validation,state=patched
    v51_self = spec.get('transfer') == 'meeting_delta_v51_self'
    result={'version':'handoff-summary-delta-v51-self' if v51_self else 'handoff-summary-delta-v51','mode':spec.get('transfer','meeting_delta_v5'),'status':validation['status'],'application_kind':'summary_only_delta_self' if v51_self else validation['application_kind'],
        'source_model':source,'editor_model':receiver,'answer_model':answer_model,'source_native_sha256':checkpoint['native_sha256'],
        'working_native_sha256':digest(history_messages(working)),'source_context_sha256':checkpoint['sha256'],'working_context_sha256':working['sha256'],
        'question_count':len(questions['questions']),'answer_count':len(answers['answers']),'summary_sessions':len(summary_value['sessions']),
        'attempt_count':len(calls),'max_calls':5,'stage_token_caps':BUDGETS,'max_total_output_tokens':sum(BUDGETS.values()),
        'calls':calls,'usage':usage,'errors':errors,'task_tools_called':0,'judge_inputs_used':False,'future_sessions_used':False,
        'retained_sessions':sessions,'semantic_correctness_verified':False,'discussion_automatically_in_memory':False,
        'decisions':[], 'repair_used':repair_used,'questions_validated':True,'answers_validated':True,'patch_stage_reached':True,
        'decisions_validated':True,'method_execution_status':'completed_with_discussion','structured_decoding_requested':True,
        'summary_generated':True,'handoff_delta_inserted':True,'summary_is_compact_context':True}
    return {'view':summary_view,'summary':summary_value,'questions':questions,'answers':answers,'proposal':patch,'full_proposal':full,
            'working':working,'validation':validation,'result':result}


def state_evidence(state):
    ids=[]
    for k in ['confirmed_facts','unfinished_actions','do_not_reuse','downstream_constraints']:
        ids.extend(e for x in state[k] for e in x['evidence'])
    ids.extend(e for x in state['recheck_dependencies'] for e in x['evidence'])
    return list(dict.fromkeys(ids))


def json_state(state):
    def lines(key):return '\n'.join('- '+x['text'] for x in state[key]) or '- none'
    return ('Confirmed facts:\n'+lines('confirmed_facts')+'\nUnfinished actions:\n'+lines('unfinished_actions')+
            '\nDo not reuse:\n'+lines('do_not_reuse')+'\nDownstream constraints:\n'+lines('downstream_constraints')+
            '\nRechecks:\n'+'\n'.join('- '+x['question'] for x in state['recheck_dependencies'])+
            '\nEnvironment: '+state['environment_status'])
