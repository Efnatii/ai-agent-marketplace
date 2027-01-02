from unittest import TestCase
import test_mcp
from engine.panel_service_static import analyse


class StaticRequirements(TestCase):
    def test_free_memory_and_missing_stimulus(self):
        trace=[dict(t=0,delta={'S':1,'X':1})]
        def requirement(key,given,must,hits=1):
            return dict(id=key,given=given,must=must,refs=['src'],
                        reference=dict(status='met' if hits else 'inactive',observations=hits),
                        actual=dict(status='mismatch'))
        checks=[requirement('comb','X','Y'),requirement('memory','X','P'),
                requirement('silent','~X','Y',0),requirement('latent','P','Y',0),
                requirement('contradiction','~X','P')]
        data=dict(frame_signals=['S','X','Y','P'],scenarios=[dict(id='p',trace=trace)],
            logic={'Y':dict(expr='X',supply='S'),'P':dict(expr='X',behavior='hold',supply='S')},
            transfer_proof=dict(rows=[dict(signal='Y',closed=True),dict(signal='P',closed=True)]),
            service_motion=dict(cases=[dict(id='p',field=True,trace=trace)]),
            service_implications=dict(rows=checks))
        proof=analyse(data)
        self.assertEqual([r['status'] for r in proof['rows']],
            ['entails','needs_sequence','inactive','unobserved','replay_conflict'])
        self.assertEqual(proof['summary']['with_mapping'],1)
        self.assertFalse(proof['summary']['approval'])
        self.assertEqual(proof['rows'][0]['delayed'],'mismatch')
        data['transfer_proof']['rows'][0]['closed']=False
        self.assertEqual(analyse(data)['summary']['with_mapping'],0)
        data['service_motion']['cases'][0]['field']=False
        self.assertIsNone(analyse(data))
