"""Nominal implication coverage cannot certify unobserved behaviour."""
from unittest import TestCase
import test_mcp
from engine.panel_service_conditions import observe
from engine.panel_operating import applies


class Scope(TestCase):
    def test_empty_antecedent_is_not_a_pass(self):
        rule=dict(title='Пуск',given='START',must='ENABLE',refs=['X'])
        model=dict(properties={'ALLOW':rule, 'REST':dict(rule,mode='steady'),
                'ZERO':dict(rule,given='~START',must='~ENABLE')})
        d=dict(frame_signals=['START','ENABLE'],
               scenarios=[dict(id='A',duration=10,trace=[dict(t=0,delta={})])])
        e=observe(model,d)
        self.assertEqual([r['status'] for r in e['rows']],['absent','outside','met'])
        self.assertFalse(e['summary']['universal'])
        self.assertFalse(applies({'kind':'property'},model))

    def test_witness_at_actual_event_and_no_state_leak(self):
        q=dict(title='Пуск',given='START',must='ENABLE',refs=['X'])
        model=dict(properties={'ALLOW':q,'SENSE':dict(q,must='POWER')})
        d=dict(frame_signals=['START','ENABLE'],
            scenarios=[dict(id='A',duration=10,trace=[dict(t=0,delta={'START':1}),dict(t=3,delta={'ENABLE':1})]),
                       dict(id='B',duration=10,trace=[dict(t=0,delta={})])])
        e=observe(model,d)
        self.assertEqual([r['status'] for r in e['rows']],['mismatch','unresolved'])
        self.assertEqual((e['summary']['evaluated'],e['summary']['failures']),(2,1))
        self.assertEqual(e['rows'][0]['events'][0],dict(case='A',t=0,met=False,witness={'START':1,'ENABLE':0}))
