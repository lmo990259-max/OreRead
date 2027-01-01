"""Synthetic page coordinates exercise rule grouping without using published data."""
import unittest
from oreread.extraction import analyze


def word(x,y,text):
    return dict(x0=x-4,x1=x+4,top=y,bottom=y+7,text=text)


def band():
    heads=[word(35,5,"试验条件")]
    for x,role in [(110,"产率"),(160,"Cu品位"),(210,"回收率")]:
        heads.extend([word(x,5,"尾矿"),word(x,13,role),word(x+9,18,"/%")])
    body=[]
    for i,y in enumerate([34,46,64]):
        body.extend([word(24,y-5,"组别"),word(42,y,str(i+1)),word(110,y,"78"),
                     word(160,y,"0.5"),word(210,y,"16")])
    return heads,body


class Coordinates(unittest.TestCase):
    def test_displaced_glyphs_keep_correct_row(self):
        from oreread.column_products import align
        heads,body=band()
        rows=align(heads,body)
        data=analyze(rows)["experiments"]
        self.assertEqual([r["condition"].replace(" ","") for r in data],["组别1","组别2","组别3"])

    def test_ambiguous_or_incomplete_rows_stay_out(self):
        from oreread.column_products import align
        heads,body=band()
        self.assertIsNone(align(heads,body[:-1]))
        self.assertIsNone(align(heads,body+[word(110,34,"80")]))
        self.assertIsNone(align(heads,body+[word(35,40,"?")]))

    def test_stream_name_must_be_repeated(self):
        from oreread.column_products import align
        heads,body=band()
        heads[1]["text"]="精矿"
        self.assertIsNone(align(heads,body))

    def test_explicit_footnote_only(self):
        from oreread.stacked import note_headers
        row=["产品 工艺 名称","产率 / %","品位 Zn","/ % 2) Ag","回收率 Zn","/ % Ag"]
        self.assertIsNone(note_headers(row,"1)单位为g/t。"))
        self.assertIsNone(note_headers(row,"2)单位为kg/t。"))
        self.assertIsNone(note_headers(row,"2)单位为g/t。3)单位为%。"))
        labels=note_headers(row,"2)单位为g/t。")
        out=analyze([labels,["甲","精矿","10","40","82","76","71"]])
        self.assertEqual([(r["element"],r["unit"]) for r in out["experiments"]],[("Zn","%"),("Ag","g/t")])

    def test_subtotal_only_if_it_checks_out(self):
        from oreread.stacked import is_subtotal
        names=["铜精矿1","铜精矿2","合并精矿","尾矿","原矿"]
        vals=[["5","16","40"],["3","20","30"],["8","17.5","70"],["92","0.6","30"],["100","1","100"]]
        self.assertEqual(is_subtotal(names,vals),2)
        vals[2][2]="68"
        self.assertIsNone(is_subtotal(names,vals))

    def test_segmentation_preserves_distribution_not_recovery(self):
        from oreread.grids import segmented_rules
        edges=[dict(orientation="h",top=y,x0=x,x1=x+49,width=49)
               for y in [10,28,70] for x in [0,50,100,150]]
        self.assertEqual(len(list(segmented_rules(edges))),1)
        self.assertFalse(list(segmented_rules(edges[:-1])))
        msg=str(analyze([["Component","ICP-MS","Distribution proportion (%)"]])["issues"])
        self.assertIn("分布",msg)
