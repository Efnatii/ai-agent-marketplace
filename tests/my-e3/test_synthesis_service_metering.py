"""Two ordinary sensing circuits. Sensors, voltage and terminal numbers are distinct."""
from unittest import TestCase
import test_mcp
from engine.panel_service_metering import observe


class Metering(TestCase):
    def test_independent_indication_and_measurement(self):
        def item(code,kind,**kw):
            return dict(id=code,domain='AC415',phase='3L',zone='X',voltage_ref=True,**{'class':kind},**kw)
        duties={q['id']:q for q in (item('A','entry'),item('B','premeasure',service='A'),item('C','bus_meter'))}
        arcs=[]
        for j in range(4):
            for uid,l,r,k in [('A','g','s','breaker'),('B','g','u','fuse'),('C','s','d','breaker')]:
                if j==3 and uid!='A':continue
                ref=uid+str(j)
                arcs.append(dict(id=ref,device=uid,service=uid,kind=k,gate=None,left=l+str(j),right=r+str(j)))
        ports=[dict(id=a,conductors=[z+'0',z+'1',z+'2',n+'3'])for a,z,n in
               (('A','g','g'),('B','u','g'),('C','d','s'))]
        design=dict(network=dict(arcs=arcs,ports=ports,default={}),
                instruments=dict(f=dict(origin='B',model='instrument',terminals=['L1','L2','L3','N'])),
                circuits=[dict(supply='e',signal='Lamp',role='indicator',closed_supply=True,source='d0',back='s3')],
                supply_map=dict(e=dict(source='C',pair=['d0','s3'],measurement=True,found=True)))
        report=observe(dict(duties=duties),design)
        self.assertEqual(report['summary'],dict(branches=2,paths=8,matched=8,inconsistent=0,
                       observed=6,at_device=4,unbound=2,before=1,approval=False,measured=False))
        self.assertEqual(report['rows'][1]['unused'],['L2','L3'])
        self.assertEqual(report['rows'][1]['conductors'][0]['path'][0]['service'],'A')
        self.assertEqual(report['rows'][0]['conductors'][3]['path'],[])
