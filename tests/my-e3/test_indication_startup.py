"""Startup ordering operates only on a compiled, electrically observed selector."""
from itertools import product
from unittest import TestCase
import test_mcp
from engine.panel_startup import choose,verify,ending,endings_match


def group():
    inputs={n:dict(contact_resource='Pole_'+n,observe=kind)
            for n,kind in [('ZZ','closed'),('AA','open'),('X','tripped')]}
    m=dict(inputs=inputs,arcs=[('ZZ','GREEN'),('AA','WHITE')])
    names=['RED','GREEN','WHITE','PENDING']
    truth=[]
    for x,a,b in product((0,1),repeat=3):
        label='RED' if x else 'PENDING' if a==b else 'GREEN' if b else 'WHITE'
        truth.append(dict(inputs=dict(X=x,AA=a,ZZ=b),output=label))
    tree=['X',['AA',['ZZ','PENDING','GREEN'],['ZZ','WHITE','PENDING']],'RED']
    g=dict(id='AUX',names=names,order=['X','AA','ZZ'],tree=tree,table=truth,size=4,
           source='LIGHT',tried=[dict(size=4,order=['X','ZZ','AA'])],passed=True)
    rows=[dict(t=0,delta=dict(ZZ=True)),dict(t=80,delta=dict(LIGHT=True,PENDING=True)),
          dict(t=89,delta=dict(PENDING=False,GREEN=True))]
    d=dict(input_mechanisms=[dict(signal=l,factory_capacity=dict(co=1),pickup=l=='ZZ')for l in ['AA','ZZ']],
           service_motion=dict(cases=[dict(id='LIVE',trace=rows,field=True,end=330)]),
           coils=[dict(driver='ZZ',supply='LIGHT',ma=30)],shared_lamps=[g])
    return m,g,d


class LampSequence(TestCase):
    def test_a_shift_requires_the_same_confirmed_movement(self):
        def event(arrival=14,t=114,position=True,motion=100):
            p=dict(source=dict(at=0,button='STOP'),signal_trace=[dict(t=t,delta=dict(V=False))],
              results=[dict(duty='A',action='OFF',status='arrived',time=t,level=False,command=arrival,
                    from_button=arrival,motion_ms=motion,expected={'open':True},observed={'open':position})],
              orders=[dict(duty='A',signal='OFF',matched=True,arrival_ms=arrival)],
              moves=[dict(duty='A',event='motion',mechanism='motor',t=t)])
            return ending(dict(service_motion=dict(paths=[p])),'V',dict(period='link.0',stop=t))
        old=event()
        self.assertTrue(endings_match(old,event(19,119),114,119))
        self.assertFalse(endings_match(old,event(14,119,motion=105),114,119))
        self.assertFalse(endings_match(old,event(19,119,position=False),114,119))
        self.assertFalse(endings_match(old,event(19,120),114,120))

    def test_stable_positions_from_powered_period(self):
        m,g,d=group()
        choose(m,g,d)
        self.assertEqual(g['order'],['X','ZZ','AA'])
        before=verify(d)
        self.assertEqual(before['summary']['matched'],0)
        self.assertEqual(before['summary']['before'],1)
        self.assertEqual(before['rows'][0]['baseline'][0]['stop'],89)
        d['coils'][0]['driver']='AA'
        v=d['service_motion']['cases'][0]['trace']
        v[1]['delta']=dict(LIGHT=True,GREEN=True)
        v.pop()
        p=verify(d)
        self.assertEqual(p['summary']['matched'],1)
        self.assertEqual(p['summary']['after'],0)
        v[1]['t']+=1
        self.assertFalse(verify(d)['rows'][0]['same_inputs'])

    def test_no_optimization_of_a_command_or_unknown_position(self):
        for why in ('command','direct','reversal','changed','off','supply','unpowered','size','forced'):
            m,g,d=group()
            q=d['service_motion']['cases'][0]
            if why=='command':m['arcs'].append(('AA','ALLOW'))
            elif why=='direct':d['coils']=[]
            elif why=='reversal':q['trace'].append(dict(t=200,delta=dict(AA=1,ZZ=0)))
            elif why=='changed':g['table'][0]['output']='GREEN'
            elif why=='off':q['trace'][1]['delta']['LIGHT']=False
            elif why=='supply':d['coils'][0]['supply']='PANEL'
            elif why=='unpowered':q['field']=False
            elif why=='size':g['tried'][0]['size']=5
            elif why=='forced':m['inputs']['ZZ']['contact_policy']='direct'
            choose(m,g,d)
            self.assertNotIn('startup_order',g,why)
