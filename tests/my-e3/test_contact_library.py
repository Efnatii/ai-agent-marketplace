"""Engineering limits of separately admitted auxiliary families."""
import unittest
import test_mcp
from engine.panel_choices import mixed, reasons
from engine.panel_hardware import inventory
from engine.panel_rules import policy


class Cards(unittest.TestCase):
    def setUp(self):
        self.rules=policy({'relay_series':['finder55','finder39','finder48']})
        self.stock=inventory(self.rules,{'resources':{}})

    def test_ac_range_is_not_dc_or_coil_class(self):
        for name in ('F39_71_AC','F48_52_AC'):
            self.assertNotIn(name,inventory(policy({}),{'resources':{}}))
            card=self.stock[name]
            self.assertIn('voltage',reasons(card,24,(),self.rules,None))
            self.assertFalse(reasons(card,220,(),self.rules,None))
            self.assertFalse(card['verified'])
            self.assertGreater(len(card['source_digest']),32)
        band=dict(self.rules,margin=10)
        self.assertIn('range',reasons(self.stock['F48_52_AC'],240,(),band,None))
        self.assertFalse(reasons(self.stock['F39_71_AC'],240,(),band,None))

    def test_two_independent_goals_with_fractional_width(self):
        codes=('G6','P1','P2','P4')
        names,parts=mixed(codes,self.stock,(0,5,4,9),self.rules,
                         ['verified','isolation','width','power','count','delay'])
        self.assertEqual(names,('G6','P1','P1','P1'))
        self.assertEqual(dict(parts)['width'],41.1)
        self.assertAlmostEqual(dict(parts)['power'],68.667,places=3)
