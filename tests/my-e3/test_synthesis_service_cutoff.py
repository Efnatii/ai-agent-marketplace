from unittest import TestCase
import test_mcp
from engine.panel_service_cutoff import contacts,segments,bind
from engine.panel_service_currents import profile
from engine.panel_inputgroups import shared_release


class Cutoff(TestCase):
    def setUp(self):
        self.cmd=dict(start=0,end=120,pending=False)
        self.spec=shared_release('A9A26946')['cutoff']
        m={'inputs':{'O':dict(kind='feedback',observe='open',sensing='line'),
                     'C':dict(kind='feedback',observe='closed',sensing='line'),
                     'Other':dict(kind='feedback',observe='open',sensing='B')}}
        item=dict(auxiliaries=[dict(signals=['O','C','Other'],roles=['open','closed'])])
        self.sig=contacts(m,item,dict(id='line'),self.spec)
        self.assertEqual(set(self.sig['feedback']),{'O','C'})
        self.assertIsNone(contacts(m,item,dict(id='unassigned'),self.spec))

    def test_command_removed_before_closing(self):
        steps=[dict(t=0,delta={'O':1}),dict(t=156,delta={'O':0,'C':1})]
        r=segments(steps,self.sig,self.cmd)
        self.assertEqual((r['isolated_ms'],r['possible_ms'],r['margin_ms']),(120,0,36))
        self.assertFalse(r['current_measured'])
        self.assertEqual(self.sig['coil'],['C2','C1'])

    def test_contact_and_rail_together(self):
        z=dict(cutoff=self.sig,signal='S',supply='AC',device='host',article='A9A26946')
        p={'Load':dict(kind='load',signal='S',supply='AC',invert=False,ma=None)}
        steps=[dict(t=0,delta=dict(S=1,AC=1)),dict(t=30,delta=dict(C=1)),
               dict(t=85,delta=dict(C=0,O=1)),dict(t=120,delta=dict(S=0))]
        r=segments(steps,self.sig,self.cmd)
        self.assertEqual((r['unobserved_ms'],r['possible_ms'],r['isolated_ms']),(30,55,35))
        s=profile(dict(trace=steps,windings=[],end=120),p,{},set(),{},bind(p,[z]))['feeds'][0]
        self.assertEqual(s['missing'],['Load'])
        self.assertEqual(s['interrupted'],['Load'])
        self.assertEqual(s['records'][1]['t'],85)
        self.assertEqual(s['records'][1]['released'],['Load'])
        self.assertEqual(s['records'][1]['without_operating'],[])
        self.assertFalse(s['currents_complete'])
