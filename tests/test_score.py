from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import copy
from test_evidence import make_pdf
from oreread.review import collect
from oreread.score import score


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        path=Path(self.temp.name)/'paper.pdf'
        make_pdf(path)
        self.data=collect(path)
        def target(product,grade,y,r):
            return dict(product=product,conditions={"Test":"A"},grade=grade,unit="g/t",element="Au",
                        recovery_pct=r,yield_pct=y,basis="unspecified")
        self.gold={"schema":"oreread.gold/1","source_sha256":self.data['source']['sha256'],
                   "scope":[{"page":1,"printed_table":"12","expected":[target("Concentrate","48.0","5","80"),
                                                                      target("Tails","0.63","95","20")]}]}

    def test_complete(self):
        stats=score(self.data,self.gold)
        self.assertEqual((stats["hits"],stats["extra"],stats["expected"]),(2,0,2))
        self.assertEqual(stats["recall"],1)

    def test_multi(self):
        self.gold['scope'][0]['expected'].append(copy.deepcopy(self.gold['scope'][0]['expected'][0]))
        self.data['records'][1]['values']['condition.Test']='B'
        stats=score(self.data,self.gold)
        self.assertEqual((stats["hits"],stats["extra"],stats["expected"]),(1,1,3))
        self.assertEqual(len(stats['missing']),2)

    def test_id_mismatch(self):
        self.gold['source_sha256']="0"*64
        with self.assertRaises(ValueError):
            score(self.data,self.gold)

    def test_no_inflation(self):
        self.data['records']=[]
        stats=score(self.data,self.gold)
        self.assertEqual(stats["recall"],0)
        self.assertEqual(stats["f1"],0)
        self.assertIsNone(stats["precision"])

    def test_no_silent_bad_labels(self):
        for bad in ("N/A","NaN","101","-1",None,"<5"):
            self.gold['scope'][0]['expected'][0]['yield_pct']=bad
            with self.assertRaises(ValueError):
                score(self.data,self.gold)

    def test_unlabelled_table(self):
        self.gold['scope'][0]['printed_table']="99"
        stats=score(self.data,self.gold)
        self.assertEqual(stats["hits"],0)
        self.assertEqual(stats["out_of_scope"],2)
