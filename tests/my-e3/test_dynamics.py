"""Stateful counterexamples for request ownership, timing and restart."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine import panel_arbitration as order
from engine import panel_lifecycle as life
from engine import panel_chronology as times
from engine import panel_windows as windows


def sequence(points,key='CASE'):
    return dict(id=key,duration=max(p[0]for p in points),equivalents=True,
                trace=[dict(t=t,delta=v)for t,v in points])


def definition():
    return dict(cases=['CASE'],stop='STOP',channels=[
        dict(request='A',eligible='OK',command='X',done='DONE_X'),
        dict(request='B',eligible='OK',command='Y',done='DONE_Y',claim='RESERVED')])


class Arbitration(unittest.TestCase):
    def test_claim_outlasts_pulse_and_requires_new_edge(self):
        points=[(0,dict(OK=1)),(2,dict(A=1,X=1)),(3,dict(A=0,X=0)),(4,dict(B=1,RESERVED=1)),
                (5,dict(DONE_X=1)),(6,dict(B=0)),(7,dict(B=1,Y=1))]
        q=definition()
        r=order.monitor(q,sequence(points))
        self.assertTrue(r['passed'])
        self.assertEqual(r['counts']['held'],1)
        self.assertEqual(r['counts']['retry'],1)
        self.assertEqual(r['awaiting_feedback'],'Y')
        self.assertEqual(r['shadow_claims'][0]['signal'],'RESERVED')
        r=order.monitor(q,sequence(points[:5]+[(6,dict(Y=1))]))
        self.assertFalse(r['passed'])
        self.assertEqual(r['faults'][0]['event'],'stale')

    def test_late_stop_does_not_erase_a_prior_failure(self):
        q=dict(definition(),latency_ms=5)
        for t in (4,7,9):
            c=sequence([(0,dict(OK=1)),(2,dict(A=1)),(t,dict(STOP=1))])
            r=order.monitor(q,c)
            self.assertEqual(r['passed'],t<=7)
            if t==9:
                self.assertEqual([(v['t'],v['event'])for v in r['faults']],[(7,'missing')])

    def test_stop_overrides_both_claim_and_start(self):
        q=definition()
        x=[(0,dict(OK=1)),(3,dict(A=1,X=1)),(6,dict(B=1,STOP=1,X=0)),(10,dict(STOP=0))]
        self.assertTrue(order.monitor(q,sequence(x))['passed'])
        self.assertFalse(order.monitor(q,sequence(x+[(11,dict(Y=1))]))['passed'])
        self.assertFalse(order.monitor(q,sequence(x[:2]+[(6,dict(STOP=1))]))['passed'])

    def test_no_vacuous_observation_and_no_tie_break_by_input_name(self):
        q=definition()
        x=sequence([(0,dict(OK=1)),(1,dict(A=1,B=1))])
        self.assertTrue(order.monitor(q,x)['passed'])
        self.assertIsNone(order.evaluate(dict(q,observe=['stop']),dict(scenarios=[x]))[0])
        self.assertIsNone(order.monitor(q,sequence([(0,dict(OK=1))]))['passed'])
        x['trace'][1]['delta']['X']=1
        self.assertFalse(order.monitor(q,x)['passed'])
        self.assertTrue(order.monitor(dict(q,tie='listed'),x)['passed'])
        with self.assertRaises(ValueError):
            q['channels'][0]['done']='X'
            order.validate(q,None)

    def test_deadline_and_completed_motion_are_separate(self):
        points=[(0,dict(OK=1)),(2,dict(A=1)),(5,dict(X=1))]
        self.assertFalse(order.monitor(dict(definition(),latency_ms=2),sequence(points))['passed'])
        self.assertTrue(order.monitor(dict(definition(),latency_ms=3),sequence(points))['passed'])
        self.assertIsNone(order.monitor(definition(),sequence(points[:2]))['passed'])


class TimingEvidence(unittest.TestCase):
    def test_cancelled_window_keeps_cutoff(self):
        model=dict(inputs=dict(START={},STOP={}),logic={'X':dict(behavior='hold',expr='START',
                   reset='STOP',release_ms=50,refs=[])})
        data=dict(scenarios=[sequence([(0,{}),(1,dict(START=1,X=1)),(2,dict(STOP=1,X=0))])])
        w=windows.event_windows(model,data)
        r=w['command_windows'][0]
        self.assertEqual((r['status'],r['ms'],r['cancel']['affected']),('cancelled',1,['STOP']))
        self.assertEqual(w['command_limits'][0]['complete'],0)

    def test_unrelated_failed_checkpoint_is_not_a_lost_response(self):
        z=sequence([(0,{}),(2,dict(X=1)),(7,dict(Y=1)),(12,dict(X=0))])
        z.update(checked=['Y'],passed=False,checks=[dict(t=6,expr='Y',state=dict(Y=False),passed=False)])
        with patch('engine.panel_wired.Compiled',return_value=None),patch.object(windows,'simulate',return_value=z):
            first=windows._test_pair(dict(scenarios={'CASE':{}}),{},dict(receivers=[],contacts=[],actions=[]),
                                    dict(id='CASE',passed=True),'X','Y',10,5,[2])
        self.assertTrue(first['responded'])
        self.assertFalse(first['accepted'])
        self.assertEqual(first['transitions'][0]['t'],7)
        opts=[dict(basis=k,samples=[first])for k in ('device_only','separate_edges')]
        data={'timing_couplings':[dict(source='X',sink='Y',trials=opts)]}
        seen=times.discrepancies({},data)
        self.assertEqual(len(seen),1)
        self.assertEqual(len(seen[0]['profiles']),2)

    def test_distinct_held_interval_and_power_gap(self):
        q=dict(output='Q',cases=['CASE'])
        changes=[[2,1,1,1,0,1,1,1,1,'pickup'],[4,2,1,0,0,1,1,1,1,None],[9,3,1,0,1,0,0,0,0,'cancel']]
        d={'memory_episodes':[dict(signal='Q',case='CASE',group='scenario',failed=0,changes=changes)]}
        result,details=life.evaluate_cycle(q,d)
        self.assertTrue(result)
        self.assertEqual(details['cycles'][0]['held_ms'],5)
        self.assertFalse(life.evaluate_cycle(dict(q,hold_ms=6),d)[0])
        changes[2][-1]='loss'
        self.assertIsNone(life.evaluate_cycle(q,d)[0])
        device=dict(interface=dict(power_off_ms=100,ready_ms=4))
        s=sequence([(0,dict(V=1)),(5,dict(V=0)),(14,dict(V=1)),(32,dict(V=0)),(140,dict(V=1))])
        r=life.restorations(dict(cell_plan=[dict(signal='Q',supply='V',device=device)],
             scenarios=[s],timer_inputs=[dict(signal='Q',case='CASE',begin=142)]))
        self.assertEqual([x['observed_ms']for x in r],[9,108])
        self.assertFalse(r[0]['reset_interval_ok'])
        self.assertIsNone(r[0]['next_set'])
        self.assertTrue(r[1]['reset_interval_ok'])
        self.assertFalse(r[1]['ready_interval_ok'])
        self.assertIsNone(r[1]['actual_reset'])

    def test_initial_and_unpowered_contacts_do_not_prove_motion(self):
        m=dict(inputs={'CONTACT':dict(observe='closed',sensing='BUS',feedback_supply='V')})
        action=dict(sender='CMD',receiver='BUS',role='close')
        first=sequence([(0,dict(CONTACT=1)),(1,dict(CMD=1)),(2,dict(CMD=0,CONTACT=0)),
                         (4,dict(CMD=1)),(6,dict(CONTACT=1))])
        r=times.relationships(m,dict(scenarios=[first],actions=[action]))[0]
        self.assertEqual(r['sample_count'],0)
        self.assertEqual(r['totals'],dict(preexisting=1,unpowered=1))
