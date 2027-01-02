from unittest import TestCase
from itertools import product
import test_mcp
from engine.panel_service_drive import interval,selector
from engine.panel_open_order import order_reserve


class Drive(TestCase):
    def test_single_lag_and_strict_minimum(self):
        buffer=dict(eligible=True,article='sink',make_ms=12,open_ms=19,rail='S')
        timer=dict(chosen=True,eligible=True,nominal=180,mode='hold',signal='X',buffer=buffer,
                   tolerance=3,additional=15,lower=150,upper=217)
        cell=dict(backed=True,kind='hold',edge=True,stop='S',ms=180,signal='X',device=timer,
                  strict_min_ms=150,buffer=buffer)
        last=dict(make=9,release=12)
        result=interval(cell,last,150)
        self.assertEqual((result['low_ms'],result['high_ms']),(150,217))
        self.assertFalse(result['strict'])
        self.assertIsNone(interval(cell,dict(last,release=16),150))
        self.assertIsNone(interval(dict(cell,buffer=dict(buffer,rail='T')),last,150))
        self.assertIsNone(interval(dict(cell,stop=None),last,150))
        timer.update(nominal=181,lower=151,upper=218)
        self.assertTrue(interval(dict(cell,ms=181),last,150)['strict'])

    def test_common_must_be_same_physical_pole(self):
        wires=[]
        for name,mode,a,b,k,terminal in [('open','no','A','B','K1','14'),('permit','nc','A','J','K1','12'),
                                          ('close','no','J','C','K2','14')]:
            wires.append(dict(host='D',terminal=name,id=name,kind=mode,mechanical=mode,owner=k,drive=k,
                              pair='select',pins=['11',terminal],left=a,right=b))
        f=dict(duty='D',routed=True,mapped=True,common='A',open='B',close='C',commands=dict(open='K1',close='K2'),
               ids=[x['id'] for x in wires],contacts={x['id']:dict(arm=x['id'],owner=x['owner'],poles=x['pins']) for x in wires})
        self.assertTrue(selector(f,wires))
        wires[2]['left']='A'
        self.assertFalse(selector(f,wires))
        wires[2]['left']='J'
        wires[1]['pins'][0]='21'
        self.assertFalse(selector(f,wires))

    def test_margin_ranking_constrains_only_an_active_pair(self):
        pairs={(0,1):0.125,(0,2):1.125,(0,3):-1,(1,2):.5}
        caps=[1]*4
        constraints=[]
        u,levels=order_reserve(pairs,lambda mask:mask[0],caps,lambda *args:constraints.append(args))
        self.assertEqual(levels,[.125,.5,1.125])
        for sel in product((0,1),repeat=3):
            vals=(*sel,0)
            limit=min([x for (i,j),x in pairs.items() if vals[i] and vals[j]] or [max(levels)])
            def allowed(y):
                vector=[*vals,y]
                return all(sum(vector[p]*c for p,c in terms)<=z for terms,_,z in constraints)
            self.assertEqual(limit,levels[max(y for y in range(1,1+caps[u]) if allowed(y))-1])
