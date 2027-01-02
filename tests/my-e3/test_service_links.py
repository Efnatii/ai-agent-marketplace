from unittest import TestCase
import test_mcp
from engine.panel_service_links import measure
from engine.panel_reset_selector import inputs_eligible


class Links(TestCase):
    def setUp(self):
        self.case=dict(id='X',field=True,end=40,winding_trace=[],armatures=dict(tracked=[],events=[]),
            trace=[dict(t=0,delta={'A':0,'B':1,'V':1,'Y':1}),dict(t=16,delta={'A':1,'Y':0})])
        self.data=dict(joins=[dict(source='A',sink='Y',local_influence=True,context=['B'],
            coherent=dict(result='sat'))],service_motion=dict(cases=[self.case]),
            circuits=[dict(signal='Y',behavior='comb',proof=True,closed_supply=True,back='N',source='L',
                           request='Z',supply='V',branches={'SET':['a','b']})],
            wire_contacts=[dict(id='a',drive='A',left='L',right='J',owner='S',kind='nc',pins=['1','2']),
                           dict(id='b',drive='B',left='J',right='Z',owner='P',kind='no',pins=['3','4'])])

    def test_direct_witness(self):
        self.assertEqual(measure(self.data)['rows'][0]['circuit']['poles'][0]['pins'],['1','2'])
        self.case['trace'][1]['delta']['B']=0
        self.assertFalse(measure(self.data)['rows'])

    def test_missing_or_unpowered(self):
        self.case['trace'][1]['delta']['V']=0
        self.assertFalse(measure(self.data)['rows'])
        self.case['trace'][1]['delta']['V']=1
        self.data['wire_contacts'][0]['pins']=[]
        self.assertFalse(measure(self.data)['rows'])

    def test_resource_is_not_a_free_contact(self):
        m=dict(settings=dict(controls={'A':{'policy':'direct'}}),inputs={'X':{'contact_resource':'A'}})
        self.assertFalse(inputs_eligible(m,{'A'},set(),True))
        self.assertFalse(inputs_eligible(m,{'X'},set(),False))
        self.assertTrue(inputs_eligible(m,{'X'},set(),True))
        self.assertFalse(inputs_eligible(m,{'X'},{'X'},True))
