import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import revise_reconstruction as loop
from curate_benchmarks import sha, read_record


class EditorialTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.packet = self.root/'packet'
        self.packet.mkdir()
        loop.record(self.packet/'public-task.json', {'question':'public problem'})
        self.expected = {'public-task.json':sha(self.packet/'public-task.json')}
        self.source = self.root/'source'
        self.source.mkdir()
        (self.source/'manuscript.tex').write_text(
            '\\documentclass{article}\n% Private target identity\n\\begin{document}\nInitial draft.\n\\end{document}\n')
        loop.record(self.source/'receipt.json', {'author_input_sha256':self.expected, 'condition':'audit',
                    'release_receipt_sha256':'frozen', 'session_sha256':'s0','end_utc':'0',
                    'output_sha256':{'manuscript.tex':sha(self.source/'manuscript.tex')}})
        for name in ('quality.json','fidelity.json','referee.json','reference.txt'):
            (self.source/name).write_text('private scoring sentinel')
        self.prompts = []
        self.args = (self.packet,self.expected,'frozen',self.source,self.root/'edits','test-model')

    def reply(self, prompt, work, **kwargs):
        self.prompts.append(prompt)
        self.assertFalse(list(Path(work).iterdir()))
        index = len(self.prompts)
        receipt = {'start_utc':str(index), 'end_utc':str(index), 'tool_calls':0, 'model':'test-model',
                   'prompt_sha256':loop.digest(prompt), 'session_sha256':f's{index}'}
        if index%2:
            return f'PATH A\nConsider test {index}\nPATH B\nAnother case\nCHECKS\nPrivileged-to-round-{index}', receipt
        return ('% Recognition: none\n% PATH A: proof\n% PATH B: example\n% CHECKS: done\n'
                f'@@ 3 3 @@\nRevised claim {index}.\n@@ END @@'), receipt

    def verify(self, packet, names, commitment, submission, target):
        target.mkdir()
        (target/'manuscript.pdf').write_text('render')
        loop.record(target/'verification.json', {'pdf_sha256':sha(target/'manuscript.pdf')})

    def test_fresh_reviewers_receive_latest_draft_only_and_restart_is_inert(self):
        with patch.object(loop,'run_turn',self.reply), patch.object(loop,'evidence_turn',self.reply), \
                patch.object(loop,'verify_inputs',self.verify):
            final = loop.editorial_loop(*self.args)
            self.assertEqual(final, loop.editorial_loop(*self.args))
            self.assertEqual(len(self.prompts),4)
            self.assertIn('Revised claim 2',self.prompts[2])
            self.assertIn('Privileged-to-round-1',self.prompts[1])
            self.assertNotIn('Privileged-to-round-1',self.prompts[2]+self.prompts[3])
            self.assertTrue(all('public problem' in p and 'scoring sentinel' not in p
                                and 'Private target identity' not in p for p in self.prompts))
            self.assertIn('Revised claim 4',(final/'author/manuscript.tex').read_text())
            (self.root/'edits/round1/author/manuscript.tex').write_text('tampered')
            with self.assertRaisesRegex(ValueError,'changed draft'):
                loop.editorial_loop(*self.args)

    def test_no_cross_packet_or_extra_inputs(self):
        (self.packet/'fidelity.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'unexpected file'):
            loop.editorial_loop(*self.args)

    def test_empirical_revision_restricts_paths_but_preserves_old_requests(self):
        (self.packet/'data.csv').write_text('x\n1\n')
        self.expected['data.csv'] = sha(self.packet/'data.csv')
        folder = self.root/'round'
        folder.mkdir()
        parent = sha(self.source/'receipt.json')
        loop.record(folder/'referee.json',dict(report='review',parent=parent))
        args = (*self.args[:4],folder,1,'review','test-model')
        with patch.object(loop,'checked_draft'), patch.object(loop,'produce',side_effect=InterruptedError) as run:
            for _ in range(2):
                with self.assertRaises(InterruptedError):
                    loop.revise(*args)
                self.assertIn('Use relative paths',run.call_args.args[0])
            path = folder/'request.json'
            legacy = read_record(path)
            self.assertTrue(legacy.pop('relative_paths'))
            original = loop.author_prompt(1,self.packet,'review',self.source,True)
            legacy['prompt_sha256'] = loop.digest(original)
            path.write_text(json.dumps(legacy))
            with self.assertRaises(InterruptedError):
                loop.revise(*args)
            self.assertEqual(run.call_args.args[0],original)

    def test_independent_claim_check_is_replayed_and_bound_to_second_review(self):
        with self.assertRaisesRegex(ValueError,'checks require data'):
            loop.editorial_loop(*self.args,replication_check=True)
        (self.packet/'data.csv').write_text('x\n3\n')
        self.expected['data.csv']=sha(self.packet/'data.csv')
        prior=read_record(self.source/'receipt.json')
        prior['author_input_sha256']=self.expected
        for name,body in [('analysis.py','pass'),('results.json','{"claimed":4}')]:
            (self.source/name).write_text(body)
            prior['output_sha256'][name]=sha(self.source/name)
        (self.source/'receipt.json').write_text(json.dumps(prior))
        args=self.packet,self.source,self.root/'round2',2,prior,'test-model'
        findings='{"count":"one row","claim":"independent check found three"}'
        def check(prompt,work,model,seconds,stage):
            self.assertNotIn('scoring sentinel',prompt)
            self.assertNotIn('Private target identity',prompt)
            self.assertEqual({p.name for p in work.iterdir()},set(self.expected))
            (work/'check.py').write_text('check')
            (work/'checks.json').write_text(findings)
            trace=stage/'events.private.jsonl'
            trace.write_text('check events')
            return dict(model=model,session_sha256='checker',prompt_sha256=loop.digest(prompt),
                        events_sha256=sha(trace),start_utc='0a',end_utc='0b')
        def execute(command,work,env,timeout):
            self.assertEqual({p.name for p in work.iterdir()},set(self.expected)|{'check.py'})
            self.assertEqual(timeout,120)
            (work/'checks.json').write_text(findings)
            return dict(passed=True)
        with patch.object(loop,'evidence_turn',self.reply), patch.object(loop,'data_turn',side_effect=check) as reader, \
                patch.object(loop,'run_command',side_effect=execute) as replay:
            for _ in range(2):
                report=loop.review(*args,replication_check=True)
                self.assertNotIn('independent check found three',report)
            self.assertEqual((reader.call_count,replay.call_count,len(self.prompts)),(1,1,1))
            self.assertIn('independent check found three',self.prompts[0])
            with self.assertRaisesRegex(ValueError,'cannot be dropped'):
                loop.review(*args)
            (args[2]/'replication/checks.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'unverified replication check'):
                loop.review(*args,replication_check=True)

    def test_staged_simulation_runs_outside_author_turns_and_resumes(self):
        self.check_staged_simulation(extend=False)

    def test_extend_timed_out_simulation_without_resampling(self):
        self.check_staged_simulation(extend=True)

    def check_staged_simulation(self, extend):
        data = self.packet/'data.csv'
        data.write_text('x\n3\n')
        self.expected[data.name] = sha(data)
        receipt = read_record(self.source/'receipt.json')
        receipt['author_input_sha256'] = self.expected
        for name,body in [('analysis.py','pass'),('results.json','{"prior":1}')]:
            (self.source/name).write_text(body)
            receipt['output_sha256'][name] = sha(self.source/name)
        (self.source/'receipt.json').write_text(json.dumps(receipt))
        def prepare(prompt,work,model,seconds,stage):
            self.assertNotIn('scoring sentinel',prompt)
            self.assertIn('smoke tests',prompt)
            (work/'analysis.py').write_text('print(3)')
            trace = stage/'events.private.jsonl'
            trace.write_text('events')
            return dict(model=model,session_sha256='analyst',prompt_sha256=loop.digest(prompt),
                        events_sha256=sha(trace),start_utc='1a',end_utc='1b')
        def execute(command,work,env,timeout):
            if timeout==50:
                return dict(passed=False,exit_code=-1,stderr='command timed out after 50 seconds')
            self.assertEqual(timeout,150)
            self.assertNotIn('TOKEN',env)
            self.assertEqual({x.name for x in work.iterdir()},{'analysis.py','public-task.json','data.csv'})
            (work/'results.json').write_text('{"production":3}')
            return dict(passed=True,duration_seconds=9)
        def verify(packet,names,commitment,author,target):
            self.assertEqual((author/'results.json').read_text(),'{"production":3}')
            target.mkdir()
            (target/'manuscript.pdf').write_text('render')
            loop.record(target/'verification.json',dict(clean_data_replay=True,pdf_sha256=sha(target/'manuscript.pdf')))
        with patch.object(loop,'run_turn',self.reply), patch.object(loop,'evidence_turn',self.reply), \
                patch.object(loop,'data_turn',side_effect=prepare) as code, \
                patch.object(loop,'run_command',side_effect=execute) as compute, \
                patch.object(loop,'verify_inputs',verify):
            if extend:
                with self.assertRaisesRegex(RuntimeError,'production analysis failed'):
                    loop.editorial_loop(*self.args,stop_after='revise1',compute_seconds=50)
                with self.assertRaisesRegex(ValueError,'inspect failed production'):
                    loop.editorial_loop(*self.args,stop_after='revise1',compute_seconds=50)
            for _ in range(2):
                out = loop.editorial_loop(*self.args,stop_after='revise1',compute_seconds=150)
            self.assertEqual(len(self.prompts),2)
            self.assertIn('{"production":3}', self.prompts[-1])
            self.assertEqual(code.call_count,1)
            self.assertEqual(compute.call_count,2 if extend else 1)
            stage = out/'analysis-stage'
            if extend:
                self.assertEqual(read_record(stage/'extension.json')['timeout_sha256'],sha(stage/'failed.private.json'))
            with self.assertRaisesRegex(ValueError,'production extension changed' if extend else 'analysis request changed'):
                loop.editorial_loop(*self.args,stop_after='revise1',compute_seconds=151)
            (out/'analysis-stage/results.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'production evidence changed'):
                loop.editorial_loop(*self.args,stop_after='revise1',compute_seconds=150)

    def independent_draft(self, session='other', end='0'):
        folder = self.root/'alternative'
        folder.mkdir()
        paper = folder/'manuscript.tex'
        paper.write_text('% Recognition: hidden author comment\nAlternative analysis.\n')
        (folder/'fidelity.json').write_text('sealed grade')
        receipt = dict(read_record(self.source/'receipt.json'), model='test-model',
                       session_sha256=session, end_utc=end, output_sha256={'manuscript.tex':sha(paper)})
        loop.record(folder/'receipt.json',receipt)
        return folder

    def test_initial_inventory_is_private_to_first_referee(self):
        other = self.independent_draft()
        def respond(prompt, work, **kwargs):
            if 'separate evidence reader' not in prompt:
                return self.reply(prompt, work, **kwargs)
            self.assertIn('Alternative analysis.', prompt)
            self.assertNotIn('scoring sentinel', prompt)
            return 'MAIN ONLY\ninventory sentinel\nPARALLEL ONLY\nnotes', dict(
                model='test-model', tool_calls=0, session_sha256='reader', start_utc='0.1', end_utc='0.2',
                prompt_sha256=loop.digest(prompt))
        with patch.object(loop,'run_turn',self.reply), patch.object(loop,'evidence_turn',respond), \
                patch.object(loop,'verify_inputs',self.verify):
            with self.assertRaisesRegex(ValueError,'requires two drafts'):
                loop.editorial_loop(*self.args,inventory_first=True)
            final = loop.editorial_loop(*self.args,second=other,inventory_first=True)
            self.assertEqual(final,loop.editorial_loop(*self.args,second=other,inventory_first=True))
            self.assertEqual([True,False,False,False],['inventory sentinel' in p for p in self.prompts])
            self.assertFalse((final/'inventory.json').exists())
            with self.assertRaisesRegex(ValueError,'invalid referee evidence'):
                loop.editorial_loop(*self.args,second=other)

    def test_comparison_reaches_only_first_referee_and_is_committed(self):
        other = self.independent_draft()
        with patch.object(loop,'run_turn',self.reply), patch.object(loop,'evidence_turn',self.reply), \
                patch.object(loop,'verify_inputs',self.verify):
            final = loop.editorial_loop(*self.args,second=other)
            self.assertEqual(final,loop.editorial_loop(*self.args,second=other))
            self.assertEqual(['Alternative analysis.' in p for p in self.prompts],[True,False,False,False])
            self.assertFalse(any('hidden author comment' in p or 'sealed grade' in p for p in self.prompts))
            report = read_record(final.parent/'round1/referee.json')
            self.assertEqual(report['second_parent'],sha(other/'receipt.json'))
            self.assertEqual(report['comparison_guide'],sha(loop.COMPARISON_GUIDE))
            self.assertNotIn('second_parent',read_record(final/'referee.json'))
            with self.assertRaisesRegex(ValueError,'invalid referee evidence'):
                loop.editorial_loop(*self.args)
            (other/'manuscript.tex').write_text('modified')
            with self.assertRaisesRegex(ValueError,'changed draft'):
                loop.editorial_loop(*self.args,second=other)
            self.assertEqual(len(self.prompts),4)

    def test_reconcile_shares_only_the_parallel_work_with_the_referee(self):
        with patch.object(loop,'run_turn',self.reply), patch.object(loop,'evidence_turn',self.reply), \
                patch.object(loop,'verify_inputs',self.verify):
            main = loop.editorial_loop(*self.args)/'author'
            other = loop.editorial_loop(*self.args[:4],self.root/'other','test-model',
                                       second=self.independent_draft())/'author'
            (other/'fidelity.json').write_text('scoring sentinel')
            prior = read_record(main/'receipt.json')
            args = self.packet,main,self.root/'cross',1,prior,'test-model',other
            with self.assertRaisesRegex(ValueError,'independent initial draft'):
                loop.review(*args)
            report = loop.review(*args,parallel=True)
            self.assertEqual(report,loop.review(*args,parallel=True))
            self.assertEqual(len(self.prompts),9)
            self.assertIn('parallel_revision',self.prompts[-1])
            self.assertIn('Revised claim 8',self.prompts[-1])
            self.assertNotIn('scoring sentinel',self.prompts[-1])
            author = loop.author_prompt(1,self.packet,report,main,False)
            self.assertIn('Revised claim 4',author)
            self.assertNotIn('Revised claim 8',author)
            record = read_record(self.root/'cross/referee.json')
            self.assertEqual(record['comparison_guide'],sha(loop.RECONCILE_GUIDE))
            self.assertEqual(record['second_parent'],sha(other/'receipt.json'))
            folder = self.root/'inventory'
            inputs = self.packet,main,folder,1,prior,'test-model',other
            with self.assertRaisesRegex(ValueError,'expected an independent initial draft'):
                loop.review(*inputs,inventory_first=True)
            def respond(prompt, *unused, **kwargs):
                self.assertNotIn('scoring sentinel',prompt)
                reader = not (folder/'inventory.json').exists()
                text = 'MAIN ONLY\nprivate list\nPARALLEL ONLY\ngap' if reader else report
                stamp = '91' if reader else '92'
                return text, dict(start_utc=stamp,end_utc=stamp,session_sha256=stamp,model='test-model',
                                  prompt_sha256=loop.digest(prompt),tool_calls=0)
            with patch.object(loop,'evidence_turn',side_effect=respond) as calls:
                for _ in range(2):
                    result = loop.review(*inputs,parallel=True,inventory_first=True)
                self.assertEqual(calls.call_count,2)
                self.assertIn('private list',calls.call_args.args[0])
                self.assertNotIn('private list',loop.author_prompt(1,self.packet,result,main,False))
                self.assertEqual(read_record(folder/'referee.json')['inventory_sha256'],sha(folder/'inventory.json'))
                path = folder/'inventory.json'
                path.write_text(path.read_text().replace('private list','edited list'))
                with self.assertRaisesRegex(ValueError,'invalid referee evidence'):
                    loop.review(*inputs,parallel=True,inventory_first=True)
                self.assertEqual(calls.call_count,2)
            (other.parent/'verification/manuscript.pdf').write_text('changed')
            with self.assertRaisesRegex(ValueError,'unverified revision'):
                loop.review(*args,parallel=True)

    def test_second_author_must_be_independent(self):
        other = self.independent_draft(session='s0')
        with self.assertRaisesRegex(ValueError,'session reused'):
            loop.editorial_loop(*self.args,second=other)
        with self.assertRaisesRegex(ValueError,'only the first referee'):
            loop.referee_prompt(self.packet,self.source,2,{'manuscript.tex'},other)
        with self.assertRaisesRegex(ValueError,'unexpected review material'):
            loop.blind_evidence(self.source,{'manuscript.tex','fidelity.json'})

    def test_bulk_diagnostics_are_disclosed_without_dropping_grid_cells(self):
        path = self.source/'results.json'
        experiment = [{'id':n, 'rate':0.37, 'widths':list(range(800))} for n in range(36)]
        loop.record(path,{'simulation':experiment,'estimate':0.02})
        original = sha(path)
        text = loop.results_evidence(path,limit=10000)
        self.assertLessEqual(len(text.encode()),10000)
        self.assertEqual(sha(path),original)
        preview = json.loads(text)
        self.assertEqual(preview['full_file_sha256'],original)
        self.assertIn('Partial',preview['review_notice'])
        self.assertEqual(preview['data']['estimate'],0.02)
        self.assertEqual([row['id'] for row in preview['data']['simulation']],list(range(36)))
        self.assertEqual(preview['data']['simulation'][0]['widths']['selected'],
                         {'0':0,'400':400,'799':799})
        with self.assertRaisesRegex(ValueError,'exceed review context'):
            loop.results_evidence(path,limit=5)
        path.write_text(' { "tiny": 1 } ')
        self.assertEqual(loop.results_evidence(path),path.read_text())

    def test_comparison_waits_for_both_drafts(self):
        other = self.independent_draft(end='9')
        with patch.object(loop,'evidence_turn',self.reply):
            with self.assertRaisesRegex(ValueError,'invalid referee evidence'):
                loop.editorial_loop(*self.args,second=other)

    def test_reject_overlapping_or_truncated_patches(self):
        original = 'intro\ntext\n\\end{document}\n'
        for changes in ('@@ 2 2 @@\nx', '@@ 2 2 @@\nx\n@@ END @@\n@@ 2 2 @@\ny\n@@ END @@'):
            with self.assertRaises(ValueError):
                loop.apply_edits(original,changes)

    def test_no_repeat_on_an_incomplete_referee_report(self):
        with patch.object(loop,'evidence_turn',side_effect=lambda *a,**kw: ('missing paths',self.reply(*a,**kw)[1])):
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, 'inspect referee'):
                    loop.editorial_loop(*self.args)
            self.assertEqual(len(self.prompts),1)

    def test_team_entrypoint_dispatches_blind_mode(self):
        import run_research_team
        with patch.object(sys, 'argv', ['run_research_team.py','reconstruct','in','out','--compare-drafts',
                                        '--second-draft','--inventory-first','--compute-seconds','7200',
                                        '--replication-check']), \
                patch('run_reconstruction_batch.run', return_value={}) as launch, \
                patch('run_research_team.run') as original:
            self.assertEqual(run_research_team.main(),0)
            original.assert_not_called()
            self.assertEqual(launch.call_args.args[-4:],('audit',None,2,True))
            self.assertEqual(launch.call_args.kwargs,dict(second_draft=True,inventory_first=True,
                                                          compute_seconds=7200,replication_check=True))

    def test_invalid_batch_variants_rejected_before_reading(self):
        from run_reconstruction_batch import run
        with self.assertRaisesRegex(ValueError,'second draft'):
            run(None,None,'test',inventory_first=True)
        with self.assertRaisesRegex(ValueError,'replication checks'):
            run(None,None,'test',replication_check=True,rounds=0)
        for settings in [dict(compute_seconds=-1),dict(compute_seconds=100,rounds=0)]:
            with self.assertRaisesRegex(ValueError,'staged analysis'):
                run(None,None,'test',**settings)

    def test_paired_change_reports_regressions_and_rejects_unmatched_rubrics(self):
        from run_reconstruction_batch import paired_change
        for folder, total in ((self.packet, 3),(self.source, 2)):
            (folder/'fidelity.json').write_text(json.dumps({'total':total, 'denominator':4,
                                                           'items':{'a':{'score':total}}}))
        change = paired_change(self.packet,self.source)
        self.assertEqual(change['change_pp'],-25)
        self.assertEqual(change['item_changes'],{'a':[3,2]})
        f = self.source/'fidelity.json'
        f.write_text(json.dumps(dict(read_record(f),denominator=5)))
        with self.assertRaises(ValueError):
            paired_change(self.packet,self.source)

    def test_second_draft_locks_all_three_quality_grades_before_source_access(self):
        import run_reconstruction_batch as batch
        from contextlib import ExitStack
        runs, events = self.root/'runs', []
        runs.mkdir()
        checks = {'pdf_sha256':'verified','clean_data_replay':True}
        def write(packet, expected, commitment, folder, condition, model, limits):
            events.append(('write',condition))
            return {'output_sha256':{'analysis.py':'a'}}
        def edit(packet, expected, commitment, submitted, folder, model, *, second=None,
                 inventory_first=False, compute_seconds=None, replication_check=False):
            events.append(('edit',folder.name))
            self.assertEqual(submitted,runs/'author')
            self.assertEqual(inventory_first,folder!=runs)
            self.assertEqual(compute_seconds,7200)
            self.assertTrue(replication_check)
            if folder != runs:
                self.assertEqual(second,runs/'independent/author')
            else:
                self.assertIsNone(second)
            final = folder/'round2'
            (final/'verification').mkdir(parents=True)
            loop.record(final/'verification/verification.json',checks)
            return final
        def grade(frozen, submitted, output, *, model, phase='both'):
            events.append((phase,str(submitted.parent.relative_to(runs))))
            return {'met_frozen_rubric':False}
        entry = {'q01':{'status':'review-pass'}}
        stamp = {'files':{'public/public-task.json':'hash','public/inputs/input-1.csv':'hash2'}}
        with ExitStack() as stack:
            for name, result in [('batch',entry),('read_candidates',entry),('verify', checks),
                                 ('verify_freeze',(stamp,'seal',['public-task.json','inputs/input-1.csv'])),('paired_change',{})]:
                stack.enter_context(patch.object(batch,name,return_value=result))
            for name, func in [('submit',write),('editorial_loop',edit),('score',grade)]:
                stack.enter_context(patch.object(batch,name,side_effect=func))
            args = self.root, {'id':'q01'}, runs, 'model', 1200
            result = batch.process(*args,compare_drafts=True,second_draft=True,inventory_first=True,
                                   compute_seconds=7200,replication_check=True)
            self.assertEqual(result['final_submission'],'comparison/round2/author')
            self.assertIn('comparison_vs_ordinary',result)
            self.assertEqual(events,[('write','audit'),('write','coverage'),('edit','runs'),('edit','comparison')]
                             + [(phase,arm) for phase in ('quality','both')
                                for arm in ('.','round2','comparison/round2')])
            (runs/'review').mkdir()
            loop.record(runs/'review/quality.json',{})
            with self.assertRaisesRegex(ValueError,'grading already started'):
                batch.process(*args,compare_drafts=True,second_draft=True)

    def test_jsonl_does_not_split_unicode_newlines_in_results(self):
        from blind_agent_turn import json_events
        message = {'type':'item.completed','text':'lines\u2028continued\u0085and\u2029complete'}
        events = json_events(json.dumps(message,ensure_ascii=False)+'\n{"type":"turn.completed"}\n')
        self.assertEqual(events, [message, {'type':'turn.completed'}])
        with self.assertRaises(json.JSONDecodeError):
            json_events('{"text":"truncated')

    def test_older_waiters_have_priority_and_stale_tickets_are_reclaimed(self):
        import blind_agent_turn as agent
        queue = self.root/f'econ-reconstruction-{agent.os.getuid()}-queue'
        queue.mkdir(mode=0o700)
        abandoned = queue/'000.general.wait'
        abandoned.touch()
        with patch('blind_agent_turn.tempfile.gettempdir',return_value=str(self.root)), \
                patch('blind_agent_turn.time.sleep',side_effect=RuntimeError('queued')), \
                patch.dict('os.environ', {'ECON_TEXT_REVIEW_LANE':'1'}):
            with agent._waiting_ticket(queue,False):
                with self.assertRaisesRegex(RuntimeError,'queued'), agent.model_slot():
                    self.fail('new arrival passed a live waiter')
                self.assertFalse(abandoned.exists())
                with agent.model_slot(text_review=True):
                    self.assertEqual(len(list(queue.glob('*.wait'))),1)
            with agent._waiting_ticket(queue,True):
                with self.assertRaisesRegex(RuntimeError,'queued'), agent.model_slot(text_review=True):
                    self.fail('new review passed a waiting review')
            with agent.model_slot(), agent.model_slot():
                self.assertEqual(list(queue.iterdir()),[])

    def test_extra_slot_is_shared_by_enabled_reviews_only(self):
        import blind_agent_turn as agent
        with patch('blind_agent_turn.tempfile.gettempdir',return_value=str(self.root)), \
                patch('blind_agent_turn.time.sleep',side_effect=RuntimeError('queued')), \
                patch.dict('os.environ', {'ECON_TEXT_REVIEW_LANE':'0','ECON_IMAGE_REVIEW_LANE':'0'}), \
                agent.model_slot(), agent.model_slot():
            with self.assertRaisesRegex(RuntimeError, 'queued'), agent.model_slot(text_review=True):
                self.fail('third slot should be off')
            with patch.dict('os.environ', {'ECON_TEXT_REVIEW_LANE':'1'}):
                with self.assertRaisesRegex(RuntimeError,'queued'), agent.model_slot():
                    self.fail('general worker used review slot')
                with self.assertRaisesRegex(RuntimeError, 'queued'), agent.model_slot(image_review=True):
                    self.fail('images were not enabled')
                with patch.dict('os.environ', {'ECON_IMAGE_REVIEW_LANE':'1'}), agent.model_slot(image_review=True):
                    with self.assertRaisesRegex(RuntimeError, 'queued'), agent.model_slot(text_review=True):
                        self.fail('the two review types must share one slot')
                    with self.assertRaisesRegex(RuntimeError, 'queued'), agent.model_slot(image_review=True):
                        self.fail('unbounded image jobs')
                with agent.model_slot(text_review=True):
                    with self.assertRaisesRegex(RuntimeError,'queued'), agent.model_slot(text_review=True):
                        self.fail('unbounded text jobs')
