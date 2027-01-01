from unittest import TestCase

import test_mcp
from engine.panel_service_implications import evaluate


class Timing(TestCase):
    def sample(self,final):
        periods=[dict(id='n',kind='plant',duration=30)]
        trace=[dict(t=0,delta={}),dict(t=8,delta={'X':1,'Y':1})]
        events=[dict(t=0,delta={}),dict(t=8,delta={'X':1}),dict(t=10,delta={'Z':1})]
        if final:events.append(dict(t=15,delta=final))
        data=dict(service_effects=dict(periods=periods),frame_signals=['X','Y','Z'],
                  service_motion=dict(cases=[dict(id='n',field=True,trace=events)]),
                  scenarios=[dict(id='n',trace=trace)])
        m=dict(properties={s:dict(title=s,given='X',must='Y',refs=['r']) for s in ('first','second')})
        return evaluate(m,data)

    def test_identical_unmet_literal_is_one_interval(self):
        p=self.sample({'Y':1})
        s=p['summary']
        self.assertEqual((s['reference']['met'],s['actual']['mismatch'],s['intervals']),(2,2,1))
        self.assertEqual(s['actual']['failures'],4)
        self.assertEqual(p['intervals'][0]['duration'],7)
        self.assertEqual(p['intervals'][0]['levels'],{'Y':0})
        self.assertEqual(p['intervals'][0]['end'],'met')
        self.assertFalse(s['approval'])

    def test_end_of_trigger_does_not_discharge_the_obligation(self):
        self.assertEqual(self.sample({'X':0})['intervals'][0]['end'],'released')
        pending=self.sample({})
        self.assertEqual(pending['summary']['open'],1)
        self.assertIsNone(pending['intervals'][0]['duration'])
        self.assertEqual(pending['intervals'][0]['end'],'pending')
