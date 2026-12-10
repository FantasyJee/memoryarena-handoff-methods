"""Official entrypoint hooks for native Raw/Summary histories and isolated snapshots."""
import copy
from pathlib import Path
import re
import time
import requests
from paper_protocol import atomic, freeze, read, digest, validate_spec, retained_session_ids, summary_chunk
from paper_hook import check_selected
from paper_v5_protocol import history_messages, render_messages, session_record, summary_messages


def memory_routes():
    import server
    Base = server.LongContextMemorySystem
    class NativeSessionMemory(Base):
        def __init__(self):
            super().__init__(); self.blocks = []; self.dropped = []
        def retain(self):
            self.context = '\n'.join(x['text'] for x in self.blocks)
            while len(self.tokenizer.encode(self.context, disallowed_special=())) > self.max_tokens:
                i = next((i for i, x in enumerate(self.blocks) if not x['background']), None)
                if i is None:
                    raise RuntimeError('Public background exceeds retained-history budget')
                self.dropped.append(self.blocks[i]['session']); self.blocks.pop(i)
                self.context = '\n'.join(x['text'] for x in self.blocks)
        def add_chunk(self, chunk):
            self.blocks.append({'session': 0, 'background': True, 'text': str(chunk)})
            self.retain()
        def store(self, data):
            block = {'session': data['session'], 'background': False, 'kind': 'raw', 'text': data['chunk'],
                     'native_messages': data['native_messages'], 'request': data['request'], 'author': data['author']}
            i = next((i for i, x in enumerate(self.blocks) if not x['background'] and x['session'] == data['session']), None)
            if i is None: self.blocks.append(block)
            else: self.blocks[i] = block
            self.retain()
    server.MEMORY_FACTORIES['long_context'] = NativeSessionMemory

    @server.app.post('/paper/export')
    def export(data: dict):
        obj = server._get_memory(data['user_id'], 'long_context')
        return {'context': obj.context, 'blocks': obj.blocks, 'max_tokens': obj.max_tokens,
                'dropped_sessions': obj.dropped, 'sha256': digest(obj.context),
                'native_sha256': digest(history_messages({'blocks': obj.blocks}))}

    @server.app.post('/paper/import')
    def restore(data: dict):
        obj = server._get_memory(data['user_id'], 'long_context')
        context = '\n'.join(x['text'] for x in data['blocks'])
        if context != data['context']:
            raise RuntimeError('Imported history text and message blocks differ')
        obj.blocks = copy.deepcopy(data['blocks']); obj.dropped = list(data.get('dropped_sessions', [])); obj.retain()
        if obj.context != context:
            raise RuntimeError('Imported history requires unrecorded eviction')
        return {'sha256': digest(obj.context), 'native_sha256': digest(history_messages({'blocks': obj.blocks}))}

    @server.app.post('/paper/store-session')
    def store(data: dict):
        obj = server._get_memory(data['user_id'], 'long_context'); obj.store(data)
        return {'status': 'ok', 'sha256': digest(obj.context), 'dropped_sessions': obj.dropped}


