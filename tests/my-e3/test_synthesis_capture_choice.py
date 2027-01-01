"""Integral timer to holding coil. Settings, output and boundary evidence."""
import unittest
from decimal import Decimal as D

import test_mcp
from engine.panel_capture_choice import fit,profile
from engine.panel_technology import devices


class ClockAndLoad(unittest.TestCase):
    def test_strict_no_equal_edges(self):
        # A holding contact cannot win by picking the convenient order at a tie.
        s=dict(step=10,rate=0,minus=10,plus=10)
        self.assertEqual(fit(100,135,5,s)['possible'],0)
        q=fit(100,145,5,s)
        self.assertEqual(q['first_ms'],120)
        self.assertEqual(q['last_ms'],120)
        self.assertEqual(q['best']['margin_ms'],10)
        self.assertFalse(q['installed'])

    def test_compare_discrete_optimization_to_complete_table(self):
        for step,cap in ((1,250),(5,192),(10,100),(3,141)):
            for rate in ('0','0.00005','0.04'):
                s=dict(step=step,capacity=cap,rate=float(rate),minus=7,plus=9)
                rows=[]
                for x in range(step,cap+1,step):
                    margin=min(D(x)*(1-D(rate))-7-98,188-5-D(x)*(1+D(rate))-9)
                    if margin>0:rows.append((margin,x))
                q=fit(98,188,5,s)
                self.assertEqual(q['possible'],len(rows))
                self.assertEqual(q['passed'],bool(rows))
                if rows:
                    self.assertAlmostEqual(q['best']['margin_ms'],float(max(rows)[0]))
                    self.assertEqual(q['first_ms'],rows[0][1])
                    self.assertEqual(q['last_ms'],rows[-1][1])

    def test_coupler_rejects_power_and_contact_gaps(self):
        card=devices()['timed_isolators'][0]
        self.assertTrue(profile(card,24,220,7)['passed'])
        for dc,ac,load in [(20,220,7),(27,220,7),(24,24,7),(24,220,None),
                           (24,220,1),(24,220,2000)]:
            self.assertFalse(profile(card,dc,ac,load)['passed'])
        self.assertFalse(profile(dict(card,sink_ma=1),24,220,7)['passed'])
        self.assertFalse(profile(dict(card,minimum_mw=2000),24,220,7)['passed'])
        self.assertFalse(profile(card,24,220,7)['verified'])
