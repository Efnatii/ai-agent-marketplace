import unittest,sys
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_prearmed import grouped,prepare


def fixture():
    pins={'RUN':dict(kind='button'),'FEED':dict(kind='supply'),'LIVE':dict(kind='supply')}
    gate=dict(expr='RUN & OPEN & ~ALARM & (LOCAL | ENABLE)',title='Включение',role='command',
              domain='DC24',supply='FEED',refs=['START'])
    start=dict(behavior='hold',expr='RUN',required='ALLOW & FREE',supply='LIVE',reset='ABORT')
    logic=dict(ALLOW=gate,DRIVE=start,FAN=dict(start),OTHER=dict(expr='ALLOW'))
    return dict(logic=logic,inputs=pins,settings={}),dict(Z=dict(functions=sorted(logic))),{'logic.ALLOW':['Z']}


class CommonGuard(unittest.TestCase):
    def test_preserve_front_level_reset(self):
        d,m,o=fixture()
        src=deepcopy(d)
        row,=grouped(d,m,o,{})
        self.assertEqual(row['proof'],'unsat')
        self.assertEqual(row['users'],['DRIVE','FAN'])
        self.assertFalse(row['approval'])
        u=row['derived']
        self.assertEqual(d['logic'][u]['supply'],'FEED')
        self.assertTrue(u in m['Z']['functions'])
        self.assertEqual(o['logic.'+u],['Z'])
        self.assertEqual(d['logic']['ALLOW']['expr'],'RUN & '+u)
        self.assertNotIn('RUN',d['logic'][u]['expr'])
        for key in ('DRIVE','FAN'):
            self.assertEqual(src['logic'][key],d['logic'][key])
            proof=[]
            prepare(d,key,{'FEED':{'found':True}},proof)
            self.assertEqual(set(proof[0]['inputs']),{'RUN','FREE','FEED','ABORT',u})
        self.assertEqual(d['logic']['OTHER'],src['logic']['OTHER'])

    def test_critical_independent_or_edge_dependent(self):
        for gate in ({'expr':'RUN & (OPEN | RUN) & LOCAL'},{'critical':True},
                     {'target':'OUT'},{'expr':'RUN & SECRET & OPEN'},{'expr':'RUN | OPEN'}):
            d,m,o=fixture()
            d['logic']['ALLOW'].update(gate)
            d['logic']['SECRET']=dict(expr='RUN & PERMIT')
            before=deepcopy(d)
            self.assertFalse(grouped(d,m,o,{}))
            self.assertEqual(before,d)
        d,m,o=fixture()
        self.assertFalse(grouped(d,m,o,{'separate':[['DRIVE','FAN']]}))
        del d['logic']['FAN']
        self.assertFalse(grouped(d,m,o,{}))
