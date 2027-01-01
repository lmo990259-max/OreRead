"""Round-trip and aliasing checks for the lab module."""
from copy import deepcopy
import unittest

from test_lab import ANOVA, COMPARE, DESIGN, RANGE, call, request


class StudyGuards(unittest.TestCase):
    def test_plan_to_observations_without_rekeying(self):
        d = request(ANOVA)
        assignments = call(DESIGN,d["plan"])["result"]["runs"]
        actual = {r["id"]:r for r in d["runs"]}
        for row in assignments:
            obs = actual[row["id"]]
            for k in ("source","metrics","unit_id"):
                row[k] = obs[k]
        d["runs"] = assignments
        self.assertEqual(call(ANOVA,d)["result"],call(ANOVA)["result"])

    def test_run_carries_study_and_units(self):
        r = call(DESIGN)["result"]["runs"][0]
        self.assertEqual(r["study"],request(DESIGN)["study"])
        self.assertEqual(r["factor_units"]["PAX"],"g/t")

    def test_plan_change_requires_confirmation(self):
        for key in ("unit","study"):
            d = request(ANOVA)
            if key=="unit":
                d["plan"]["factors"][0]["unit"]="kg/t"
            else:
                d["plan"]["study"]="other run"
            with self.subTest(key=key),self.assertRaises(ValueError):
                call(ANOVA,d)

    def test_conditions_cannot_be_silently_duplicated(self):
        d = request(RANGE)
        d["runs"][0]["settings"][" PAX "] = 75
        with self.assertRaises(ValueError):
            call(RANGE,d)

    def test_null_reading_does_not_mask_invalid_data(self):
        d = request(ANOVA)
        d["runs"][0]["metrics"]["Cu recovery"]["readings"]=[None,101]
        with self.assertRaises(ValueError):
            call(ANOVA,d)

    def test_replicated_orthogonal_array(self):
        d = dict(request(RANGE),independent=True)
        d["plan"]["replicates"]=2
        d["plan"]["factors"].pop()
        more=[]
        for i,row in enumerate(d["runs"]):
            row["settings"].pop("MIBC")
            row["factor_units"].pop("MIBC")
            other = deepcopy(row)
            other.update(id=row["id"].replace("R01","R02"),unit_id=row["unit_id"]+"b")
            more.append(other)
            # Deliberate fourth-column pattern, not explained by the three fitted factors.
            a,b=divmod(i,3)
            u=(a+2*b)%3-1
            row["metrics"]["Cu recovery"]["readings"][0]+=u-1
            other["metrics"]["Cu recovery"]["readings"][0]+=u+1
        d["runs"].extend(more)
        r = call(ANOVA,d)["result"]
        self.assertEqual(r["pure_error"]["df"],9)
        self.assertAlmostEqual(r["pure_error"]["ms"],2)
        self.assertEqual(r["lack_of_fit"]["df"],2)
        self.assertAlmostEqual(r["lack_of_fit"]["ss"],12)
        self.assertAlmostEqual(r["factors"]["PAX"]["ss"],76)
        self.assertAlmostEqual(r["factors"]["PAX"]["f"],19)
        check = sum(f["ss"] for f in r["factors"].values())+r["pure_error"]["ss"]+r["lack_of_fit"]["ss"]
        self.assertAlmostEqual(check,r["total_ss"])

    def test_extreme_p_never_printed_as_zero(self):
        from oremind.lab.statistics import f_tail
        self.assertIsNone(f_tail(1e50,2,100))
        self.assertAlmostEqual(f_tail(1,1,1),.5)
        self.assertAlmostEqual(f_tail(0,3,9),1)

    def test_identical_means_preserve_tied_candidates(self):
        d = request(COMPARE)
        for r in d["runs"]:
            for v in r["metrics"].values():
                v["readings"]=[50,52]
        result = call(COMPARE,d)["result"]
        self.assertEqual(result["pareto"],["T01","T02","T03"])

    def test_bad_thresholds(self):
        for patch in (dict(minimum=101),dict(maximum=10)):
            d = request(COMPARE)
            d["criteria"][1].update(patch)
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                call(COMPARE,d)

    def test_same_sample_readings_have_equal_weight(self):
        d = request(COMPARE)
        d["runs"][0]["metrics"]["Cu recovery"]["readings"]=[72]*32
        self.assertEqual(call(COMPARE,d)["result"],call(COMPARE)["result"])
