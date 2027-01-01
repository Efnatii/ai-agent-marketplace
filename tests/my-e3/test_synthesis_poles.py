"""Terminal, motion and guard counterexamples on product-neutral inputs."""
from pathlib import Path
import unittest,sys
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_prearmed import prepare
from engine.panel_pole_replay import PoleBank,later_button
from engine.formula import ref,names


class Poles(unittest.TestCase):
    def setUp(self):
        c=SimpleNamespace(memo={},positions={},drivers={},reported_inputs={})
        def attach(v):c.positions=v
        c.observe_failure=attach
        self.c=c
        self.bank=PoleBank({'M':dict(signal='X',supply='POWER',make=4,release=3,
                                      invert=False,pins=['FORWARD','INVERSE'])},c,[])

    def command(self,t,x,power=True):
        self.bank.advance(t)
        d={'X':x,'POWER':power}
        wakes=set()
        self.bank.update(t,d,d,wakes)
        return wakes

    def test_polarity_and_disappearing_pulse(self):
        self.assertEqual(self.command(0,True),{4})
        self.assertFalse(self.command(2,False))
        self.assertEqual(self.command(4,True),{8})
        self.assertFalse(any(self.c.positions.values()))
        self.command(8,True)
        self.assertTrue(all(self.c.positions.values()))
        self.assertEqual(self.command(9,True,False),{12})
        self.command(12,True,False)
        self.assertFalse(any(self.c.positions.values()))
        self.assertEqual(self.bank.cancelled['M'],1)
        self.assertFalse(self.bank.ties)
        self.bank.close()
        self.assertEqual(self.c.positions,{})

    def test_coincidence(self):
        self.bank.winding_log=[]
        self.command(0,True)
        self.assertEqual(self.command(4,False),{7})
        self.assertEqual(self.bank.ties,[dict(t=4,owner='M')])
        self.command(7,False)
        from engine.panel_service_effects import movements,transfer
        trace=dict(events=self.bank.travel_log,ties=self.bank.ties,tracked=['M'])
        measured=movements(trace,{'M':{'LOAD'}},12)
        self.assertEqual(measured['M']['changes'],[4,7])
        self.assertEqual(measured['M']['spans'][0]['width'],3)
        self.assertEqual(transfer(['M'],measured,[],[])['state'],'boundary')
        self.assertEqual(transfer(['unseen'],measured,[],[])['state'],'untracked')
        self.assertEqual(transfer([],measured,[],[])['state'],'unassigned')

    def test_button_only_in_own_window(self):
        plan=[dict(t=1,set={'X':True}),dict(t=3,set={'X':False})]
        m=dict(scenarios={'S':dict(steps=plan,id='S')},inputs={'X':dict(kind='button')})
        old=dict(id='S',trace=[dict(t=1,delta={'X':1,'Q':1}),dict(t=3,delta={'X':0})])
        run=dict(trace=[],duration=50,pole_events=dict(gates={'Q':dict(button='X',spans=[[9,13]])}))
        trial,rec=later_button(m,old,run)
        self.assertEqual(rec['sample'],[10,12])
        self.assertEqual([r['t'] for r in m['scenarios']['S']['steps']],[1,3])
        self.assertEqual([r['t'] for r in trial['scenarios']['S']['steps']],[10,12])
        run['pole_events']['gates']['Q']['spans']=[[9,11]]
        self.assertIsNone(later_button(m,old,run))
        run['pole_events']['gates']['Q']['spans']=[[9,14]]
        m['inputs']['X']['kind']='feedback'
        self.assertIsNone(later_button(m,old,run))


class Prearm(unittest.TestCase):
    def setUp(self):
        self.q=dict(behavior='hold',expr='PB',required='GO & FREE',reset='CANCEL')
        self.m=dict(inputs={'PB':dict(kind='button')},logic={'CMD':self.q,
                 'GO':dict(expr='PB & OK & ~LOCK',supply='RAIL')},settings={})
    def proof(self):
        p=[]
        term=prepare(self.m,'CMD',{'RAIL':{'found':True}},p)
        return term,p
    def test_cofactor_preserves_loss_and_reset(self):
        t,p=self.proof()
        self.assertEqual(p[0]['proof'],'unsat')
        self.assertNotIn('GO',names(t))
        a=dict(PB=True,FREE=True,RAIL=True,CANCEL=False,LOCK=False,OK=True)
        self.assertTrue(ref(t,a))
        for k in a:self.assertFalse(ref(t,{**a,k:not a[k]}))
        self.assertEqual(self.q['required'],'GO & FREE')
    def test_no_expansion(self):
        for spec in (dict(critical=True),dict(behavior='latch'),dict(expr='PB | OK'),
                     dict(expr='PB & DEP'),dict(supply='OTHER'),dict(target='LOAD')):
            self.m['logic']['GO']=dict({'expr':'PB & OK','supply':'RAIL'},**spec)
            self.m['logic']['DEP']=dict(expr='~PB')
            self.assertFalse(self.proof()[1])
