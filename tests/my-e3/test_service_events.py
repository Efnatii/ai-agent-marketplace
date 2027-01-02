from unittest import TestCase
import test_mcp
from engine.panel_service_events import recipients,stable,spans


class ServiceEvents(TestCase):
    def setUp(self):
        self.trace=[dict(t=0,delta={'U':1}),dict(t=9,delta={'A':1}),dict(t=23,delta={'ON':1,'K':1})]
        self.record=dict(period='P',start=0,until=9,duration=9,next_input=23,levels={'A':False})
        self.case=dict(trace=self.trace,commands=[dict(available=True,rule='K',button='ON',t=23,from_ms=11)])

    def test_waiting_for_receiver(self):
        self.assertIn('A',recipients(self.record,self.case,[],{'A':['K']}))
        self.assertFalse(recipients(self.record,self.case,[],{'A':['B']}))
        self.case['commands'][0]['available']=False
        self.assertFalse(recipients(self.record,self.case,[],{'A':['K']}))

    def test_short_pulse_does_not_count(self):
        self.assertTrue(stable(self.trace,'U & A',9,23))
        self.trace.insert(2,dict(t=10,delta={'A':0}))
        self.assertFalse(stable(self.trace,'U & A',9,23))

    def test_standalone_is_not_a_powered_trial(self):
        standalone=dict(**self.case,id='V',field=False,missed=[{}])
        events,_,archived=spans(dict(service_motion=dict(cases=[standalone])))
        self.assertEqual(events,[])
        self.assertEqual(archived[0]['missed'],1)
        self.assertFalse(archived[0]['physical_evidence'])
