"""Native message histories: no serialized HTTP payloads or shared-prefix references."""
import ast
import copy
import json
import re
from pathlib import Path
from paper_protocol import read, digest, actor_calls, SUMMARY_INSTRUCTION, HANDOFF_HEADER, summary_chunk


def normalize_message(value):
    result = {key: copy.deepcopy(value[key]) for key in ['role', 'content', 'tool_calls', 'tool_call_id', 'name'] if value.get(key) is not None}
    reasoning = value.get('reasoning') or value.get('reasoning_content')
    if result.get('role') == 'assistant':
        # Explicit empty reasoning prevents a chat template from treating a
        # literal </think> inside ordinary answer text as a hidden span.
        result['reasoning_content'] = reasoning or ''
        result['reasoning'] = reasoning or ''
    if 'content' not in result:
        result['content'] = ''
    return result


def current_messages(messages):
    """Remove only the harness memory wrapper; keep the original current task."""
    result = []
    start = None
    for message in messages:
        item = normalize_message(message)
        content = item.get('content')
        if item['role'] == 'user' and isinstance(content, str) and '<memory_context>' in content:
            if start is not None:
                raise RuntimeError('More than one harness memory wrapper in a request')
            _, separator, after = content.partition('</memory_context>')
            if not separator:
                raise RuntimeError('Incomplete harness memory wrapper')
            start = len(result)
            if after.startswith('\nUser: '):
                after = after[len('\nUser: '):]
            elif after.strip():
                raise RuntimeError('Unknown harness wrapper suffix; do not rewrite the user request')
            else:
                continue
            item['content'] = after
        result.append(item)
    if start is None:
        raise RuntimeError('Main Actor request did not contain the expected memory wrapper')
    if start >= len(result) or result[start]['role'] != 'user':
        raise RuntimeError('Cannot identify the actual current task boundary')
    return result, start


def history_messages(snapshot):
    result, handoff = [], []
    def flush():
        if handoff:
            result.append({'role': 'user', 'content': HANDOFF_HEADER + '\n\n' + '\n\n'.join(handoff)})
            handoff.clear()
    for block in snapshot['blocks']:
        if block['background']:
            flush()
            result.append({'role': 'user', 'content': block['text']})
        elif block.get('kind') == 'explanation':
            flush()
            result.append({'role':'user','content':block['text']})
        elif block.get('kind') == 'summary':
            handoff.append(block['text'])
        else:
            flush()
            if 'native_messages' not in block:
                raise RuntimeError('A raw history block is missing native messages')
            result.extend(copy.deepcopy(block['native_messages']))
    flush()
    return result


def render_messages(messages):
    """Inspection/token-count text only; inference consumes the message dictionaries."""
    parts = []
    for item in messages:
        parts.append('[' + item['role'] + ']')
        if item.get('reasoning_content'):
            parts.append('[reasoning]\n' + item['reasoning_content'] + '\n[/reasoning]')
        if item.get('content'):
            parts.append(item['content'])
        for call in item.get('tool_calls', []):
            f = call.get('function', call)
            parts.append('[tool call ' + call.get('id', '') + '] ' + f.get('name', '') + '\n' + f.get('arguments', ''))
        if item.get('tool_call_id'):
            parts.append('[tool response id] ' + item['tool_call_id'])
    return '\n'.join(parts)


def terminal_observation(task, entries):
    if not entries:
        return None
    chunk = entries[-1]
    if task == 'shopping':
        marker = '\nEnv Observation: '
        if marker not in chunk or '\nDone:' not in chunk:
            raise RuntimeError('Official Shopping terminal observation cannot be parsed')
        return chunk.split(marker, 1)[1].rsplit('\nDone:', 1)[0]
    return None


def math_tool_results(entries):
    if not entries or '## Tool Calls Info:' not in entries[-1]:
        return {}
    rows = ast.literal_eval(entries[-1].split('## Tool Calls Info:', 1)[1].strip())
    if not isinstance(rows, list):
        raise RuntimeError('Unexpected official Math tool trace')
    return {row['tool_call_id']: row['result'] for row in rows if row.get('tool_call_id')}


def session_record(spec, session, entries):
    root = Path(spec['branch_dir'])
    calls = actor_calls(root, session)
    main = [call for call in calls if call['transport']['main_actor']]
    if not main:
        raise RuntimeError('A session has no primary Actor request')
    last = main[-1]
    payload = read(Path(last['directory']) / 'current-session-request.json')
    start = last['transport']['current_task_message_index']
    messages = copy.deepcopy(payload['messages'][start:])
    output = normalize_message(last['response']['choices'][0]['message'])
    messages.append(output)
    if spec['task'] in {'math', 'physics'} and output.get('tool_calls'):
        results = math_tool_results(entries)
        for call in output['tool_calls']:
            if call['id'] not in results:
                raise RuntimeError('Final primary tool call has no observed tool return')
            messages.append({'role': 'tool', 'tool_call_id': call['id'], 'name': call['function']['name'], 'content': results[call['id']]})
    observation = terminal_observation(spec['task'], entries)
    if observation is not None:
        messages.append({'role': 'user', 'content': observation})
    text = render_messages(messages)
    return {'session': session, 'request': read(spec['sample_file'])['questions'][session - 1],
            'system_prompt': payload['messages'][0]['content'], 'native_messages': messages,
            'trajectory': text, 'trajectory_sha256': digest(messages), 'actor_calls': len(calls),
            'primary_actor_calls': len(main), 'auxiliary_actor_calls': len(calls) - len(main),
            'judge_calls_included': 0, 'serializer': 'native primary conversation and observed tool returns, each once'}


def summary_messages(record):
    return ([{'role': 'system', 'content': record['system_prompt']}]
            + copy.deepcopy(record['native_messages'])
            + [{'role': 'user', 'content': SUMMARY_INSTRUCTION}])


def validate_template(original):
    condition = '{%- if loop.index0 > ns.last_query_index %}'
    if original.count(condition) != 1:
        raise RuntimeError('Review an unknown model chat template before changing retention')
    return original.replace(condition, '{%- if loop.index0 > ns.last_query_index or (message.reasoning_content is string and message.reasoning_content|trim) %}')
