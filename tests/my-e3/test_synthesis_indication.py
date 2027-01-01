from unittest import TestCase
from itertools import product
import test_mcp
from engine.panel_indication import propose, exercise, attach, width
from engine.panel_technology import devices


def fixture():
    name='outlet'
    source='2CDS282001R0164'
    h=devices()['indicators'][0]
    group=dict(id=name,source='lamp',names=['activated','released','alarm','discrepancy'],
               tree=['trip',['away',['in','discrepancy','activated'],['in','released','discrepancy']],'alarm'])
    rows=[]
    for a,b,c in product((False,True),repeat=3):
        value=('alarm' if c else 'discrepancy' if a==b else 'activated' if a else 'released')
        rows.append(dict(inputs={'in':a,'away':b,'trip':c},output=value))
    group['table']=rows
    model=dict(inputs={},resources={},logic={n:dict(role='indicator') for n in group['names']},arcs=[])
    for sig,role,mount in [('in','closed','H1'),('away','open','H2'),('trip','tripped','S')]:
        model['inputs'][sig]=dict(kind='feedback',sensing=name,observe=role,contact_resource=sig)
        spec=dict(duty=name,mount=mount,kind=role,model=source)
        pins=dict(common='95',nc='96',no='98') if mount=='S' else dict(common='11',nc='12',no='14')
        model['resources'][sig]=dict(category='feedback',article=h['alarm' if mount=='S' else 'driver'],
                                     require=spec,contact_sets=[pins])
    return model,dict(devices=[dict(id=name+'.CB',candidate=source)]),group


class PassiveIndicator(TestCase):
    def test_existing_position_signal_only(self):
        m,net,g=fixture()
        kit=propose(m,net,g)
        self.assertEqual('in',kit['signal'])
        self.assertEqual(8.8,width(dict(side_indication={'in':kit})))
        m['arcs'].append(('in','other_output'))
        self.assertIsNone(propose(m,net,g))
        m['arcs'].clear()
        net['devices'].append(dict(id='outlet.RCD',candidate='unverified'))
        self.assertIsNone(propose(m,net,g))
        net['devices'].pop()
        m['resources']['in']['require']['mount']='H2'
        self.assertIsNone(propose(m,net,g))

    def test_actual_throw_paths_and_travel(self):
        m,net,g=fixture()
        kit=propose(m,net,g)
        parts=[]
        def tree(branch,start):
            key,lo,hi=branch
            for typ,out in [('nc',lo),('no',hi)]:
                n=str(len(parts))
                end='A.'+out if isinstance(out,str) else 'wire'+n
                parts.append(dict(id=n,drive=key,kind=typ,left=start,right=end))
                if key=='in' and start=='wire4':kit['points'].append(n)
                if isinstance(out,list):tree(out,end)
        tree(g['tree'],'feed')
        rated=exercise(kit,g,parts,'feed',rated=True)
        self.assertTrue(rated['rated_only'])
        self.assertEqual((8,0,[]),(rated['normal'],rated['abnormal'],rated['counterexamples']))
        proof=exercise(kit,g,parts,'feed')
        self.assertEqual((8,24),(proof['normal'],proof['abnormal']))
        self.assertEqual({'gap':2,'lag':2,'overlap':3},proof['deviation'])
        self.assertFalse(proof['qualified'])
        parts[0]['left']='interrupted'
        with self.assertRaises(ValueError):exercise(kit,g,parts,'feed')

    def test_physical_poles_do_not_share_a_common(self):
        m,net,g=fixture()
        kit=propose(m,net,g)
        kit['points']=['a','b']
        legs=[dict(points=[pt],kind=kind,supply='lamp',load=g['id']) for pt,kind in [('a','nc'),('b','no'),('c','co')]]
        pins=[]
        spec=dict(article=kit['driver'],verified=True)
        other=attach(kit,legs,spec,lambda rows:'unit',lambda own,leg,slot,labels:pins.extend(y for y in labels if y))
        self.assertEqual([legs[-1]],other)
        self.assertEqual({'13','14','21','22'},set(pins))
        self.assertFalse(spec['verified'])
        with self.assertRaises(ValueError):attach(kit,legs[:-1],spec,lambda q:'',None)
