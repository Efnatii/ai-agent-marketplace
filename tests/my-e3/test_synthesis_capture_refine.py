"""Reproduce the two failure mechanisms on an anonymous timing fixture."""
from itertools import product
from unittest import TestCase

import test_mcp
from engine.panel_capture_refine import optimise,conflicts


class CoupledTiming(TestCase):
    def test_timing_contract_without_pin_mutations(self):
        take=dict(rate=.0001,step=1,minus=5,plus=6)
        c=dict(floor=122,ceiling=158,gate=149,make=6)
        q=optimise(take,take,**c)
        self.assertTrue(q['viable'])
        self.assertFalse(q['installed'])
        self.assertFalse(q['authorised'])
        def spare(x,y):
            return min(y*.9999-5-122,158-x*1.0001-6,
                       x*.9999-5-y*1.0001-6-6,149-y*1.0001-6-6)
        oracle=max(spare(a,b)for a,b in product(range(1,159),repeat=2))
        self.assertAlmostEqual(q['margin_ms'],oracle)

    def test_long_release_can_make_entire_catalogue_infeasible(self):
        s=dict(rate=.0001,step=1,minus=5,plus=6)
        q=optimise(dict(s,plus=25),s,floor=122,ceiling=158,gate=149,make=6)
        self.assertFalse(q['viable'])
        self.assertEqual('unsat',q['proof'])

    def test_no_invented_boundary_for_coincident_signal(self):
        choice=dict(source='go',timer='ok',coil='keep')
        row=dict(id='cancel',before=dict(go=[[5,138]],ok=[],keep=[]),
                 after=dict(go=[[5,138]],ok=[[137,138]],keep=[[137,138]]),
                 status='cancelled',issues=['activation'])
        late=dict(id='late',before=dict(go=[[3,158]],ok=[[130,158]],keep=[]),
                  after=dict(go=[[3,174]],ok=[[139,174]],keep=[[163,201]]),
                  status='made',issues=['activation','actuator'])
        unclear=dict(row,id='mixed',issues=['shadow','activation'])
        cause=conflicts(dict(cases=[row,late,unclear]),choice)
        self.assertEqual(cause['wait'],dict(cancel=133))
        self.assertEqual(cause['expiry'],dict(late=160))
        self.assertEqual(cause['unclassified'],['mixed'])
        self.assertFalse(cause['required'])