def summaries(spec, checkpoint):
    source = Path(spec['source_dir']); items = []
    for session in retained_session_ids(checkpoint, spec['split']):
        check_selected(spec)
        record = read(source / ('session-' + str(session) + '-actor.json'))
        messages = summary_messages(record)
        destination = source / 'paper-summaries' / ('session-' + str(session) + '.json')
        if destination.exists():
            item = read(destination)
            if item['prompt_sha256'] != digest(messages):
                raise RuntimeError('Summary provenance changed')
        else:
            payload = {'model': 'Qwen3.5-27B', 'messages': messages, 'temperature': 0, 'max_tokens': 32768,
                       'chat_template_kwargs': {'enable_thinking': False}}
            attempts = source / 'paper-summaries/attempts' / ('session-' + str(session))
            attempt = attempts / ('attempt-' + str(len(list(attempts.glob('attempt-*.json'))) + 1).zfill(4) + '.json')
            evidence = {'started_at': time.time(), 'request': payload, 'status': 'in_progress'}
            atomic(attempt, evidence)
            try:
                response = requests.post(spec['backends']['Qwen3.5-27B'].rstrip('/') + '/chat/completions', json=payload,
                                         timeout=(30, spec['api_timeout_seconds']))
                try: data = response.json()
                except ValueError: data = {'response_text': response.text}
                evidence.update(ended_at=time.time(), http_status=response.status_code, response=data, status='returned')
                atomic(attempt, evidence); response.raise_for_status()
                choice = data['choices'][0]; text = (choice['message'].get('content') or '').strip()
                if not text or choice.get('finish_reason') == 'length' or choice['message'].get('tool_calls'):
                    raise RuntimeError('Summary is empty, truncated, or attempts a tool call')
            except Exception as error:
                evidence.update(status='failed', error=type(error).__name__ + ': ' + str(error), ended_at=time.time())
                atomic(attempt, evidence); raise
            item = {'session': session, 'request': record['request'], 'summary': text, 'summarizer': 'Qwen3.5-27B',
                    'source_model': spec['source_model'], 'prompt_sha256': digest(messages),
                    'trajectory_sha256': record['trajectory_sha256'], 'judge_calls_included': 0,
                    'response': data, 'attempt_file': str(attempt)}
            freeze(destination, item)
        items.append(item)
    blocks = copy.deepcopy([x for x in checkpoint['blocks'] if x['background']])
    blocks.extend({'session': x['session'], 'background': False, 'kind': 'summary',
                   'text': summary_chunk(x['session'], x['request'], x['summary'])} for x in items)
    context = '\n'.join(x['text'] for x in blocks)
    snapshot = {'context': context, 'blocks': blocks, 'max_tokens': checkpoint['max_tokens'], 'dropped_sessions': []}
    snapshot.update(sha256=digest(context), native_sha256=digest(history_messages(snapshot)))
    return snapshot


