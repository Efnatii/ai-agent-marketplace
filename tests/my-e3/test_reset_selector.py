from itertools import product
from unittest import TestCase
import test_mcp
from engine.panel_reset_selector import build,isolation,request,verify_assignment
from engine.panel_control import traverses,body


class ResetSelector(TestCase):
    def setUp(self):
        self.pins,self.tail=build('K','V','L','A','RESET',
            ('|',('&',('no','a'),('nc','b')),('no','c')), ('no','d'))
        self.all=self.pins+self.tail

    def test_independent_conditions(self):
        self.assertEqual(request(body('Q',{'expr':'A','required':'B','reset':'C'})),('&','A','B'))
        for a,b,c,d in product([False,True],repeat=4):
            signals=dict(a=a,b=b,c=c,d=d)
            roads=[(e['left'],e['right']) for e in self.all if signals[e['drive']]==(e['kind']=='no')]
            reset=(a and not b) or c
            self.assertEqual(traverses(roads,'L','A'), d and not reset)
            self.assertEqual(traverses(roads,'L','RESET'),reset)
        self.assertTrue(isolation(self.all,'A','RESET')['passed'])

    def test_bridge_is_rejected(self):
        self.tail[0]['left']='RESET'
        self.assertFalse(isolation(self.all,'A','RESET')['passed'])

    def test_common_required(self):
        legs=self.pins
        for i,e in enumerate(legs):
            e.update(owner='K',group_no=i//2+1,pins=[str(i//2)+'1',str(i//2)+('2' if i%2==0 else '4')])
        d=dict(reset_selectors={'K':dict(contacts=[e['id'] for e in legs],isolation=dict(poles=3))},
               wire_contacts=legs)
        verify_assignment(d)
        self.assertEqual(d['reset_selectors']['K']['assigned'],3)
        legs[-1].update(owner='L')
        with self.assertRaises(ValueError):verify_assignment(d)
