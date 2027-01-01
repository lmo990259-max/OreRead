import unittest

from oremind.knowledge import interpret, matches, Filters


class ProductNames(unittest.TestCase):
    def fits(self,q,product,element,dose="SG⁃2+HD"):
        row=dict(values=dict(element=element,product=product,basis="unspecified"),
                 conditions={"药剂体系":dose})
        return matches(row,interpret(Filters(question=q)))

    def test_only_the_named_product_can_expand(self):
        for label in ("铜精矿","Cu concentrate","Copper concentrate","Concentrate","精矿"):
            self.assertTrue(self.fits("SG-2+HD 铜精矿回收率",label,"Cu"),label)
        for label in ("铜金精矿","铅精矿","Copper concentrate 2","高品位铜精矿","粗选铜精矿","锌精矿"):
            self.assertFalse(self.fits("铜精矿回收率",label,"Cu"),label)
        self.assertFalse(self.fits("铜精矿回收率","铜精矿","S"))

    def test_explicitly_distinct_product_and_analyte(self):
        text="SG-2+HD 铜精矿中的硫回收率是多少？"
        self.assertTrue(self.fits(text,"铜精矿","S"))
        self.assertFalse(self.fits(text,"铜精矿","Cu"))
        self.assertFalse(self.fits(text,"硫精矿","S"))
        self.assertFalse(self.fits(text,"精矿","S"))
        self.assertFalse(self.fits(text,"铜精矿","S","SG-3+HD"))

    def test_oxide_and_total_iron_are_distinct(self):
        for name in ("TiO2","TFe","CaF2","MgO","Nb2O5","SiO2","CaCO3","WO3"):
            self.assertTrue(self.fits(name+"精矿品位","精矿",name))
        self.assertFalse(self.fits("铁精矿品位","精矿","TFe"))
        self.assertFalse(self.fits("TFe精矿品位","精矿","Fe"))
        self.assertFalse(self.fits("TiO2精矿回收率","精矿","Ti"))
