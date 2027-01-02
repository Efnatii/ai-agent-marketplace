from collections import Counter
from unittest import TestCase
import test_mcp
from engine import panel_interval_arm as arm
from engine import panel_timer_isolation as interface
from engine.panel_mount import packing
from test_timer_isolation import timer_set


class IntervalArm(TestCase):
    def fixture(self):
        original=dict(supply='AC',role='command',domain='AC240',title='Start',expr='PUSH',
                      required='READY',reset='STOP',target='B',strategy='close',release_ms=220,
                      behavior='hold',refs=['spec'])
        m=dict(logic=dict(P=original),inputs={})
        row,=arm.prepare(m,dict(M=dict(functions=['P'])),{'logic.P':['M']},{})
        return row

    def test_timed_gate_cannot_be_bypassed_or_retimed(self):
        q=self.fixture()
        self.assertTrue(q['proof']['inductive'])
        def check(**delta):
            return arm.proof(q['before'],q['release'],dict(q['after'],**delta),q['ready'])
        self.assertFalse(check(required='READY')['inductive'])
        self.assertFalse(check(release_ms=149)['inductive'])
        self.assertFalse(check(target='OTHER')['inductive'])
        self.assertFalse(arm.proof(q['before'],dict(q['release'],reset='STOP'),
                                   q['after'],q['ready'])['inductive'])

    def test_supply_check_reads_real_terminals(self):
        d=timer_set()
        interface.assign_inputs(d)
        cell,c=d['cell_plan'][0],d['circuits'][0]
        def good():return interface.power_checked(c,cell,cell['pair'])
        self.assertTrue(good())
        for pin in ('2','3','4','6','7','8','9'):
            saved=cell['terminals'].copy()
            cell['terminals'][pin]='X'
            self.assertFalse(good(),pin)
            cell['terminals']=saved
        c['source']=cell['pair'][0]
        self.assertFalse(good())

    def test_dual_permit_keeps_raw_reset_and_power_supervision(self):
        src=dict(self.fixture()['before'],required='A & B & C & D & E')
        m=dict(logic=dict(P=src),inputs={})
        using=dict(synthesis=dict(technology=['interval_permit']))
        r,=arm.prepare(m,dict(M=dict(functions=['P'])),{'logic.P':['M']},using)
        gate,=r['permission']
        self.assertEqual(r['after']['reset'],'STOP')
        self.assertTrue(r['proof']['inductive'])
        bad={gate:dict(m['logic'][gate],expr='A & B & C & D')}
        self.assertFalse(arm.proof(src,r['release'],r['after'],r['ready'],bad)['inductive'])
        with self.assertRaises(ValueError):
            arm.proof(src,r['release'],r['after'],r['ready'],{gate:dict(bad[gate],supply='B')})

    def test_gaps_and_separate_fragments(self):
        w=Counter({11500:17,6200:10,22500:3,16000:4})
        spans=[115000,129000,148500]
        ok=packing(w,spans,0)
        self.assertTrue(ok['fit'])
        self.assertTrue(all(r['used_mm']<=r['limit_mm'] for r in ok['rows']))
        self.assertFalse(packing(w,spans,115)['fit'])
        self.assertFalse(packing(Counter({4000:3}),[6500,6500],0)['fit'])
