from unittest import TestCase
import test_mcp
from engine.panel_service_messages import readout,sensor


class PublishedData(TestCase):
    def setUp(self):
        self.m=dict(duties={'LOAD':dict(tag='K')},inputs=dict(
             A=dict(sensing='LOAD',observe='closed'),B=dict(sensing='LOAD',observe='open')),
             logic=dict(P=dict(expr='A & ~B')))
        self.code=['&',['no','ON'],['no','P']]
        self.mapping={'SHOW':dict(program=self.code,supply='ON',refs=['D'],
             ports=[dict(id='STREAM',bus='modbus_rtu',owner='Recorder')])}

    def check(self,value,obs):
        vec=dict(ON=True,P=value,SHOW=value,QUALITY=True)
        return readout(vec,dict(A=obs),dict(signal='QUALITY'),self.mapping,self.m)[0]

    def test_measured_low_does_not_claim_a_received_zero(self):
        q=self.check(False,False)
        self.assertTrue(q['matched'])
        self.assertFalse(q['computed'])
        self.assertIsNone(q['received'])
        self.assertEqual(q['transport'],'register_missing')
        self.assertEqual(q['sensor'],'A')
        self.assertEqual(q['device'],'K')

    def test_only_one_unambiguous_feedback_can_confirm_a_packet(self):
        self.assertFalse(self.check(True,False)['matched'])
        self.assertIsNone(self.check(True,None)['matched'])
        self.assertIsNone(sensor(self.m,['&',['no','A'],['no','B']]))
        self.assertIsNone(sensor(self.m,['|',['no','A'],['no','B']]))
