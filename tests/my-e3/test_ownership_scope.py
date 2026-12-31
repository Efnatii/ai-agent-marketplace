from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_records import scope_of,load_actions
from engine.panel_campaign import unsuitable
from engine.panel_intent_gate import assess


def make(assign,conflict=False):
    a=dict(decision='D1',state='accepted'if assign else 'pending',owner='External',assigned=assign)
    x=dict(index=4,base=True,scope=[a],further_limiting_possible=False,checks=['A'])
    if conflict:x['scope'].append(dict(a,decision='D2'))
    def plan(key):return dict(target=key,action='old action',category='load',policy_can_affect=False)
    data=dict(limit_points=[dict(point=2,tests=['ALL']),dict(point=4,tests=['ALL','AFTER'],
       responsibility=scope_of(x),charge_remains=False)],
       dispatch_effects=[x,dict(index=5,base=True,checks=['A'])],
       retry_options=[plan('contract_results.AFTER'),plan('contract_results.ALL'),plan('diagnosis.A')])
    load_actions(data)
    return data['retry_options']


class ExternalScope(unittest.TestCase):
    def test_only_exact_membership(self):
        one,more,other=make(True)
        self.assertTrue(one['assigned_outside'])
        self.assertEqual(more['load_scope']['other'],[2])
        self.assertEqual(other['load_scope']['other'],[5])
        self.assertFalse(any(q.get('assigned_outside') for q in (more,other)))
        self.assertTrue(unsuitable(one,{},{}))
        g=assess({'changed':['logic.X']},[],{'X':one},set(),'X')
        self.assertEqual(g['reason'],'external_scope')
        g=assess({'changed':['duties.Y']},[],{'X':one},set(),'X')
        self.assertFalse(g['blocked'])
        self.assertFalse(one['load_scope']['details'][0]['changes_limit'])

    def test_pending_or_contradiction_stays_open(self):
        for one in (make(False)[0],make(True,True)[0]):
            self.assertFalse(one.get('assigned_outside'))
            self.assertEqual(one['load_scope']['pending'],[4])
            self.assertIn('нулевое',one['action'])

    def test_seed_cannot_bypass_geometric_lower_bound(self):
        h=dict(fixed_banks={'deficit_mm':10},action='Different architecture')
        a=assess({},['seed'],{'X':h},set(),'X')
        self.assertEqual(a['reason'],'fixed_banks')
        self.assertEqual(unsuitable(h,dict(settings={'seed':2}),{}),h['action'])
