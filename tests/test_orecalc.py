"""All inputs are hypothetical, units are part of the API."""
from pathlib import Path
import sys
import unittest

from importlib.util import module_from_spec, spec_from_file_location
spec = spec_from_file_location("legacy_calc", Path(__file__).resolve().parents[1]/"scripts/legacy_calc.py")
legacy = module_from_spec(spec)
spec.loader.exec_module(legacy)
calculate = legacy.calculate


class Calculation(unittest.TestCase):
    def test_balance(self):
        data=dict(feed_grade=3,element="Au",grade_unit="g/t",
                  products=[dict(name="C",grade=48,yield_pct=5,recovery_pct=20),
                            dict(name="T",grade=0.632,yield_pct=95,recovery_pct=80)])
        result=calculate("metal_balance",data)
        self.assertAlmostEqual(result["results"]["weighted_feed_grade"],3.0004)
        self.assertEqual(result["results"]["products"][0]["calculated_pct"],80)
        self.assertEqual(len(result["warnings"]),2)

    def test_gold_leaching(self):
        result=calculate("residue_leaching",dict(feed_g=100,feed_grade=5,residue_g=80,
                                                residue_grade=1,grade_unit="g/t"))
        self.assertEqual(result["results"]["leached_pct"],84)
        self.assertTrue(result["formula"] and result["limitations"] and result["inputs"])

    def test_depletion_and_recovery_are_distinct(self):
        out=calculate("solution_depletion",dict(initial_mg_L=200,initial_L=0.5,
                     final_mg_L=10,final_L=0.4,removed_sample_mg=6))
        self.assertEqual(out["results"]["depletion_pct"],90)
        self.assertNotIn("recovery_pct",out["results"])
        out=calculate("electrode_recovery",dict(initial_mg_L=200,initial_L=0.5,assayed_metal_mg=70))
        self.assertEqual(out["results"]["recovery_pct"],70)

    def test_efficiency(self):
        a=dict(current_A=1,time_s=96485.33212,electrons=2,molar_mass_g_mol=64,assayed_metal_g=16)
        out=calculate("current_efficiency",a)
        self.assertAlmostEqual(out["results"]["efficiency_pct"],50,places=6)
        self.assertAlmostEqual(out["results"]["theoretical_g"],32,places=6)
        a["assayed_metal_g"]=50
        self.assertTrue(calculate("current_efficiency",a)["warnings"])
        a["electrons"]=1.5
        with self.assertRaises(ValueError):
            calculate("current_efficiency",a)

    def test_energy(self):
        out=calculate("specific_energy",dict(cell_V=2,current_A=5,time_h=3,assayed_metal_g=10))
        self.assertEqual(out["results"]["kWh_per_kg"],3)
        self.assertFalse(out["training_allowed"])

    def test_reject_invalid(self):
        for value in (0,-1,True,None,"NaN",float("inf"),float('nan')):
            with self.subTest(value=value),self.assertRaises(ValueError):
                calculate("specific_energy",dict(cell_V=2,current_A=value,time_h=3,assayed_metal_g=10))
        with self.assertRaises(ValueError):
            calculate("specific_energy",dict(reference_V=2,current_A=5,time_h=3,assayed_metal_g=10))
        with self.assertRaises(ValueError):
            calculate("residue_leaching",dict(feed_g=1,feed_grade=1,residue_g=1,residue_grade=1,grade_unit="kg"))
