import json
import runpy
import shlex
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import compare_reconstruction as c
import evolve_reconstruction as e
from curate_benchmarks import review_case
from extend_reconstruction import extend
from read_benchmarks import REVIEW, reconcile_pages, review_instructions, review_packet
from verify_reconstruction_output import recorded_template


class Comparison(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.trial = object.__new__(c.Trial)
        self.trial.root = self.root
        self.trial.packet = self.root/'public'
        self.trial.model = 'model'
        self.trial.release = 'release'
        self.trial.sources = ['source']
        self.trial.verified = Mock()

    def test_extension_preserves_the_question_and_maps_only_new_fields(self):
        task = dict(id='q1', question='Why?', conditions={'place':'region'})
        private = dict(field_sources={}, gaps=['records'], rubric=['item'])
        item = dict(text='Which years?',source='article',pages=[2,3],reason='range')
        with self.assertRaises(ValueError):
            extend(task,private,'q1',{'time':item})
        extend(task,private,'q2',{'time':item})
        self.assertEqual(task,dict(id='q2',question='Why?',conditions={'place':'region','time':'Which years?'}))
        self.assertEqual(private,dict(gaps=['records'],rubric=['item'],
            field_sources={'conditions.time':dict(source='article',pages=[2,3],reason='range')}))
        with self.assertRaises(ValueError):
            extend(task,private,'q3',{'place':item})

    def test_joint_panels_reverse_the_labels_without_sharing_scores(self):
        self.check_panel(c.ARMS)

    def test_four_arm_panel(self):
        self.check_panel(c.EVOLUTION)

    def test_frontier_and_incumbent_protection(self):
        design = {k:dict(score=1,at='table') for k in e.DESIGN}
        claims = [dict(claim='a',at='p1',supported=True,targets=[1,2]),
                  dict(claim='b',at='p2',supported=False,targets=[3])]
        self.assertTrue(e.valid_claims(claims))
        self.assertTrue(e.valid_design(design))
        for bad in ([0],[True],[1,1],[9]):
            self.assertFalse(e.valid_claims([dict(claims[0],targets=bad)]))
        self.assertFalse(e.valid_claims(claims+claims))
        self.assertFalse(e.valid_design(dict(design,model=dict(at='p2',score=True))))
        first = e.measure(dict(design=design,claims=claims))
        self.assertEqual((first['precision'],first['recall']),(.5,.25))
        self.assertAlmostEqual(first['f1'],1/3)
        claims[1]['supported'] = True
        better = e.measure(dict(design=design,claims=claims))
        lost = dict(better,targets=[2,3,4])
        metrics = dict(a=first,b=better,c=lost)
        self.assertEqual(e.frontier(metrics),['b','c'])
        self.assertFalse(e.preserves(dict(better,design=[2,0,2]),first))
        self.trial.note = Mock()
        def compare(other):
            return e.challenge(self.trial,self.root,dict(a='old',b='new'),metrics,'a',other)
        self.assertEqual(compare('c'),'a')
        self.trial.note.assert_not_called()
        for votes,winner in [('YY','a'),('YX','b')]:
            self.trial.note.side_effect = [dict(choice=v) for v in votes]
            self.assertEqual(compare('b'),winner)
            self.assertEqual(self.trial.note.call_args.args[2],{'X':'new','Y':'old'})
        feedback = []
        self.trial.note.side_effect = [dict(choice='tie',reason='gap'),dict(choice='X',reason='gain')]
        self.assertEqual(e.challenge(self.trial,self.root,dict(a='old',b='new'),metrics,'a','b',feedback),'a')
        self.assertEqual([v['labels']['X'] for v in feedback],['a','b'])
        self.assertEqual([v['reason'] for v in feedback],['gap','gain'])

    def test_claim_matches_cannot_reward_duplicates_or_unsupported_results(self):
        pair = dict(paper=1,reference=1,reason='same estimand')
        claims = [dict(supported=True),dict(supported=False),dict(supported=True)]
        def score(matches):
            return e.claim_scores(matches,claims,['a','b'])
        self.assertEqual(score([pair]),dict(matches=1,reported=3,reference=2,precision=1/3,recall=.5,f1=.4))
        self.assertEqual(score([])['f1'],0)
        for bad in (dict(paper=3),dict(reference=2),dict(paper=2,reference=2),dict(paper=0,reference=2)):
            with self.assertRaises(ValueError):
                score([pair,dict(pair,**bad)])

    def test_reuse_checks_the_release_before_copy_and_no_evolution_after_grade(self):
        old = self.root/'prior'
        (old/'original').mkdir(parents=True)
        c.record(old/'grade-lock.json',{a:{} for a in c.ARMS})
        c.record(old/'original/locked.json',dict(model='model',release='other'))
        with self.assertRaisesRegex(ValueError,'control mismatch'):
            e.controls(self.trial,old)
        self.assertFalse((self.root/'original').exists())
        (self.root/'scores').mkdir()
        with self.assertRaisesRegex(ValueError,'after scoring'):
            e.evolve(self.trial,[],old)

    @patch('compare_reconstruction.audit_sessions',return_value=({'sessions':2},'team-chain'))
    @patch('compare_reconstruction.score')
    def test_retained_team_paper_needs_four_locks_and_bound_selection(self,score,audit):
        for arm in c.ARMS:
            self.lock(arm)
        out = self.root/'evolution'
        out.mkdir()
        with self.assertRaises((FileNotFoundError,ValueError)):
            c.grade(self.trial)
        score.assert_not_called()
        c.record(out/'adviser.json',{})
        c.record(out/'variant2-selection.json',dict(history=['final']))
        lock = c.read_record(self.root/'teams/locked.json')
        lock.update(origin='teams',verdict='retained',adviser=c.sha(out/'adviser.json'),team_chain='team-chain')
        c.record(out/'locked.json',lock)
        def judge(frozen,paper,folder,model,phase='both'):
            self.assertEqual(set(c.read_record(self.root/'grade-lock.json')),set(c.EVOLUTION))
            if folder.name=='evolution':
                self.assertEqual(paper,self.root/'teams/final/author')
            folder.mkdir(parents=True,exist_ok=True)
            g = dict(model=model,session_sha256=phase+folder.name,tool_calls=0)
            c.record(folder/('quality.json' if phase=='quality' else 'fidelity.json'),dict(judge=g,critical_errors=[]))
            return dict(fidelity=[1,2])
        score.side_effect = judge
        self.assertEqual(set(c.grade(self.trial)),set(c.EVOLUTION))
        (out/'variant2-selection.json').write_text('{"history":["other"]}')
        with self.assertRaisesRegex(ValueError,'changed evolutionary selection'):
            c.grade(self.trial)

    def check_panel(self,arms):
        with self.assertRaisesRegex(ValueError,'locked scores'):
            c.grade(self.trial,paired=True)
        self.trial.task = {'question':'What?'}
        (self.root/'sealed').mkdir()
        c.record(self.root/'sealed/curation.json',dict(rubric=['x','y'],gaps=[],withheld='ref'))
        c.record(self.root/'results.json',{})
        papers = {}
        for i,arm in enumerate(arms):
            papers[arm] = self.root/'scores'/arm
            papers[arm].mkdir(parents=True)
            (papers[arm]/'manuscript.tex').write_text('% name\n'+str(i))
            c.record(papers[arm]/'fidelity.json',dict(locked_utc='01',items={'1':dict(score=1),'2':dict(score=2)}))
        def panel(prompt,criteria,path,model,context):
            i = int(path.stem[-1])
            self.assertEqual(set(context),{'task','manuscripts','reference','unavailable'})
            ids = '0123'[:len(arms)]
            self.assertEqual(context['manuscripts'],dict(zip('ABCD',ids[::-1] if i else ids)))
            self.assertEqual(len(criteria),2*len(arms))
            result = dict(judge=dict(session_sha256=str(i),tool_calls=0,model=model,start_utc='02'),
                          items={k:dict(score=2*i if k.endswith('1') else 0) for k in criteria})
            c.record(path,result)
            return result
        with patch.object(c,'adjudicate',side_effect=panel):
            rows = c.paired_review(self.trial,papers,set())
        self.assertEqual(rows['teams'],dict(individual=3,denominator=4,panel_totals=[0,2],
            panel_mean=1,item_median=1,disagreements=['1']))
        with self.assertRaisesRegex(ValueError,'invalid panel'):
            c.summarize_panels(c.rubric_rows(['x']),{'1':0},{'1':2},{'1':3})

    def test_sensitivity_allows_only_permuting_the_specific_tied_zeros(self):
        pilot = Path(__file__).resolve().parents[1]/'experiments/reconstruction-pilot/2026-12-24-teams'
        compare = runpy.run_path(str(pilot/'zero_ties.py'))['compare']
        a = [('number','0.0')]*19 + [('number','-0.0')]*5 + [('number','1.0')]
        def data(x, other=1):
            return dict(ecdf3=x, other=other)
        self.assertEqual(compare(data(a), data(a[19:24]+a[:19]+a[24:])), 10)
        for bad in (data(a, 2), data(a[:-1]), data(a[:19]+a[18:]), data(a[1:]+a[:1])):
            with self.assertRaises(ValueError):
                compare(data(a), bad)

    def test_only_one_hash_bound_literal_template_is_recoverable(self):
        trace = self.root/'events.private.jsonl'
        cmd = "cat > paper.in <<'EOF'\n\\documentclass{article}\nEOF\ntouch do-not-run"
        item = dict(type='command_execution',command=shlex.join(['zsh','-lc',cmd]),exit_code=0)
        event = json.dumps(dict(type='item.completed',item=item))+'\n'
        trace.write_text(event)
        receipt = dict(events_sha256=c.sha(trace))
        self.assertEqual(recorded_template(self.root,receipt),'\\documentclass{article}\n')
        trace.write_text(2*event)
        with self.assertRaisesRegex(ValueError,'changed'):
            recorded_template(self.root,receipt)
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            recorded_template(self.root,dict(events_sha256=c.sha(trace)))

    def test_reject_leaks_duplicate_paths_and_unknown_votes(self):
        for text,fields in [
            ('{"routes":["cluster","Cluster "]}',dict(routes=2)),
            ('{"keep":["F"]}',dict(keep={'A','B'})),
            ('{"report":"look up https://sample.org"}',dict(report=None)),
            ('{"report":"a","private":"X"}',dict(report=None)),
            ('{"decision":"maybe"}',dict(decision=('accept','revise')))]:
            with self.subTest(text=text),self.assertRaises(ValueError):
                c.parse_reply(text,fields)

    @patch('read_benchmarks.ask')
    def test_source_dispute_rechecks_the_image_without_overriding_a_hold(self,ask):
        notes = {'main':[dict(pages=[1,1],note='first',appendix=False),
                         dict(pages=[2,2],note='second',appendix=False)]}
        args = (self.root,[('main',{1:'p1',2:'p2'},['img1','img2'])],notes,[],
                {'main':{'2':'check attribution'}},'model')
        response = dict(page=2,note='attributed',appendix=False,readable=False)
        ask.return_value = (dict(pages=[response]),{'turn':dict(session_sha256='s')})
        with self.assertRaisesRegex(ValueError,'unresolved'):
            reconcile_pages(*args)
        self.assertEqual(notes['main'][1]['note'],'second')
        response['readable'] = True
        reconcile_pages(*args)
        self.assertEqual(ask.call_args.args[3],['img2'])
        self.assertEqual([n['note'] for n in notes['main']],['first','attributed'])
        with self.assertRaisesRegex(ValueError,'session reused'):
            reconcile_pages(*args)

    def test_limited_calibration_cannot_bypass_a_page_or_dispute_veto(self):
        self.assertEqual(review_instructions({}), REVIEW)
        with self.assertRaises(ValueError):
            review_instructions(dict(source_disputes=['unclear'],track='strict-historical'))
        def turn(s):
            return {'turn':dict(session_sha256=s,start_utc='2',end_utc='1')}
        def vote(v):
            return dict(decision=v,sufficiency='ok',leakage='test',input_findings={'data':'checked'})
        case = dict(source_disputes=['conflicting claims'],track='calibration',gaps=['unknown'],
                    support_check=turn('analyst'))
        for page in ('pass','hold'):
            with patch('read_benchmarks.review_feasibility',return_value=(vote('pass'),turn('f'))), \
                 patch('read_benchmarks.page_turns',return_value=[('s',{},vote(page),turn('page'))]), \
                 patch('read_benchmarks.ask',return_value=(vote('hold'),turn('veto'))) as audit:
                result = review_packet(self.root,{},case,{'data':'schema'},[],['data'],{},'model',False)
                self.assertEqual(result['decision'],'hold')
                self.assertEqual(audit.call_count,int(page=='pass'))

    def test_freeze_requires_dispute_clearance_and_independent_turns(self):
        case = dict(curator='reader',track='calibration',source_disputes=['mistyped notation'],
                    gaps=['unknown'],support_check={'findings':{'support':'ok'}})
        vote = dict(decision='pass',reviewer='judge',sufficiency='ok',leakage='none',
                    input_findings={'data':'verified'},checked_sha256={},page_group_reviews=[dict(decision='pass')],
                    feasibility=dict(findings=dict(decision='pass')),
                    review_turns=[dict(turn=dict(session_sha256=str(i),tool_calls=0)) for i in range(3)])
        path = self.root/'review.json'
        c.record(path,vote)
        with self.assertRaisesRegex(ValueError,'dispute clearance'):
            review_case(self.root,case,{},['data'])
        path.unlink()
        c.record(path,dict(vote,dispute_review=dict(decision='pass')))
        self.assertEqual(review_case(self.root,case,{},['data'])[0],path)

    @patch('compare_reconstruction.shutil.which',return_value='/Users/test/bin/pdflatex')
    def test_compiler_does_not_exempt_adjacent_private_files(self,which):
        c.check_command('cat /Users/test/bin/pdflatex | head -c 500')
        for path in ('/Users/test/bin/pdflatex.keys','/Users/test/bin/notes','../sealed/source'):
            with self.assertRaises(ValueError):
                c.check_command('cat '+path)

    def test_literal_manuscript_prose_is_not_a_network_command(self):
        tex = "cat > manuscript.tex <<'EOF'\n\\documentclass{article}\neditorial requests within a project\nEOF\n"
        def check(body):
            c.check_command(shlex.join(['zsh','-lc',body]))
        check(tex+'pdflatex -no-shell-escape manuscript.tex')
        for bad in (tex+"python -c 'import requests'", tex.replace('editorial', '../sealed/'),
                    tex.replace("'EOF'", 'EOF'), "python -c 'import requests'"):
            with self.assertRaises(ValueError):
                check(bad)

    def test_independent_routes_editor_replan_and_fresh_panel(self):
        inputs, votes = {}, []
        def note(path,instruction,evidence,**fields):
            if path.stem=='planner':
                return {'routes':list('abcd')}
            if path.stem=='replan':
                return {'route':'e'}
            if path.stem.startswith('cross'):
                self.assertNotIn('reports',evidence)
                return {'report':'disagreement'}
            if path.stem=='editor':
                first = len(evidence['papers'])==4
                return dict(decision='research' if first else 'integrate',keep=['C','E'],report='verify')
            if path.stem=='specialist':
                self.assertEqual(set(evidence['routes']),set('ABCDE'))
                return dict(report='verify units')
            votes.append(path)
            self.assertEqual(set(evidence),{'anonymous'})
            return dict(decision='revise' if len(votes)==1 else 'accept',report='check')
        def write(folder,brief):
            inputs[folder.name] = brief
            return {'anonymous':'article '+folder.name}
        self.trial.note,self.trial.draft = note,write
        self.trial.specialist = 'measurement'
        last,decision = self.trial.teams(self.root)
        self.assertIn('verify units',inputs['integration1'])
        self.assertEqual([inputs[x] for x in 'ABCDE'],list('abcde'))
        self.assertNotIn('article A',inputs['integration1'])
        self.assertIn('article C',inputs['integration1'])
        self.assertIn('article E',inputs['integration1'])
        self.assertIn('objections',inputs['integration2'])
        self.assertEqual((last.name,decision,len(set(votes))),('integration2','accept',4))

    def test_original_role_order_and_rework_cap(self):
        notes = []
        self.trial.inputs = {'public-task.json':'hash'}
        self.trial.draft = lambda folder,brief: {'draft':folder.name}
        def reviewer(path,*args,**kwargs):
            notes.append(path.stem)
            return {'report':'check','decision':'revise'}
        self.trial.note = reviewer
        paper,decision = self.trial.original(self.root)
        self.assertEqual(notes,['planning','data_cleaning','model','validation','interpretation',
                                'reviewer','coordination','reviewer','coordination'])
        self.assertEqual((paper.name,decision),('writing2','revise'))

    def lock(self,arm):
        out = self.root/arm
        dest = out/'final'
        (dest/'author').mkdir(parents=True)
        (dest/'verification').mkdir()
        receipt = dest/'author/receipt.json'
        verification = dest/'verification/verification.json'
        for f in (receipt,verification):
            f.write_text('{}')
        c.record(out/'locked.json',dict(release='release',model='model',final='final',verdict='accept',
                                         receipt=c.sha(receipt),verification=c.sha(verification)))

    @patch('compare_reconstruction.audit_sessions',return_value=({},'chain'))
    @patch('compare_reconstruction.score')
    def test_all_final_locks_then_all_quality_then_fidelity(self,score,audit):
        calls = []
        def judge(frozen,paper,folder,model,phase='both'):
            arm = folder.name
            self.assertTrue((self.root/'grade-lock.json').is_file())
            if phase=='both':
                self.assertTrue((self.root/'quality-lock.json').is_file())
            calls.append((phase,arm))
            folder.mkdir(parents=True,exist_ok=True)
            g = dict(model=model,session_sha256=phase+arm,tool_calls=0)
            c.record(folder/('quality.json' if phase=='quality' else 'fidelity.json'),dict(judge=g,critical_errors=[]))
            return {'fidelity':[1,2]}
        score.side_effect = judge
        self.lock('current')
        self.lock('original')
        with self.assertRaises((ValueError,FileNotFoundError)):
            c.grade(self.trial)
        score.assert_not_called()
        self.lock('teams')
        result = c.grade(self.trial)
        self.assertEqual(set(result),set(c.ARMS))
        self.assertEqual(calls,[(phase,arm) for phase in ('quality','both') for arm in c.ARMS])
        (self.root/'teams/final/author/receipt.json').write_text('{"changed":1}')
        with self.assertRaisesRegex(ValueError,'different final'):
            c.grade(self.trial)

    @patch('compare_reconstruction.blind_report')
    @patch('compare_reconstruction.blind_evidence',return_value={'manuscript.tex':'anonymous text'})
    def test_flag_review_does_not_rewrite_grades_or_send_rubrics(self, evidence, report):
        with self.assertRaisesRegex(ValueError, 'all locked scores'):
            c.grade(self.trial, audit=True)
        report.assert_not_called()
        paper = self.root/'author'
        paper.mkdir()
        c.record(paper/'receipt.json',dict(output_sha256={}))
        scores = self.root/'scores/teams'
        scores.mkdir(parents=True)
        c.record(scores/'quality.json',dict(critical_errors=[],locked_utc='1'))
        c.record(scores/'fidelity.json',dict(critical_errors=['check units'],locked_utc='2',items='private rubric'))
        c.record(self.root/'results.json',dict(teams='locked'))
        report.return_value = ('{"decision":"unresolved","evidence":"unit absent"}',dict(session_sha256='new'))
        used = {'judge'}
        flags = c.check_flags(self.root, {'teams':paper}, 'model', used)
        self.assertEqual(flags['teams-fidelity-1']['decision'], 'unresolved')
        self.assertIn('new', used)
        self.assertNotIn('private rubric', report.call_args.args[1])
        self.assertEqual(report.call_args.args[4], '2')
        self.assertEqual(c.read_record(self.root/'results.json'),dict(teams='locked'))

    def test_brief_changes_cannot_reuse_author(self):
        path = self.root/'author'
        path.mkdir()
        c.record(path/'receipt.json',dict(brief_sha256=c.digest('original')))
        with self.assertRaisesRegex(ValueError,'brief changed'):
            c.submit(self.root,{'a':'1','b':'2'},'release',self.root,'audit','model',[10],brief='changed')

    @patch('compare_reconstruction.blind_report')
    def test_adviser_only_sees_aggregates_and_cannot_recycle_an_article(self, report):
        old = self.root/'old'
        old.mkdir()
        c.record(old/'grade-lock.json',{a:dict(model='m',release='old',sources=['pdf1']) for a in c.ARMS})
        with self.assertRaisesRegex(ValueError,'duplicate source'):
            c.recommend([old],self.root/'decision','m','different-name',['pdf1'])
        report.assert_not_called()
        row = dict(quality=[3,4],fidelity=[5,10],cost=dict(sessions=10),verdict='revise',
                   critical_errors=dict(quality=1,fidelity=1),answer='sensitive')
        c.record(old/'results.json',{a:row for a in c.ARMS})
        for a in c.ARMS:
            folder = old/'scores'/a
            folder.mkdir(parents=True)
            for phase in ('quality','fidelity'):
                score,maximum = row[phase]
                c.record(folder/(phase+'.json'),dict(total=score,denominator=maximum,
                         judge=dict(session_sha256=a+phase),critical_errors=['sensitive']))
        report.return_value = ('{"policy":"coverage","reason":"sensitive"}',{})
        self.assertEqual(c.recommend([old],self.root/'decision','m','new',['pdf2']),'coverage')
        prompt = report.call_args.args[1]
        self.assertNotIn('sensitive',prompt)
        self.assertNotIn('pdf1',prompt)
        self.assertIn('50',prompt)
        report.return_value = ('{"policy":"measurement","reason":"private"}',{})
        self.assertEqual(c.recommend([old],self.root/'decision','m','new',['pdf2'],
                                     before_synthesis=True),'measurement')
        self.assertNotIn('sensitive',report.call_args.args[1])

        locks = c.read_record(old/'grade-lock.json')
        locks['teams']['receipt'] = 'private-fingerprint'
        archive = old/'evolution'
        archive.mkdir()
        c.record(archive/'variant1-duel0.json',dict(report='{"choice":"tie","reason":"sensitive"}'))
        locks['evolution'] = dict(locks['teams'],chain=c.audit_sessions(archive,'m',set())[1])
        (old/'grade-lock.json').write_text(c.encode(locks))
        (old/'results.json').write_text(c.encode({a:row for a in c.EVOLUTION}))
        (old/'scores/evolution').mkdir()
        for phase in ('quality','fidelity'):
            result = c.read_record(old/'scores/teams'/(phase+'.json'))
            result['judge']['session_sha256'] = 'evolution'+phase
            c.record(old/'scores/evolution'/(phase+'.json'),result)
        (old/'claims').mkdir()
        raw = old/'claims/reference.json'
        c.record(raw,dict(report='sensitive'))
        card = dict(precision=1,recall=.5,f1=2/3,variables=1,transformations=1,model=1)
        c.record(old/'claims/summary.json',dict(arms={a:card for a in c.EVOLUTION},
                 evidence={raw.name:c.sha(raw)},results_sha256=c.sha(old/'results.json')))
        self.assertEqual(c.recommend([old],self.root/'decision','m','new',['pdf2'],evolution=True),'measurement')
        self.assertIn('"f1": 0.667',report.call_args.args[1])
        self.assertIn('"same_as_teams": 1',report.call_args.args[1])
        self.assertIn('"tied_votes": 1',report.call_args.args[1])
        self.assertIn('"revision"',report.call_args.args[1])
        self.assertNotIn('private-fingerprint',report.call_args.args[1])
        self.assertNotIn('sensitive',report.call_args.args[1])
        report.return_value = ('{"policy":"revision","reason":"brief"}',{})
        self.assertEqual(c.recommend([old],self.root/'decision','m','new',['pdf2'],evolution=True),'revision')
        with self.assertRaisesRegex(ValueError,'invalid decision'):
            c.recommend([old],self.root/'decision','m','new',['pdf2'],before_synthesis=True)
        raw.write_text('{}')
        with self.assertRaisesRegex(ValueError,'changed claim evidence'):
            c.recommend([old],self.root/'decision','m','new',['pdf2'],evolution=True)
        (archive/'variant1-duel0.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'changed vote archive'):
            c.recommend([old],self.root/'decision','m','new',['pdf2'],evolution=True)
