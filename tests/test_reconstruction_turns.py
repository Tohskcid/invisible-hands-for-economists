import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from blind_agent_turn import (PLAN_LIMIT, RESERVE_LIMIT, UNKNOWN_LIMIT, TurnTimeout,
                              check_reserve, evidence_turn, run_turn)
from read_benchmarks import page_turns
from run_reconstruction_batch import run as run_batch
from score_reconstruction import adjudicate, anonymize, rubric_rows
from curate_benchmarks import sha
from verify_reconstruction_output import verify, verify_inputs, replay_deadline
from write_from_packet import check_ledger, research_checks, submit, write


class ReconstructionTurns(unittest.TestCase):
    def test_gap_breakdown_counts_a_nested_row_once_and_keeps_the_full_score(self):
        from score_reconstruction import gap_breakdown
        c = dict(track='calibration', gaps=['a','b'], calibration={'missing_blocks':{'a':'r1','b':'r1'}},
                 rubric=[dict(id='r1',max_points=3,criteria=[{'points':1},{'points':2}]),
                         dict(id='r10',max_score=2)])
        f = dict(total=2.5, denominator=5,
                 items={k:dict(score=v) for k,v in [('r1.1',0.5),('r1.2',1),('r10',1)]})
        self.assertEqual(gap_breakdown(c,f),dict(gap_linked=[1.5,3],unflagged=[1,2]))
        self.assertEqual(gap_breakdown({},f),{})
        with self.assertRaisesRegex(ValueError,'locked score'):
            gap_breakdown(c,dict(f,denominator=3))

    def test_progress_uses_the_live_lock_and_keeps_private_text_out(self):
        import fcntl
        from run_reconstruction_batch import progress
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)/'q002'
            self.assertEqual(progress(folder)['status'],'not_started')
            self.assertFalse(folder.exists())
            (folder/'author').mkdir(parents=True)
            (folder/'author/analysis.py').touch()
            (folder/'author/receipt.json').write_text('{}')
            (folder/'verification').mkdir()
            path=folder/'verification/verification.json'
            path.write_text('{"tex_exit":0,"pdf_sha256":"hash","clean_data_replay":false}')
            (folder/'status.json').write_text('{"status":"blocked","reason":"private text"}')
            (folder/'independent').mkdir()
            (folder/'independent/timeout-1.json').touch()
            report=progress(folder)
            self.assertEqual(report['status'],'blocked')
            self.assertNotIn('private text',str(report))
            self.assertEqual(report['arms']['baseline']['last_checkpoint'],'verification_failed')
            arm=folder/'comparison/round1'
            (arm/'analysis-stage').mkdir(parents=True)
            second=folder/'comparison/round2/replication'
            second.mkdir(parents=True)
            (second/'receipt.json').write_text('private text')
            self.assertEqual(progress(folder)['arms']['comparison/round2']['last_checkpoint'],'replication_recorded')
            for name,checkpoint in [('inventory.json','inventory_recorded'),('referee.json','referee_recorded'),
                                    ('analysis-stage/code.json','code_recorded'),
                                    ('analysis-stage/failed.private.json','production_failed'),
                                    ('analysis-stage/extension.json','code_recorded'),
                                    ('analysis-stage/production.json','production_recorded')]:
                (arm/name).write_text('private text')
                report=progress(folder)
                self.assertNotIn('private text',str(report))
                self.assertEqual(report['arms']['comparison/round1']['last_checkpoint'],checkpoint)
            with (folder/'.dispatch.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                path.write_text('{"tex_exit":0,"pdf_sha256":"hash","clean_data_replay":true}')
                report=progress(folder)
                self.assertEqual(report['status'],'running')
                self.assertEqual(report['arms']['baseline']['last_checkpoint'],'verification_passed')
                self.assertEqual(report['arms']['independent']['timeouts'],1)
                path.write_text('{')
                self.assertEqual(progress(folder)['arms']['baseline']['last_checkpoint'],'submitted')

    def test_json_replay_preserves_numeric_tokens_array_order_and_types(self):
        from run_replication import run_replication
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/'results.json'
            path.write_text('{"a":1,"b":[1.0,true,{"z":0,"c":2}]}')
            def replay(raw, semantic=True):
                command = [sys.executable,'-c',f'open("results.json","w").write({raw!r})']
                return run_replication(root,[command],[],['results.json'],Path('results.json'),
                                       exact_json_results=semantic)
            ordered = '{"b": [1.0,true,{"c":2,"z":0}],"a":1}'
            result = replay(ordered)
            self.assertTrue(result['clean_replay_verified'])
            self.assertEqual(result['equivalent_json_different_bytes'],['results.json'])
            self.assertNotEqual(result['generated_sha256']['results.json'],sha(path))
            self.assertFalse(replay(ordered,False)['clean_replay_verified'])
            for changed in ('1.00000000000000001,true','1,true','"1.0",true',
                            '1.0,1','true,1.0','NaN,true'):
                with self.subTest(changed=changed):
                    self.assertFalse(replay(ordered.replace('1.0,true',changed))['clean_replay_verified'])
            self.assertFalse(replay(ordered.replace('"a":1','"a":1,"a":1'))['clean_replay_verified'])
            rows = '[{"v":1},{"v":2}]'
            path.write_text(rows)
            self.assertTrue(replay(rows)['clean_replay_verified'])
            self.assertFalse(replay(rows,False)['clean_replay_verified'])
            self.assertFalse(replay('[{"v":2},{"v":1}]')['clean_replay_verified'])
            for invalid in ('[]','[{}]','[1]', '[{"v":1,"v":1}]','[{"v":NaN}]'):
                path.write_text(invalid)
                self.assertFalse(replay(invalid)['clean_replay_verified'])

    def test_simulation_replay_has_an_independent_deadline_and_records_the_regenerated_digest(self):
        with TemporaryDirectory() as tmp, patch.dict('os.environ', {'ECON_REPLAY_SECONDS':'750'}):
            root = Path(tmp)
            for name in ('analysis.py','manuscript.tex','results.json'):
                (root/name).write_text('{}')
            receipt = {'release_receipt_sha256':'commit','output_sha256':{p.name:sha(p) for p in root.iterdir()}}
            (root/'receipt.json').write_text(json.dumps(receipt))
            result = {'clean_replay_verified':True,'execution_duration_seconds':232.4,
                      'commands':[{'exit_code':0}], 'errors':[],
                      'generated_sha256':{'results.json':sha(root/'results.json')}}
            with patch('verify_reconstruction_output.run_replication',return_value=result) as run, \
                    patch('verify_reconstruction_output.engine_commands',return_value=[]):
                checks = verify_inputs(root,[],'commit',root,root/'verification')
            self.assertEqual(run.call_args.kwargs['timeout'],750)
            self.assertEqual(checks['regenerated_results_sha256'],sha(root/'results.json'))
            self.assertTrue(checks['clean_data_replay'])
            self.assertFalse(checks['replay_timed_out'])
        with patch.dict('os.environ', {'ECON_REPLAY_SECONDS':'0'}):
            with self.assertRaisesRegex(ValueError,'positive integer'):
                replay_deadline()

    def test_author_recovery_is_bounded_private_and_does_not_replace_a_submission(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            args = (folder / 'packet', {}, 'digest', folder, 'audit', 'model', [480, 1200])
            def interrupted(*params):
                dest = params[3]
                dest.mkdir()
                (dest / 'draft').write_text('private')
                raise subprocess.TimeoutExpired(['private-command'], params[-1])
            with patch('write_from_packet.write_checked_packet', side_effect=interrupted) as attempt:
                for _ in range(2):
                    with self.assertRaises(TurnTimeout):
                        submit(*args)
                self.assertEqual(attempt.call_count, 2)
                self.assertEqual((folder/'interrupted-1/draft').read_text(), 'private')
                self.assertNotIn('private', (folder/'timeout-2.json').read_text())
                signed = {'model':'model','release_receipt_sha256':'digest','author_input_sha256':{},'condition':'audit'}
                (folder/'author').mkdir()
                (folder/'author/receipt.json').write_text(json.dumps(signed))
                self.assertEqual(submit(*args), signed)
                self.assertEqual(attempt.call_count, 2)

    def test_completed_turn_after_deadline_cannot_trigger_a_retry(self):
        exc = subprocess.TimeoutExpired([], 600, output=b'{"type":"turn.completed"}\n')
        with patch('blind_agent_turn.run_turn', side_effect=exc) as client:
            with self.assertRaisesRegex(RuntimeError, 'without retrying'):
                evidence_turn('task', '.', model='model')
            self.assertEqual(client.call_count, 1)
        with TemporaryDirectory() as tmp, patch('write_from_packet.write_checked_packet', side_effect=exc) as author:
            folder = Path(tmp)
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, 'without retrying'):
                    submit(folder / 'packet', {}, 'digest', folder, 'audit', 'model', [480, 1200])
            self.assertEqual(author.call_count, 1)

    def test_text_reader_can_use_review_slot_but_author_cannot(self):
        with TemporaryDirectory() as tmp, patch('blind_agent_turn.model_slot') as slots, \
                patch('blind_agent_turn.account_environment', side_effect=RuntimeError(PLAN_LIMIT)):
            with self.assertRaisesRegex(RuntimeError, PLAN_LIMIT):
                evidence_turn('task', Path(tmp), model='demo', stage='reader')
            slots.assert_called_with(text_review=True, image_review=False)
            with self.assertRaisesRegex(RuntimeError, PLAN_LIMIT):
                run_turn('task', Path(tmp), model='demo')
            slots.assert_called_with(text_review=False, image_review=False)

    def test_evidence_timeout_retries_but_never_rolls_a_new_verdict(self):
        interrupted = subprocess.TimeoutExpired(['sensitive-path'], 720, output=b'Reconnecting...')
        with patch('blind_agent_turn.time.sleep'), patch('blind_agent_turn.run_turn',
                side_effect=[interrupted, ('hold', {'session': 2})]) as turn:
            answer, receipt = evidence_turn('input', '.', model='demo', stage='judge')
        self.assertEqual(answer, 'hold')
        self.assertEqual([c.kwargs['timeout'] for c in turn.call_args_list], [720, 1080])
        self.assertEqual(receipt['interrupted_attempts'], [{'reason':'reconnect-timeout', 'seconds':720}])
        for exc in (RuntimeError(RESERVE_LIMIT), ValueError('unexpected tool activity')):
            with patch('blind_agent_turn.run_turn', side_effect=exc) as client:
                with self.assertRaises(type(exc)):
                    evidence_turn('input', '.', model='demo')
                self.assertEqual(client.call_count, 1)

    def test_image_timeout_splits_once_and_reuses_signed_page_results(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            images = [work / f'{i}.jpg' for i in range(6)]
            for i, path in enumerate(images):
                path.write_bytes(str(i).encode())
            groups = [('main', {i: str(i) for i in range(1, 7)}, images)]
            def ask():
                return list(page_turns(work, 'review', 'assessment', groups, 'model'))
            answers = [TurnTimeout('timeout'), ('{"decision":"hold"}', {'id':1}),
                       ('{"decision":"pass"}', {'id':2})]
            with patch('blind_agent_turn.evidence_turn', side_effect=answers) as client:
                saved = ask()
                self.assertEqual(ask(), saved)
                self.assertEqual(client.call_count, 3)
                self.assertEqual([len(c.kwargs['images']) for c in client.call_args_list], [6,3,3])
            self.assertEqual([list(part[1]) for part in saved], [[1,2,3],[4,5,6]])
            self.assertEqual([part[2]['decision'] for part in saved], ['hold','pass'])
            images[0].write_bytes(b'changed')
            with patch('blind_agent_turn.evidence_turn', return_value=('{}', {})) as client:
                self.assertEqual(len(ask()), 1)
                self.assertEqual(client.call_count, 1)

    def test_hidden_fields_cannot_change_the_author_map_or_vote_in_review(self):
        task = {'question': 'task', 'conditions': {'a':'a', 'b':'b'}, 'required_outputs':['x']}
        checks = research_checks(task)
        self.assertEqual(len(checks), 4)
        self.assertEqual(research_checks({**task,'rubric': ['answer'], 'withheld': 'secret'}), checks)
        source = '% CHECK C01 | open | appendix\nResult at 5\\%\n  % CHECK C02 | supported | Result\n'
        self.assertEqual(check_ledger(source, checks)['missing'], ['C03','C04'])
        self.assertEqual(anonymize(source), 'Result at 5\\%\n')
        declared = '% Recognition disclosure: I remember a named work.\n' + source
        receipt = {'scope_audit': check_ledger(declared, checks)}
        self.assertIn('disclosure submitted', anonymize(declared, receipt))
        self.assertNotIn('named work', anonymize(declared, receipt))
        self.assertNotIn('CHECK', anonymize(declared, receipt))
        self.assertEqual(anonymize(declared, {}), anonymize(source))

    @patch.dict('os.environ', {'ECON_USE_FULL_PLAN':'1'})
    def test_full_plan_allows_the_last_percent_but_requires_verified_quota(self):
        limits = {'primary': {'usedPercent':99.9}, 'secondary': {'usedPercent':55}}
        report = {'ordinaryUsageAllowed':True, 'rateLimits':limits}
        check_reserve(report)
        with self.assertRaisesRegex(RuntimeError, PLAN_LIMIT):
            check_reserve(dict(report, ordinaryUsageAllowed=False))
        for window in limits.values():
            with patch.dict(window, usedPercent=100), self.assertRaisesRegex(RuntimeError, PLAN_LIMIT):
                check_reserve(report)
            with patch.dict(window, usedPercent=None), self.assertRaisesRegex(RuntimeError, UNKNOWN_LIMIT):
                check_reserve(report)

    @patch.dict('os.environ', {'ECON_USE_FULL_PLAN':'0'})
    def test_usage_checks_both_windows_and_requires_a_valid_reading(self):
        limits = {'primary': {'usedPercent': 54.99}, 'secondary': None}
        report = {'ordinaryUsageAllowed': True, 'rateLimits': limits}
        check_reserve(report)
        limits['secondary'] = {'usedPercent': 55}
        with self.assertRaisesRegex(RuntimeError, RESERVE_LIMIT):
            check_reserve(report)
        limits['primary'], limits['secondary'] = limits['secondary'], None
        with self.assertRaisesRegex(RuntimeError, RESERVE_LIMIT):
            check_reserve(report)
        for bad in (None, {}, False, -1, 101, '12', float('nan')):
            limits['primary'] = {'usedPercent': bad}
            with self.assertRaisesRegex(RuntimeError, UNKNOWN_LIMIT):
                check_reserve(report)
        with self.assertRaisesRegex(RuntimeError, UNKNOWN_LIMIT):
            check_reserve(None)

    def test_unavailable_usage_stops_before_exec(self):
        login = subprocess.CompletedProcess([], 0, 'Logged in using ChatGPT', '')
        with TemporaryDirectory() as tmp, patch('blind_agent_turn.read_limits', side_effect=OSError), \
                patch('blind_agent_turn.subprocess.run', return_value=login) as run:
            with self.assertRaisesRegex(RuntimeError, UNKNOWN_LIMIT):
                run_turn('task', Path(tmp))
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0], ['codex', 'login', 'status'])

    def test_contrast_author_uses_only_public_files_and_hides_design_comments(self):
        from write_from_packet import write_checked_packet
        with TemporaryDirectory() as tmp:
            packet = Path(tmp)/'q001'
            packet.mkdir()
            (packet/'public-task.json').write_text('{"mode":"empirical","question":"Compare groups."}')
            names = {'public-task.json':sha(packet/'public-task.json')}
            with self.assertRaisesRegex(ValueError, 'observation files'):
                write_checked_packet(packet,names,'id',Path(tmp)/'out','contrasts','model',60)
            (packet/'inputs').mkdir()
            (packet/'inputs/x.csv').write_text('x\n1\n')
            names['inputs/x.csv'] = sha(packet/'inputs/x.csv')
            def write_draft(prompt, work, model, timeout, private):
                self.assertIn('Empirical design checks', prompt)
                self.assertIn('Compare groups.',prompt)
                self.assertEqual({str(p.relative_to(work)) for p in work.rglob('*') if p.is_file()},set(names))
                (work/'manuscript.tex').write_text(
                    '% Recognition: none\n% CHECK C01 | supported | table 1\n'
                    '% DESIGN units | partial | table 1\n% DESIGN composition | open | no weights\nPaper')
                (work/'results.json').write_text('{}')
                (work/'analysis.py').write_text('pass')
                return {}
            dest = Path(tmp)/'out'
            with patch('write_from_packet.data_turn',side_effect=write_draft):
                receipt = write_checked_packet(packet,names,'id',dest,'contrasts','model',60)
            self.assertEqual(receipt['design_audit']['missing'],['specification'])
            self.assertEqual(receipt['design_audit']['reported']['units']['status'],'partial')
            self.assertEqual(receipt['scope_audit']['missing'],[])
            visible = anonymize((dest/'manuscript.tex').read_text(),receipt)
            self.assertNotIn('DESIGN',visible)
            self.assertIn('disclosure submitted',visible)

    def test_release_blocks_embedded_inputs_even_when_the_pdf_hash_matches(self):
        from verify_reconstruction_output import public_pdf_sha, sha
        path = Path(__file__)
        with patch('subprocess.check_output', return_value=b'0 embedded files\n'):
            self.assertEqual(public_pdf_sha(path), sha(path))
        for output in (b'1 embedded files\n1: inputs/data.csv\n', b'', b'0 embedded files\nextra'):
            with patch('subprocess.check_output', return_value=output), self.assertRaises(ValueError):
                public_pdf_sha(path)

    def test_exec_wrapper_does_not_hide_unapproved_tools(self):
        from datetime import datetime, timezone
        from write_from_packet import data_receipt
        now = datetime.now(timezone.utc)
        wrapper = {'type':'tool_call','tool':'exec','id':'call1'}
        start = {'type':'item.started','item':wrapper}
        done = {'type':'item.completed','item':wrapper}
        command = {'type':'item.completed','item':{'type':'command_execution'}}
        def parse(*items):
            events = [{'type':'thread.started','thread_id':'test'}, *items,
                      {'type':'turn.completed','usage':{}}]
            return data_receipt('\n'.join(map(json.dumps,events)),'model',now,now,60,'hash')
        self.assertEqual(parse(command)['exec_wrappers'],0)
        self.assertEqual(parse(start,command,done)['exec_wrappers'],1)
        begin = {'type':'item.started','item':{'type':'command_execution','id':'job'}}
        finish = dict(begin,type='item.completed')
        wait = dict(done,item=dict(wrapper,tool='wait',id='wait1'))
        self.assertEqual(parse(start,begin,done,wait,finish)['wait_events'],1)
        for bad in [(start,command),(done,command),(start,done),(start,command,done,done),
                    (start,command,done,wait),(begin,wait,finish),(start,begin,done,wait,wait,finish),
                    (start,begin,done,wait,command),(start,begin,done,dict(wait,type='item.started'),finish),
                    (start,begin,done,dict(wait,item=dict(wait['item'],extra='unknown')),finish),
                    (dict(start,item=dict(wrapper,tool='search')),command,done),
                    (start,command,dict(done,item=dict(wrapper,extra='unknown'))),
                    (start,command,dict(start,item={'type':'web_search'}),done)]:
            with self.assertRaises(ValueError):
                parse(*bad)

    def test_rejected_revision_keeps_private_evidence_without_accepting_the_turn(self):
        from revise_reconstruction import produce
        events = ('{"type":"thread.started","thread_id":"test"}\n'
                  '{"type":"item.completed","item":{"type":"unknown"}}\n'
                  '{"type":"turn.completed","usage":{}}\n')
        with TemporaryDirectory() as tmp, patch('write_from_packet.account_environment', return_value={}), \
                patch('write_from_packet.subprocess.Popen') as popen:
            source = Path(tmp)
            for name in ('public-task.json','observations.csv','analysis.py','results.json','manuscript.tex'):
                (source/name).write_text('test')
            proc = popen.return_value.__enter__.return_value
            proc.returncode = 0
            proc.communicate.return_value = events, ''
            with self.assertRaisesRegex(ValueError, 'unexpected author tool'):
                produce('task', source, ['public-task.json','observations.csv'], source, source, 'model', 10)
            args = popen.call_args.args[0]
            self.assertIn('sandbox_workspace_write.exclude_slash_tmp=true',args)
            self.assertIn('sandbox_workspace_write.exclude_tmpdir_env_var=true',args)
            self.assertEqual((source/'response/events.private.jsonl').read_text(), events)
            self.assertEqual((source/'response/analysis.py').read_text(), 'test')
            self.assertFalse((source/'response/run.json').exists())

    def test_interrupted_revision_is_private_and_cannot_be_promoted(self):
        from revise_reconstruction import produce
        with TemporaryDirectory() as tmp, patch('revise_reconstruction.data_turn') as turn:
            root = Path(tmp)
            for name in ('public-task.json','observations.csv','analysis.py','results.json','manuscript.tex'):
                (root/name).write_text('partial')
            turn.side_effect = subprocess.TimeoutExpired([], 10, output=b'partial stream')
            with self.assertRaises(subprocess.TimeoutExpired):
                produce('task', root, ['public-task.json','observations.csv'], root, root, 'model', 10)
            self.assertEqual((root/'interrupted-10s/analysis.py').read_text(), 'partial')
            self.assertEqual((root/'interrupted-10s/events.private.jsonl').read_bytes(), b'partial stream')
            self.assertFalse((root/'response').exists())
            self.assertFalse((root/'author').exists())

    def test_incomplete_data_author_keeps_work_without_a_submission(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            packet = root / 'q001'
            (packet / 'inputs').mkdir(parents=True)
            (packet / 'public-task.json').write_text('{}')
            (packet / 'inputs/input-1.csv').write_text('x\n1\n')
            names = ['public-task.json', 'inputs/input-1.csv']
            frozen = {'files': {'public/' + name: sha(packet / name) for name in names}}
            def interrupted(prompt, work, model, timeout, private):
                (work / 'analysis.py').write_text('partial work')
                raise subprocess.TimeoutExpired([], timeout)
            with patch('write_from_packet.verify_freeze', return_value=(frozen, 'id', names)), \
                    patch('write_from_packet.data_turn', side_effect=interrupted):
                with self.assertRaises(subprocess.TimeoutExpired):
                    write(root / 'frozen', packet, root / 'output', 'standard', 'model', 10)
            self.assertEqual((root / 'output/incomplete/analysis.py').read_text(), 'partial work')
            self.assertFalse((root / 'output/receipt.json').exists())

    def test_quota_stop_leaves_next_paper_pending(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / 'candidates.json'
            manifest.write_text(json.dumps({'cases': [{'id':'q001'}, {'id':'q002'}]}))
            output = root / 'runs'
            for reason in (PLAN_LIMIT, RESERVE_LIMIT, UNKNOWN_LIMIT):
                with patch('run_reconstruction_batch.process', side_effect=RuntimeError(reason)) as process:
                    statuses = run_batch(manifest, output, 'model')
                self.assertEqual(process.call_count, 1)
                self.assertEqual(statuses['q001']['reason'], reason)
                self.assertFalse((output / 'q002').exists())

    def test_fractional_rubric_weights(self):
        rows = rubric_rows([{'id': 'A', 'max_score': 2.0}, {'id': 'B', 'max_score': 1.5}])
        self.assertEqual(rows['A']['allowed_scores'], [0, 1, 2])
        self.assertEqual(rows['B']['allowed_scores'], [0, 0.75, 1.5])

    def test_batch_resumes_only_matching_verified_artifacts(self):
        with TemporaryDirectory() as tmp, patch('verify_reconstruction_output.run_replication') as replay, \
                patch('verify_reconstruction_output.subprocess.run') as build:
            root = Path(tmp)
            output = root/'verification'
            output.mkdir()
            files = ['manuscript.tex','analysis.py','results.json']
            for name in files:
                (root/name).write_text(name)
            receipt = root/'receipt.json'
            receipt.write_text(json.dumps({'release_receipt_sha256':'lock',
                                           'output_sha256':{n:sha(root/n) for n in files}}))
            pdf = output/'manuscript.pdf'
            pdf.write_bytes(b'preserved')
            checked = {'receipt_sha256':sha(receipt),'clean_data_replay':True,'tex_exit':0,'pdf_sha256':sha(pdf)}
            (output/'verification.json').write_text(json.dumps(checked))
            def resume():
                return verify_inputs(root, [], 'lock', root, output, resume=True)
            self.assertEqual(resume(), checked)
            pdf.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'checkpoint changed'):
                resume()
            pdf.write_bytes(b'preserved')
            receipt.write_text(receipt.read_text()+'\n')
            with self.assertRaisesRegex(ValueError,'checkpoint changed'):
                resume()
            (root/'analysis.py').write_text('changed')
            with self.assertRaisesRegex(ValueError,'unverified submission'):
                resume()
            replay.assert_not_called()
            build.assert_not_called()

    def test_incomplete_second_pass_cannot_leave_a_verified_pdf(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            manuscript = root / 'manuscript.tex'
            manuscript.write_text('example')
            receipt = {'release_receipt_sha256': 'lock', 'output_sha256': {manuscript.name: sha(manuscript)}}
            (root / 'receipt.json').write_text(json.dumps(receipt))
            output = root / 'verified'
            output.mkdir()
            (output / 'manuscript.pdf').write_bytes(b'previous build')
            with patch('verify_reconstruction_output.verify_freeze', return_value=({}, 'lock', [])), \
                    patch('verify_reconstruction_output.subprocess.run',
                          side_effect=[subprocess.CompletedProcess([], 0), subprocess.TimeoutExpired([], 90)]):
                checks = verify(root / 'frozen', root, output)
            self.assertEqual(checks['tex_error'], 'TimeoutExpired')
            self.assertIsNone(checks['tex_exit'])
            self.assertFalse((output / 'manuscript.pdf').exists())

    def test_image_turn_pipes_prompt_without_an_extra_image_path(self):
        with TemporaryDirectory() as tmp, patch('blind_agent_turn.account_environment',return_value={}), \
                patch('blind_agent_turn.subprocess.run', side_effect=TimeoutError) as run:
            page = Path(tmp).resolve() / 'page.jpg'
            with self.assertRaises(TimeoutError):
                run_turn('task', Path(tmp), images=[page])
            self.assertEqual(run.call_args.args[0][-2:], ['-i', str(page)])
            self.assertEqual(run.call_args.kwargs['input'], 'task')

    def test_tool_activity_cannot_be_scored_as_blind(self):
        events = [{'type':'thread.started','thread_id':'test'},
                  {'type':'item.started','item':{'type':'command_execution'}}]
        result = subprocess.CompletedProcess([],0,'\n'.join(map(json.dumps,events)), '')
        with TemporaryDirectory() as tmp, patch('blind_agent_turn.account_environment',return_value={}), \
                patch('blind_agent_turn.subprocess.run',return_value=result):
            with self.assertRaisesRegex(ValueError,'unexpected tool activity'):
                run_turn('task',Path(tmp))

    def test_reconnect_requires_one_successful_tool_free_turn(self):
        start = {'type':'thread.started','thread_id':'test'}
        retry = {'type':'error','message':'Reconnecting... 1/5 (retrying)'}
        reply = {'type':'item.completed','item':{'type':'agent_message','text':'answer'}}
        done = {'type':'turn.completed','usage':{'input_tokens':5}}
        def submit(events):
            result = subprocess.CompletedProcess([], 0, '\n'.join(map(json.dumps, events)), '')
            with TemporaryDirectory() as tmp, patch('blind_agent_turn.account_environment', return_value={}), \
                    patch('blind_agent_turn.subprocess.run', return_value=result):
                return run_turn('task', Path(tmp))
        answer, receipt = submit([start, retry, reply, done])
        self.assertEqual((answer, receipt['reconnects']), ('answer', 1))
        for events in ([start, retry, reply], [start, reply, done, retry],
                       [start, retry, {'type':'turn.failed'}, reply, done],
                       [start, {'type':'error','message':'bad input'}, reply, done],
                       [start, retry, {'type':'item.started','item':{'type':'command_execution'}}, reply, done],
                       [start, retry, start, reply, done], [start, retry, reply, done, done]):
            with self.assertRaises(ValueError):
                submit(events)

    def test_committed_scores_cannot_be_reused_on_revised_manuscript(self):
        rows=rubric_rows([{'id':'T','max_points':4,'criteria':[{'points':3,'criterion':'general proof'},
                                                              {'points':1,'criterion':'boundary'}]}])
        result={'items':{'T.1':{'score':1.5,'evidence':'Proof covers the restricted domain in Section 2.'},
                         'T.2':{'score':0,'evidence':'Boundary absent.'}},
                'summary':'Partial treatment','critical_errors':[]}
        with TemporaryDirectory() as tmp, patch('score_reconstruction.evidence_turn',return_value=(json.dumps(result),{})) as client:
            dest=Path(tmp)/'locked.json'
            saved=adjudicate('grade',rows,dest,'model',{'manuscript':'a'})
            self.assertEqual((saved['total'],saved['denominator']),(1.5,4))
            self.assertEqual(adjudicate('grade',rows,dest,'model',{'manuscript':'a'}),saved)
            with self.assertRaisesRegex(ValueError,'different evidence'):
                adjudicate('grade',rows,dest,'model',{'manuscript':'b'})
            self.assertEqual(client.call_count,1)


if __name__=='__main__':
    unittest.main()
