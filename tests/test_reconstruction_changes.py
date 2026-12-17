"""Evidence checks use only already locked results and never mutate them."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import audit_reconstruction_changes as changes
from revise_reconstruction import digest, record
from curate_benchmarks import sha


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a,self.b,self.out = [Path(tmp.name)/name for name in ('first','last','audit.json')]
        for item,folder in enumerate((self.a,self.b)):
            folder.mkdir()
            paper=folder/'manuscript.tex'
            paper.write_text('% hidden-comment\nEvidence in a draft\n')
            record(folder/'receipt.json',{'model':'test','release_receipt_sha256':'seal','end_utc':'1',
                   'author_input_sha256':{'public-task.json':'hash'},'output_sha256':{'manuscript.tex':sha(paper)}})
            record(folder/'quality.json',{'judge':{'start_utc':'2'},'locked_utc':'3'})
            record(folder/'fidelity.json',{'judge':{'start_utc':'4'},'locked_utc':'5',
                   'items':{'r1':{'score':item,'evidence':'statement to check'}},
                   'total':item,'denominator':2})

    def judge(self,prompt,tmp,**kwargs):
        self.assertNotIn('hidden-comment',prompt)
        self.assertNotIn('score_changes',prompt)
        evidence = [['manuscript.tex',1,1]]
        text = json.dumps({'r1':{'finding':'equivalent','reason':'same passage','A':evidence,'B':evidence}})
        return text, {'prompt_sha256':digest(prompt),'start_utc':'6','tool_calls':0}

    def test_inert_resume_and_signed_inputs(self):
        with patch.object(changes,'evidence_turn',side_effect=self.judge) as judge:
            old = sha(self.b/'fidelity.json')
            for _ in range(2):
                report=changes.audit(self.a,self.b,self.out)
                self.assertEqual(report['items']['r1']['finding'],'equivalent')
            self.assertEqual(judge.call_count,1)
            self.assertEqual(old,sha(self.b/'fidelity.json'))
            (self.b/'manuscript.tex').write_text('replacement')
            with self.assertRaisesRegex(ValueError,'changed manuscript'):
                changes.audit(self.a,self.b,self.out)

    def test_no_turn_when_no_changes(self):
        with patch.object(changes,'evidence_turn',side_effect=AssertionError):
            self.assertEqual(changes.audit(self.a,self.a,self.out)['items'],{})

    def test_invalid_range_and_partial_finding(self):
        sides={'A':{'lines':{'manuscript.tex':['text']}}}
        for spans in ([],[['manuscript.tex',0,1]],[['manuscript.tex',1,2]],[['review.json',1,1]]):
            with self.assertRaises(ValueError):
                changes.validate({'x':{'finding':'A','reason':'claim','A':spans}},{'x':[1,2]},sides)