def install(spec_file, entry):
    if entry == 'memory':
        memory_routes(); return
    if entry in {'env', 'score'}: return
    spec = read(spec_file); validate_spec(spec); check_selected(spec)
    if spec['protocol_version'] != 'paper-native-v5': raise RuntimeError('Wrong protocol version')
    if entry == 'handoff': return
    if spec['task'] in {'math', 'physics'}:
        from agent.math import MathAgent
        from paper_math import install_three_turn_termination
        install_three_turn_termination(MathAgent)
    from memory.client import MemoryClient
    original_init, original_wrap, original_add = MemoryClient.__init__, MemoryClient.wrap_user_prompt, MemoryClient.add
    root, source = Path(spec['branch_dir']), Path(spec['source_dir'])
    session = 0; entries = {}
    frozen_wraps = read(source / 'prefix-wraps.json') if spec['replay_prefix'] else {}

    def initialize(self, user_id, *args, **kwargs):
        return original_init(self, digest(str(root))[:16] + '::' + str(user_id), *args, **kwargs)

    def wrap(self, question):
        nonlocal session
        check_selected(spec); session += 1
        if session > spec['sessions']: raise RuntimeError('Unexpected additional Session')
        phase = 'prefix' if session <= spec['split'] else 'suffix'
        actual = spec['source_model'] if phase == 'prefix' else spec['target_model']
        atomic(root / 'context.json', {'session': session, 'phase': phase, 'actual_model': actual, 'transfer': spec['transfer']})
        snapshot = self._post('/paper/export', {'user_id': self.user_id})
        if session == 1: freeze(root / 'initial-context.json', snapshot)
        if session == spec['split'] + 1:
            if spec['replay_prefix']:
                checkpoint = read(source / 'memory-checkpoint.json')
                if checkpoint['source_model'] != spec['source_model'] or checkpoint['row_fingerprint'] != spec['row_fingerprint']:
                    raise RuntimeError('Source checkpoint identity mismatch')
                snapshot = summaries(spec, checkpoint) if spec['transfer'] == 'summary' else checkpoint
                if spec['transfer'] in {'receiver_edit','self_review','meeting_edit','self_review_state','meeting_state','meeting_delta_v5','meeting_delta_v51','meeting_delta_v51_self','reverse_summary_only','understanding_self','understanding_meeting','understanding_v3_summary','understanding_v3_meeting','understanding_v3_autonomous'}:
                    from receiver_edit_runtime import revise
                    snapshot=revise(spec,checkpoint)
                restored = self._post('/paper/import', {'user_id': self.user_id, **{key: snapshot[key] for key in ['context', 'blocks', 'dropped_sessions']}})
                if restored['native_sha256'] != snapshot['native_sha256']: raise RuntimeError('Native history restoration changed messages')
                retained = retained_session_ids(checkpoint, spec['split'])
                freeze(root / 'transfer.json', {'mode': spec['transfer'], 'source_context_sha256': checkpoint['sha256'],
                    'receiver_context_sha256': restored['sha256'], 'source_native_sha256': checkpoint['native_sha256'],
                    'receiver_native_sha256': restored['native_sha256'], 'prefix_sessions': spec['split'],
                    'actual_fraction': spec['split'] / spec['sessions'], 'retained_prefix_sessions': retained,
                    'summary_files': [str(source / 'paper-summaries' / ('session-' + str(i) + '.json')) for i in retained] if spec['transfer'] == 'summary' else []})
            else:
                checkpoint = dict(snapshot, source_model=spec['source_model'], row_fingerprint=spec['row_fingerprint'], prefix_sessions=spec['split'])
                freeze(source / 'memory-checkpoint.json', checkpoint)
                freeze(source / 'prefix-wraps.json', {str(i): read(source / ('session-' + str(i) + '-memory.json')) for i in range(1, spec['split'] + 1)})
        freeze(root / ('history-before-session-' + str(session) + '.json'), snapshot)
        if spec['replay_prefix'] and phase == 'prefix':
            frozen = frozen_wraps[str(session)]
            if frozen['question'] != question: raise RuntimeError('Frozen prefix question changed')
            prompt = frozen['prompt']
        else: prompt = original_wrap(self, question)
        atomic(root / ('session-' + str(session) + '-memory.json'), {'question': question, 'prompt': prompt, 'actual_model': actual, 'session': session})
        return prompt

    def add(self, chunk):
        if not session: return original_add(self, chunk)
        entries.setdefault(session, []).append(str(chunk))
        atomic(root / ('session-' + str(session) + '-official-memory-entries.json'), entries[session])
        record = session_record(spec, session, entries[session])
        if spec['task'] == 'shopping':
            match = re.match(r'Step (\d+):', str(chunk))
            if not match: raise RuntimeError('Cannot identify official Shopping turn')
            step = int(match.group(1))
            if step < record['primary_actor_calls']: return {'status': 'collecting_terminal_observation'}
            if step != record['primary_actor_calls']: raise RuntimeError('Shopping turns and primary Actor calls differ')
        atomic(root / ('session-' + str(session) + '-actor.json'), record)
        context = read(root / 'context.json')
        response = self._post('/paper/store-session', {'user_id': self.user_id, 'session': session,
            'chunk': record['trajectory'], 'native_messages': record['native_messages'], 'request': record['request'], 'author': context['actual_model']})
        atomic(root / 'session-progress.json', {'completed_session': session, 'total_sessions': spec['sessions'],
                                               'dropped_history_sessions': response['dropped_sessions']})
        return response

    def protect(function):
        def guarded(*args, **kwargs):
            try: return function(*args, **kwargs)
            except Exception as error:
                atomic(root / 'protocol-error.json', {'session': session, 'at': time.time(), 'error': type(error).__name__ + ': ' + str(error)[:1200]})
                raise
        return guarded
    MemoryClient.__init__ = initialize
    MemoryClient.wrap_user_prompt = protect(wrap)
    MemoryClient.add = protect(add)
