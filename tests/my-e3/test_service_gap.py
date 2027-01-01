from unittest import TestCase

import test_mcp
from engine.panel_service_gap import compare,overlap


class VoltageComparison(TestCase):
    def sample(self,at,held=False):
        on=dict(start=7,end=27,width=20,pending=held)
        control=dict(start=3,end=22,width=19,pending=False)
        path=dict(source=dict(at=51),end=110,
                  signal_trace=[dict(t=0,delta={'U':1}),dict(t=51,delta={'U':0}),
                                dict(t=51+at,delta={'U':1})])
        data=dict(frame_signals=['U','F'],
                  service_release=[dict(signal='U',duty='Q',same_supply=True)],
                  wire_contacts=[dict(id='c1',owner='R',kind='nc',output='U',drive='F')])
        item=dict(duty='Q',signal='F',events=dict(output=dict(open=[on]),
                  command=dict(open=[control])),flags=[],output='P')
        model=dict(properties={'t':dict(given='X | F',must='~G & ~U'),
                               'x':dict(given='X & F',must='~U')})
        return compare(model,data,path,item)

    def test_command_ends_before_contact(self):
        v=self.sample(24)
        self.assertFalse(v['command_overlap'])
        self.assertEqual((v['properties'],v['state'],v['simultaneous_ms']),(['t'],'overlap',3))
        self.assertNotEqual(v['port_owner'],v['related_contacts'][0]['owner'])

    def test_same_sample_is_not_time_margin(self):
        v=self.sample(27)
        self.assertEqual((v['state'],v['simultaneous_ms']),('coincident',0))
        self.assertFalse(v['margin_verified'])
        self.assertFalse(self.sample(38)['approval'])
        self.assertIsNone(self.sample(38,True)['simultaneous_ms'])

    def test_repeated_command(self):
        spans=[dict(start=-1,end=15),dict(start=33,end=40)]
        enabled=[dict(start=-5,end=0),dict(start=15,end=35)]
        self.assertEqual(overlap(spans,enabled),[dict(start=33,end=35,ms=2)])
