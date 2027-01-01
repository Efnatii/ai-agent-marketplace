from unittest import TestCase
import test_mcp
from engine.panel_ingress import _cut,evaluate,choices,propose
from engine.panel_freshness import Lease,adversaries


def small():
    def sense():
        return dict(kind='telemetry',domain='DRY',state='model',refs=['R'])
    m=dict(inputs=dict(UP=sense(),ACK=sense()),logic=dict(PERMIT=dict(role='permit'),WARN=dict(role='alarm')),
           external={},settings={'catalog':['P2']},resources={})
    rows=[]
    contacts=[]
    for name,fn in [('PERMIT',[('UP','no','P','Y'),('LOCAL','no','Y','X'),('ACK','no','X','OUT')]),
                    ('WARN',[('UP','nc','P','ALARM'),('ACK','nc','P','ALARM')])]:
        keys=[]
        for drive,kind,left,right in fn:
            key=name+str(len(keys))
            keys.append(key)
            contacts.append(dict(id=key,kind=kind,left=left,right=right,owner='input',
                  drive=drive,output=name,supply='DC'))
        rows.append(dict(signal=name,source='P',request=fn[-1][-1],reset=None,supply='DC',
                         branches=dict(SET=keys),behavior='comb'))
    trace=[dict(t=0,delta=dict(LOCAL=1,DC=1,WARN=1)),
           dict(t=20,delta=dict(ACK=1,UP=1,WARN=0,PERMIT=1)),
           dict(t=30,delta=dict(ACK=0,WARN=1,PERMIT=0)),
           dict(t=40,delta=dict(ACK=1,WARN=0,PERMIT=1)),
           dict(t=50,delta=dict(LOCAL=0,PERMIT=0))]
    d=dict(circuits=rows,wire_contacts=contacts,coils=[],supply_map={'DC':dict(domain='DC24',found=True,pair=['P','N'])},
           scenarios=[dict(id='cycle',trace=trace)])
    return m,d


class DigitalCoupling(TestCase):
    def test_shared_condition_independent_contacts_and_hardwired_interlock(self):
        m,d=small()
        r=propose(m,d)
        self.assertEqual(len(r['programs']),1)
        self.assertEqual(len(r['sources']),2)
        self.assertFalse(r['approval'] or r['active'])
        p=r['programs'][0]
        self.assertEqual(p['method'],'isolate')
        self.assertEqual([a['pins'] for a in p['connections']],[['11','14'],['21','22']])
        self.assertEqual(r['circuits'][0]['hardwired'],['PERMIT1'])
        self.assertTrue(all(z['proof']=='unsat' for z in r['circuits']))
        self.assertEqual(r['tests']['different'],0)
        self.assertEqual(r['tests']['replay_unsafe'],1)
        self.assertEqual(r['tests']['after_expiry'],0)
        self.assertEqual(r['tests']['untrusted_time'],1)
        self.assertEqual([z['still_on'] for z in r['tests']['stale']],[['PERMIT'],[]])
        self.assertEqual(len(d['wire_contacts']),5)

    def test_keep_tap_and_prevent_mix_across_supplies(self):
        c=('P','Z','DC',())
        e=[('P','X','A',None,False,True),('X','Z','B',None,False,True)]
        self.assertEqual(len(_cut(c,e,{'A','B'},set(),False)[0]),1)
        self.assertEqual(len(_cut(c,e,{'A','B'},{'X'},False)[0]),2)
        e[0]=('P','X','A','OTHER',False,True)
        self.assertEqual(len(_cut(c,e,{'A','B'},set(),False)[0]),2)
        e.append(('X','Q','INTERLOCK',None,False,False))
        self.assertEqual(len(_cut(c,e,{'A','B'},set(),False)[0]),2)

    def test_absent_is_not_a_negated_value(self):
        self.assertTrue(evaluate([('FAULT',False)],dict(FAULT=0),{'FAULT'}))
        for record,valid in [({},set()),({}, {'FAULT'}),({'FAULT':0},set()),({'FAULT':'0'},{'FAULT'})]:
            self.assertFalse(evaluate([('FAULT',False)],record,valid))

    def test_card_specific_bounds_and_pins(self):
        m,d=small()
        r=propose(m,d)
        cards=choices()
        self.assertEqual(len(cards[0]['ports']),7)
        self.assertEqual(cards[0]['ports'][5],[2,1])
        self.assertEqual(r['options'][0]['outputs'][0]['ma'],18)
        self.assertIn('under_current',r['options'][2]['outputs'][0]['issues'])
        self.assertEqual(r['options'][0]['budgets'][0]['remaining_ms'],5)

    def test_not_transfer_at_no_compatible_device(self):
        m,d=small()
        m['settings']['catalog']=['P1']
        self.assertIsNone(propose(m,d)['selected'])
        m['inputs']['UP']['contact_capacity']=dict(no=1)
        m['inputs']['ACK']['kind']='external'
        self.assertIsNone(propose(m,d))

    def test_frame_lifetime_requires_independent_witness(self):
        w={'A':True}
        l=Lease(w,10)
        self.assertFalse(l.read(0)['A'])
        self.assertTrue(l.push(1,1,0,w,valid=True))
        self.assertFalse(l.push(9,1,0,w,valid=True))
        self.assertTrue(l.read(9)['A'])
        self.assertFalse(l.read(10)['A'])
        self.assertFalse(l.push(10,2,0,w,valid=True))
        self.assertFalse(l.push(10,2,11,w,valid=True))
        self.assertTrue(l.push(12,3,11,w,valid=True))
        self.assertFalse(l.push(13,4,13,w,valid=False))
        self.assertFalse(l.read(13)['A'])
        with self.assertRaises(ValueError):l.read(12)
        self.assertEqual(adversaries(w,lambda x:x,['A']),
                         {'at_expiry':[],'number_only':[],'false_origin':['A']})
