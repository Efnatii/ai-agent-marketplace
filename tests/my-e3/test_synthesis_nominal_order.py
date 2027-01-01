"""Observe sparse signals on the whole selected run, including levels set before the timestamp."""
from unittest import TestCase
import test_mcp
from engine.panel_service_order import spans,measure
from engine.panel_service_actuators import intervals


class Nominal(TestCase):
    def test_sequence_and_inherited_level(self):
        trace=[dict(t=10,delta={'A':1}),dict(t=13,delta={'P':1}),dict(t=25,delta={'P':0}),
               dict(t=35,delta={'A':0})]
        self.assertEqual(spans(trace,'A',20,60),[dict(start=-10,end=15,width=25,pending=False)])
        self.assertEqual(intervals(trace,'A','P',60),[dict(start=13,end=25,ms=12,pending=False,initial=False)])

    def test_different_clock_domains_and_pins(self):
        src=dict(at=100,width=50,button='KEY')
        case=dict(expect=[dict(t=100,until=149,expr='OFF & ~ON')],duration=200)
        edge=lambda a,b:[dict(t=a,delta={'OFF':1}),dict(t=b,delta={'OFF':0})]
        face=dict(duty='M',commands={'open':'OFF','close':'ON'},routed=True)
        timed=dict(trace=edge(106,152),pole_events=dict(terminal_trace=edge(111,155)))
        pos=[dict(duty='M',action='OFF',from_button=11,status='already')]
        row=measure(case,src,dict(trace=edge(100,150)),timed,{'OFF':'A','ON':'B'},[face],pos)[0]
        self.assertTrue(row['matched'])
        self.assertEqual([row[x] for x in ('issue_ms','arrival_ms','release_ms','pulse_ms')],[6,11,55,44])
        self.assertFalse(row['arbitration_tested'])
        self.assertIsNone(row['result_ms'])
        self.assertEqual(measure(dict(case,expect=[dict(t=100,until=149,expr='OFF | ON')]),
                                   src,dict(trace=[]),timed,{},[face],pos),[])
