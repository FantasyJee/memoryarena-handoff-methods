"""Rebuild saved handoffs with each run's own original pure protocol functions."""
import argparse
import copy
import json
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]
if os.name == 'nt':
    REPO = Path('\\\\?\\' + str(REPO))


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def stored_path(original):
    marker = '/TY/new-model-old-habits/'
    if marker not in original:
        raise ValueError('Not a project path')
    return REPO / 'snapshot/project' / original.split(marker, 1)[1]


def worker(run):
    root = REPO / 'snapshot/project/runs' / run
    sys.path.insert(0, str(root / 'official-alignment/src'))
    from paper_protocol import digest
    from paper_v5_protocol import history_messages
    jobs = read(REPO / 'catalog/jobs' / (run + '.json'))
    checks = []
    for job in jobs:
        replay_scope = 'saved_stage_requests_responses_and_actor_context'
        mode = job['transfer']
        if mode not in {'meeting_delta_v51', 'summary_only_v51', 'understanding_v2_plain_meeting', 'understanding_v2_card_meeting'}:
            continue
        branch = REPO / job['branch_path']
        edit = branch / 'receiver-edit'
        spec = read(branch / 'spec.json')
        checkpoint = read(edit / 'source-context.json')
        stages = []

        def saved(stage, request):
            folder = edit / 'dialogue' / stage
            assert read(folder / 'request.json') == request, 'Saved request differs: ' + stage
            assert read(folder / 'transport.json')['http_status'] == 200
            stages.append(stage)
            return read(folder / 'response.json')

        if not (edit / 'result.json').is_file():
            from teachback_protocol import reconstruct
            failure = read(branch / 'handoff-failure.json')
            try:
                reconstruct(spec, checkpoint, saved)
            except RuntimeError as error:
                assert str(error) == 'Teachback ' + failure['failed_stage'] + ' generation failed'
            else:
                raise AssertionError('Stored failure did not reproduce')
            assert failure['score'] is None and failure['not_imputed_as_zero']
            assert set(stages) == {p.parent.name for p in (edit / 'dialogue').glob('*/request.json')}
            checks.append(dict(task=job['task'], chain_id=job['chain_id'], mode=mode,
                               status='verified_generation_failure', saved_stages=len(stages)))
            continue
        if mode == 'meeting_delta_v51':
            from v5_handoff_state import reconstruct
            import v51_runtime
            if hasattr(v51_runtime, 'project'):
                project = v51_runtime.project
            else:
                # The first batch's frozen adapter only validates the rendered
                # input. Its paired Summary-only run preserves the original
                # renderer used to reconstruct both batches without new calls.
                renderer_path = (REPO / 'snapshot/project/runs/175-handoff-v51b-summary-only-cohort10'
                                 / 'official-alignment/src/v51_runtime.py')
                renderer_spec = importlib.util.spec_from_file_location('paired_original_renderer', renderer_path)
                renderer = importlib.util.module_from_spec(renderer_spec)
                renderer_spec.loader.exec_module(renderer)
                project = renderer.project
            if (edit / 'dialogue/summary/request.json').is_file():
                built = reconstruct(spec, checkpoint, saved)
            else:
                # This original batch imported already materialized T/Delta;
                # it has no local paid-stage ledger (result.calls is empty).
                result = read(edit / 'result.json')
                assert result['calls'] == [] and result['attempt_count'] == 0
                built = {'summary': read(edit / 'summary.json'),
                         'full_proposal': read(edit / 'full-proposal.json')}
                replay_scope = 'imported_materialized_T_and_Delta_projection_only'
            for filename, field in [('summary.json', 'summary'), ('questions.json', 'questions'),
                                    ('answers.json', 'answers'), ('full-proposal.json', 'full_proposal')]:
                # Some imported results retain stage responses as the authoritative record.
                if (edit / filename).is_file():
                    assert read(edit / filename) == built[field], filename
            assert project(spec, checkpoint, built['summary'], built['full_proposal']) == read(edit / 'working-context.json')
        elif mode == 'summary_only_v51':
            replay_scope = 'paired_T_only_Delta_removal_and_actor_context'
            paired = stored_path(spec['summary_only_provenance']['source_spec']).parent / 'receiver-edit'
            before = read(paired / 'working-context.json')
            expected = copy.deepcopy(before)
            assert before['blocks'][-1]['text'].startswith('V5.1 HANDOFF DELTA\n')
            expected.update(blocks=copy.deepcopy(before['blocks'][:-1]), handoff_delta_inserted=False)
            expected['context'] = '\n'.join(b['text'] for b in expected['blocks'])
            expected['sha256'] = digest(expected['context'])
            expected['native_sha256'] = digest(history_messages(expected))
            assert expected == read(edit / 'working-context.json')
            assert read(paired / 'summary.json') == read(edit / 'summary.json')
            assert read(paired / 'source-context.json') == checkpoint
            result = read(edit / 'result.json')
            assert result['no_new_handoff_calls'] and result['delta_removed']
        else:
            from teachback_protocol import reconstruct
            built = reconstruct(spec, checkpoint, saved)
            assert built['working'] == read(edit / 'working-context.json')
            for filename, value in built['artifacts'].items():
                assert read(edit / filename) == value, filename
            original_result = read(edit / 'result.json')
            core = {k: v for k, v in original_result.items() if k not in {'wall_seconds', 'imported_stage_calls'}}
            assert core == built['result']
        if mode != 'summary_only_v51':
            assert set(stages) == {p.parent.name for p in (edit / 'dialogue').glob('*/request.json')}
        checks.append(dict(task=job['task'], chain_id=job['chain_id'], mode=mode, status='passed', saved_stages=len(stages), replay_scope=replay_scope))
    return dict(run_id=run, checks=checks, model_calls=0, judge_calls=0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args.worker)))
    else:
        run_ids = ['175-handoff-v5-summary-delta-v51b-cohort5',
                   '175-handoff-v5-summary-delta-v51b-extension-cohort5',
                   '175-handoff-v51b-summary-only-cohort10',
                   '175-raw-teachback-v2b-pilot',
                   '175-raw-teachback-v2b-cohort10-extension',
                   '181-v2b-plain-meeting-replay-20261125']
        reports = []
        errors = []
        for run_id in run_ids:
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
            p = subprocess.run([sys.executable, __file__, '--worker', run_id], capture_output=True, text=True, env=env)
            if p.returncode:
                errors.append({'run_id': run_id, 'error': p.stderr})
            else:
                reports.append(json.loads(p.stdout))
        result = {'status': 'passed' if not errors else 'failed', 'runs': reports, 'errors': errors,
                  'model_calls': 0, 'judge_calls': 0, 'semantic_truth_certified': False}
        text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
        if args.output:
            args.output.write_text(text, encoding='utf-8')
        print(text)
        sys.exit(0 if not errors else 1)
