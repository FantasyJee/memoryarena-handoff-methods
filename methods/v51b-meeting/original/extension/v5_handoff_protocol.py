"""Summary plus evidence-grounded handoff Delta protocol for V5."""
from __future__ import annotations
import copy
import json
import jsonschema
from handoff_protocol import (digest, messages, handoff_view, validate_schema,
                              validate_questions, validate_answers, validate_decisions,
                              question_messages, answer_messages, patch_messages,
                              stage_schema)

VERSION = 'handoff-summary-delta-v5'
SUMMARY_INSTRUCTION = '''You are the receiving model preparing a compact handoff for another agent.
Summarize ONLY the retained prefix and public background. Do not use future sessions, hidden answers, judge feedback, or tools.
For every retained Session, preserve the user's task, completed actions, observed tool results, unresolved assumptions, and the next concrete action.
Separate observed facts from inferences. Never claim that a past tool action or purchase happened unless the original evidence says so.
Keep each Session summary concise and actionable. Every fact, uncertainty, and next action must cite original field IDs.
Return exactly {"sessions":[{"session":1,"summary":"...","observed_facts":[{"text":"...","evidence":["field"]}],"uncertainties":[{"text":"...","evidence":["field"]}],"next_actions":[{"text":"...","evidence":["field"]}]}]}.
The summary is a handoff aid, not a replacement for evidence. JSON Schema constrains the response.'''


def summary_messages(view):
    return messages(SUMMARY_INSTRUCTION, {'prefix': view})


def summary_schema(fields, sessions):
    ref = {'type': 'string', 'enum': list(fields)}
    refs = {'type': 'array', 'items': ref, 'minItems': 1, 'maxItems': 8}
    item = {'type': 'object', 'additionalProperties': False,
            'properties': {'text': {'type': 'string', 'minLength': 1, 'maxLength': 1000}, 'evidence': refs},
            'required': ['text', 'evidence']}
    one = {'type': 'object', 'additionalProperties': False,
           'properties': {'session': {'type': 'integer', 'enum': list(sessions)},
                          'summary': {'type': 'string', 'minLength': 1, 'maxLength': 2200},
                          'observed_facts': {'type': 'array', 'items': item, 'maxItems': 8},
                          'uncertainties': {'type': 'array', 'items': item, 'maxItems': 8},
                          'next_actions': {'type': 'array', 'items': item, 'maxItems': 6}},
           'required': ['session', 'summary', 'observed_facts', 'uncertainties', 'next_actions']}
    return {'type': 'object', 'additionalProperties': False,
            'properties': {'sessions': {'type': 'array', 'items': one, 'minItems': len(sessions), 'maxItems': len(sessions)}},
            'required': ['sessions']}


def validate_summary(value, fields, sessions):
    validate_schema(value, summary_schema(fields, sessions))
    seen = [x['session'] for x in value['sessions']]
    if seen != list(sessions):
        raise ValueError('Summary sessions must cover retained sessions in order')
    return value


def add_summary_to_view(view, summary):
    copy_view = copy.deepcopy(view)
    copy_view['summary_delta_version'] = VERSION
    copy_view['session_summaries'] = summary['sessions']
    return copy_view


def v5_question_messages(view, summary):
    base = question_messages(view)
    base[1]['content'] = json.dumps({'prefix': view, 'session_summaries': summary['sessions'],
                                     'instruction': 'Ask only decision-critical questions that could change a next action.'},
                                    ensure_ascii=False, separators=(',', ':'))
    return base


def v5_answer_messages(view, summary, questions):
    base = answer_messages(view, questions, True)
    base[1]['content'] = json.dumps({'prefix': view, 'session_summaries': summary['sessions'],
                                     **questions, 'instruction': 'For each answer separate observed evidence, inference, and unknown; give one next action when needed.'},
                                    ensure_ascii=False, separators=(',', ':'))
    return base


def v5_patch_messages(view, summary, questions, answers):
    base = patch_messages(view, questions, answers)
    base[0]['content'] += '''\nV5 requirements: preserve the session summaries as the compact chronology. Produce a minimal handoff Delta.\nFor each item, distinguish observed facts from reported claims and unresolved assumptions. A source answer without direct original evidence must remain inference or unknown. Include a concrete next action and a reason to recheck it where the task is unfinished. Do not label a task permanently blocked merely because an earlier attempt failed.'''
    base[1]['content'] = json.dumps({'prefix': view, 'session_summaries': summary['sessions'],
                                     'questions': questions['questions'], 'answers': answers['answers'],
                                     'answers_are_unverified': True, 'handoff_delta_only': True},
                                    ensure_ascii=False, separators=(',', ':'))
    return base
