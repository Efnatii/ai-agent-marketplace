"""Only genuine comparable histories are evidence for a timed connection."""
from copy import deepcopy
import unittest
import test_mcp
from engine.panel_histories import compare


def trial():
    signal={'behavior':'hold','expr':'S','reset':'TRIP','supply':'P'}
    m={'logic':{'Y':signal},'scenarios':{'A':{},'B':{}}}
    run=dict(id='A',passed=True,duration=15,equivalents=True,
             trace=[dict(t=0,delta={'P':1}),dict(t=2,delta={'S':1}),dict(t=7,delta={'Y':1})])
    other=dict(id='B',passed=True,duration=15,equivalents=True,
               trace=[dict(t=0,delta={'P':1})])
    row=dict(source='S',sink='Y',context=['P','TRIP'],status='history',
             local_influence=True,requires_history=True,demonstrated=False)
    return m,dict(joins=[row],scenarios=[run,other])


class HistoryTests(unittest.TestCase):
    def test_reset_is_an_input_in_its_own_right(self):
        m,d=trial()
        d['joins'][0].update(source='TRIP',context=['P','S'])
        for run in d['scenarios']:
            run['trace']=[dict(t=0,delta={'P':1}),dict(t=2,delta={'S':1,'Y':1})]
        d['scenarios'][1]['trace'].append(dict(t=7,delta={'TRIP':1,'Y':0}))
        self.assertEqual(compare(m,d),1)

    def test_reset_may_not_be_omitted_from_context(self):
        m,d=trial()
        d['joins'][0]['context']=['P']
        self.assertEqual(compare(m,d),0)

    def test_exact_context(self):
        m,d=trial()
        self.assertEqual(compare(m,d),1)
        q=d['joins'][0]['history_pair']
        self.assertEqual([q['left']['case'],q['right']['case'],q['source_at'],q['observed_at']],['A','B',2,7])
        self.assertEqual(q['left']['source_edges'],[2])
        self.assertEqual(q['right']['result_edges'],[])
        self.assertEqual(compare(m,d),0)

    def test_same_level_hides_disturbance(self):
        for k in ('P','TRIP'):
            m,d=trial()
            d['scenarios'][1]['trace'].extend([dict(t=1,delta={k:int(k=='TRIP')}),
                                               dict(t=6,delta={k:int(k=='P')})])
            self.assertEqual(compare(m,d),0)

    def test_no_inferred_cause(self):
        for key,value in [('passed',False),('uncertain',['x']),('equivalents',False),
                          ('duration',6),('plant_events',[{'t':0}])]:
            m,d=trial()
            d['scenarios'][1][key]=value
            self.assertEqual(compare(m,d),0)
        m,d=trial()
        d['scenarios'][1]['trace'].append(deepcopy(d['scenarios'][0]['trace'][1]))
        self.assertEqual(compare(m,d),0)
        m,d=trial()
        d['joins'][0]['context'].remove('P')
        self.assertEqual(compare(m,d),0)

    def test_late_divergence_does_not_invalidate_prefix(self):
        m,d=trial()
        d['scenarios'][1]['trace'].append(dict(t=8,delta={'TRIP':1}))
        self.assertEqual(compare(m,d),1)
