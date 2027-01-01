from unittest import TestCase

import test_mcp
from engine import profiles
from engine.panel_rules import join
from engine.panel_solve import solve
from test_synthesis_search import subject


class Profiles(TestCase):
    def test_names_never_start_a_plant(self):
        data=dict(inputs={'PRE_A':{},'PRE_B':{},'VEP':{}},logic={'EPO_ARM':{},'M3_CLOSE':{}},
                  modes={},measures={},scenarios={})
        self.assertIsNone(profiles.plant(data))
        self.assertEqual(profiles.electrical(data,{}),{})
        self.assertIsNone(profiles.observation_inputs(data,{}))
        self.assertFalse(profiles.describe(data)['adapters'])
        self.assertRaises(ValueError,profiles.plant,data,True)

    def test_declared_bench_and_feedback_have_separate_paths(self):
        model=join(subject())
        self.assertIsNone(profiles.plant(model))
        a,_,r=solve(subject())
        self.assertTrue(a['passed'])
        self.assertFalse(r['applications']['adapters'])
        self.assertTrue(r['applications']['role_driven'])
        self.assertFalse(r['applications']['external_code'])
        model['modes']['EXPERIMENT']=dict(category='rig')
        self.assertIsNotNone(profiles.plant(model))
        self.assertEqual(profiles.describe(model)['adapters'],['transfer-pair/1'])
        self.assertEqual(profiles.electrical(model,{}),{})
