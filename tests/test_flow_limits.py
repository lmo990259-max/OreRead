"""Independent iterative checks and failure cases for OreFlow."""
import random
import unittest

from test_flow import request, audit, solve, pdf


class GuardTests(unittest.TestCase):
    def test_mixed_feed_grades(self):
        r = audit(request())["result"]
        self.assertAlmostEqual(r["overall"]["feed_grades"]["Cu"],1.35)
        self.assertAlmostEqual(r["stages"]["rougher"]["feed_grades"]["Cu"],1.2)
        self.assertAlmostEqual(r["stages"]["rougher"]["feed_grades"]["Au"],3.2)
        d = request()
        d["streams"][4]["grades"]["Cu"] = None
        self.assertIsNone(audit(d)["result"]["stages"]["rougher"]["feed_grades"]["Cu"])

    def test_disconnected_plants(self):
        d = request()
        d["stages"].append("another")
        d["streams"].extend([dict(d["streams"][0],id="ore2",target="another"),
                             dict(d["streams"][2],id="other",origin="another")])
        with self.assertRaises(ValueError):
            audit(d)

    def test_duplicate_normalized_component(self):
        d = request()
        d["streams"][0]["grades"]["Cu "] = 3
        with self.assertRaises(ValueError):
            audit(d)

    def test_unresolvable_assay(self):
        d = request()
        d["streams"][0]["grades"]["Cu"] = 1e-313
        with self.assertRaises(ValueError):
            audit(d)

    def test_open_circuit(self):
        d = request("flow_verify_pdf")["circuit"]
        d["mass_unit"] = "kg"
        d["grade_units"] = {"Au":"mg/kg"}
        r = audit(d)["result"]
        self.assertTrue(r["balanced"])
        self.assertEqual(r["recycle_load_pct"],{})
        self.assertAlmostEqual(r["overall"]["components"]["Au"]["input"],.0003)

    def test_nonclosure_keeps_unrounded_values(self):
        d = request()
        d["streams"][3]["grades"]["Cu"] = 6
        r = audit(d)["result"]
        self.assertFalse(r["balanced"])
        self.assertGreater(r["overall"]["outputs"]["final_conc"]["recovery_pct"]["Cu"],100)

    def test_pdf_differences_and_grade_conversion(self):
        d = request("flow_verify_pdf")
        d["circuit"]["grade_units"]["Au"] = "%"
        for stream in d["circuit"]["streams"]:
            stream["grades"]["Au"] *= .0001
        d["circuit"]["streams"][1].update(mass=6,grades={"Au":.004})
        d["stage"] = "flotation"
        c = pdf(d)["result"]["comparison"]["C"]
        self.assertAlmostEqual(c["recovery_difference_pp"],0)
        self.assertAlmostEqual(c["yield_difference_pp"],1)
        self.assertAlmostEqual(c["grade_difference"],-.0008)
        self.assertAlmostEqual(c["reported_grade_in_circuit_unit"],.0048)

    def test_bridge_cannot_select_internal_transfers_at_plant_boundary(self):
        d = request("flow_verify_pdf")
        d["circuit"] = request()
        d["links"] = [dict(d["links"][0],stream="rough_conc")]
        with self.assertRaises(ValueError):
            pdf(d)

    def test_near_unbounded_recycle(self):
        d = request("flow_solve")
        for s,v in zip(d["routes"],[99.999999,0.000001,0.000001,99.999999]):
            s["mass_pct"] = v
        r = solve(d)
        self.assertEqual(r["status"],"insufficient")
        self.assertFalse(r["result"])


class IndependentChecks(unittest.TestCase):
    def test_compare_time_stepping(self):
        # Independently iterate return tonnage and Cu mass from a cold start.
        rng = random.Random(305)
        for i in range(64):
            d = request("flow_solve")
            a, b, c, e = (rng.randint(25,75) for _ in range(4))
            for route,m,cu in zip(d["routes"],[a,100-a,b,100-b],[c,100-c,e,100-e]):
                route.update(mass_pct=m,distribution_pct={"Cu":cu,"Au":m})
            if i%2:
                d["routes"].reverse()
                d["stages"].reverse()
            expected_mass = expected_cu = 0
            for _ in range(100):
                expected_mass = (100+expected_mass)*a*(100-b)/10000
                expected_cu = (1.35+expected_cu)*c*(100-e)/10000
            result = solve(d)["result"]
            self.assertTrue(result["balanced"])
            self.assertAlmostEqual(result["recycle_load_pct"]["middling"],expected_mass,places=9)
            self.assertAlmostEqual(result["component_mass"]["middling"]["Cu"],expected_cu,places=9)

    def test_two_returns_and_three_stages(self):
        d = request("flow_solve")
        d["stages"].append("scavenger")
        tail = d["routes"][1]
        tail.update(role="transfer",target="scavenger")
        d["routes"] += [dict(tail,id="waste",origin="scavenger",target=None,role="product",
                             mass_pct=80,distribution_pct={"Cu":80,"Au":80}),
                        dict(tail,id="scav_conc",origin="scavenger",target="rougher",role="recycle",
                             mass_pct=20,distribution_pct={"Cu":20,"Au":20})]
        r = solve(d)["result"]
        self.assertTrue(r["balanced"])
        self.assertEqual(set(r["recycle_load_pct"]),{"middling","scav_conc"})
        self.assertEqual(set(r["overall"]["outputs"]),{"waste","final_conc"})
        self.assertAlmostEqual(r["stages"]["rougher"]["mass"]["input"],100/(1-.4*.5-.6*.2))
