from copy import deepcopy
import unittest

import test_mcp
from engine.panel_stages import insert


class PassiveMerge(unittest.TestCase):
    def setUp(self):
        self.target=dict(title='Stop',domain='DRY',role='trip',expr='HI | INHIBIT',refs=['R'])
        self.branch=dict(title='Held',expr='X',domain='DC24',supply='REG',critical=True,
                         role='trip',behavior='ton',delay_ms=400,refs=['R'])
        self.module={'logic':{'CANCEL':self.target,'HI':self.branch}}
        self.prior=deepcopy(self.module['logic'])
        self.rule=dict(expr='HI | INHIBIT | WARN')
        self.spec=dict(title='Limit',expr='PRESS & ~CONFIRMED',behavior='ton',delay_ms=350,timing_like='HI')

    def attempt(self):
        insert(self.module,self.target,set(self.prior),self.rule,{'WARN':self.spec},self.prior['CANCEL'],self.prior)

    def test_domain_and_scope_come_from_original_branch(self):
        self.attempt()
        q=self.module['logic']['WARN']
        self.assertEqual((q['supply'],q['domain'],q['refs']),('REG','DC24',['R']))
        self.assertNotIn('timing_like',q)
        self.assertTrue(q['critical'])
        self.assertEqual(self.target,self.prior['CANCEL'])
        self.assertEqual(self.branch,self.prior['HI'])

    def test_cannot_invent_source_or_bypass_existing_branch(self):
        for fixed in [dict(timing_like='REG'),dict(timing_like='CANCEL'),dict(supply='OTHER'),
                      dict(timing_like='OTHER'),dict(behavior='hold'),dict(behavior='tof')]:
            with self.subTest(fixed=fixed),self.assertRaises(ValueError):
                self.setUp()
                self.spec.update(fixed)
                self.attempt()
        self.setUp()
        self.rule['expr']='WARN | INHIBIT'
        with self.assertRaises(ValueError):
            self.attempt()
