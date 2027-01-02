from unittest import TestCase
import test_mcp
from engine import panel_edge_seal as synthesis
from engine.panel_control import body
from engine import formula as F


class EdgeSeal(TestCase):
    def fixture(self):
        spec=dict(title='Action',role='command',domain='DC24',supply='V',expr='PUSH',reset='STOP',
                  required='FREE',behavior='hold',refs=['r'])
        data=dict(logic={'GO':spec,'PULSE':dict(spec,release_ms=125)},inputs={})
        changes=synthesis.prepare(data,{'m':dict(functions=['GO','PULSE'])},{'logic.GO':['m']},{})
        self.assertEqual(len(changes),1)
        self.assertEqual(data['logic']['PULSE']['behavior'],'hold')
        q=changes[0]
        self.assertTrue(q['proof']['inductive'])
        self.assertEqual(spec['behavior'],'hold')
        return q

    def test_hold_reject_release_and_stop(self):
        q=self.fixture()
        v={q['ready']:False,'GO':False}
        # Power up pressed, release, refuse, grant while held, release and
        # start. Removing a pickup permission does not reset the command.
        # STOP then clears it even if the button stays pressed.
        sequence=[(1,1,0,0),(0,0,0,0),(1,0,0,0),(1,1,0,0),(0,1,0,0),(1,1,0,1),
                  (1,0,0,1),(1,1,1,0),(1,1,0,0),(0,1,0,0),(1,1,0,1)]
        for push,free,stop,expected in sequence:
            v.update(PUSH=push,FREE=free,STOP=stop,V=True)
            for name,s in ((q['ready'],q['release']),('GO',q['after'])):
                v[name]=(F.ref(body(name,s),v) or v[name]) and not F.ref(F.parse(s['reset']),v)
            self.assertEqual(v['GO'],expected)

    def test_cut_and_release_are_independent(self):
        q=self.fixture()
        fail=synthesis.proof(q['before'],dict(q['release'],reset='STOP'),q['after'],q['ready'])
        self.assertEqual(fail['solver'],'sat')
        self.assertFalse(fail['inductive'])
        self.assertTrue(fail['counterexample'])
        fail=synthesis.proof(q['before'],q['release'],dict(q['after'],reset='~FREE'),q['ready'])
        self.assertFalse(fail['inductive'])
