from itertools import combinations
from unittest import TestCase
import test_mcp

from engine.panel_source_cut import sets,taps


class SupplyAvailability(TestCase):
    def test_entry_phases_are_not_treated_as_independent_power_sources(self):
        sample=dict(duties={'incoming':dict(zone='B',phase='3L',**{'class':'entry'}),
                            'meter':dict(zone='A',phase='L1',**{'class':'premeasure'}),
                            'ret':dict(zone='U',phase='L1',**{'class':'ups_out'})})
        available=taps(sample)
        self.assertEqual(set(available),{'B.L1','B.L2','B.L3','U.L'})
        self.assertEqual(available['B.L3'],('B',['BUS.B.L3','BUS.B.N']))
        self.assertEqual(sets([],set(g for g,_ in available.values()))['without_energy'],3)

    def test_count_matches_independent_subset_walk(self):
        groups=['A','B','C','D','E','F','U']
        for length in range(len(groups)+1):
            live=groups[:length]
            result=sets(live,groups)
            actual=sum(not(set(s)&set(live))for k in range(1,8)for s in combinations(groups,k))
            self.assertEqual(result['without_energy'],actual)
            self.assertEqual(result['energizable']+actual,127)

    def test_a_lost_source_and_an_open_dry_contact_have_different_outcomes(self):
        import z3
        from engine.panel_source_cut import possible
        s=z3.Solver()
        p,x=z3.Bools('bus command')
        s.add(z3.Not(p))
        self.assertEqual(possible(s,z3.And(p,x)),'low')
        self.assertEqual(possible(s,z3.Not(p)),'high')
        self.assertEqual(possible(s,x),'conditional')
        s.add(p)
        self.assertEqual(possible(s,x),'unknown')

    def test_no_converter_can_create_source(self):
        q=sets([],['A','B','U'])
        self.assertEqual(q['without_energy'],7)
        self.assertFalse(any(v['available']for v in q['examples']))
        self.assertEqual(sets(['U'],['A','B','U'])['energizable'],4)
