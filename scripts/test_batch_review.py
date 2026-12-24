import json
import tempfile
import unittest
from pathlib import Path
from batch_review import process, dump, read
from compact_metrics import pack
from score_verification import evaluate


class BatchTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root=Path(t.name)
        self.evidence=read(Path(__file__).resolve().parents[1]/'assets/example-observations.json')
        self.data=root/'data.json'
        self.photo=root/'evidence'
        self.photo.write_bytes(b'v1')
        self.jobs=root/'jobs.json'
        self.job=dict(id='case01',op='score',data=self.data.name,bind=[self.photo.name])
        self.out=root/'results'
        dump(self.jobs,[self.job])
        dump(self.data,pack(self.evidence))

    def run_batch(self,**kwargs):
        return process(self.jobs,self.out,**kwargs)['jobs'][0]

    def test_no_stale_hit(self):
        r=self.run_batch()
        self.assertEqual('computed',r['state'])
        p=self.out/r['directory']/'result.json'
        self.assertEqual(evaluate(self.evidence),read(p))
        self.assertEqual('same',self.run_batch(check=True)['state'])
        self.photo.write_bytes(b'v2')
        self.assertEqual('inspect',self.run_batch(check=True)['state'])
        self.photo.write_bytes(b'v1')
        p.write_bytes(b'corrupt')
        self.assertEqual('inspect',self.run_batch(check=True)['state'])
        self.assertEqual('computed',self.run_batch()['state'])
        self.evidence['config']['weighted_threshold']=85
        dump(self.data,self.evidence)
        self.assertEqual('inspect',self.run_batch(check=True)['state'])
        self.assertEqual('computed',self.run_batch(force=True)['state'])

    def test_no_binding_no_reuse(self):
        dump(self.jobs,[dict(self.job,bind=[])])
        for _ in range(2):
            self.assertEqual('computed',self.run_batch()['state'])

    def test_current_does_not_overwrite_history(self):
        historical=dict(acceptance_profile='full_move',target_group_weight=.9,weighted_threshold=80)
        self.evidence['config']=historical
        dump(self.data,self.evidence)
        self.assertEqual(80,self.run_batch()['result']['weighted_threshold'])
        row=self.run_batch(current=True)
        self.assertEqual(row['original_config'],historical)
        self.assertEqual(row['result']['weighted_threshold'],60)
        self.assertEqual(read(self.data)['config'],historical)
        self.assertEqual('same',self.run_batch()['state'])

    def test_legend_without_geometry_change(self):
        dump(self.jobs,[dict(self.job,op='plan')])
        view=read(Path(__file__).resolve().parents[1]/'assets/room-fit-example.json')
        dump(self.data,view)
        first=self.out/self.run_batch()['directory']
        second=self.out/self.run_batch(legend=True)['directory']
        self.assertEqual(read(first/'result.json'),read(second/'result.json'))
        self.assertIn('开口1',(second/'plan.svg').read_text('utf8'))

    def test_missing_evidence_and_duplicates(self):
        self.photo.unlink()
        self.assertEqual('error',self.run_batch()['state'])
        dump(self.jobs,[self.job,self.job])
        with self.assertRaises(ValueError):
            self.run_batch()
