from unittest import TestCase
import test_mcp
from engine import formula as F
from engine.panel_service_delivery import evaluate,literals,episodes,branch_value
from engine.panel_service_cycle import audit
from engine.panel_release_motion import catalogue


class Delivery(TestCase):
    def test_inline_path_is_not_a_lamp_and_another_path_can_feed_it(self):
        probe=dict(rail='R',paths=[dict(owner='D',closes_on=False)],response=[])
        load=dict(periods=[dict(period='V',start=2,until=5,conducting=True)])
        for t,rail,lever,want in [(0,0,0,True),(1,1,0,True),(2,1,0,True),(3,1,1,False),(4,0,1,False)]:
            self.assertIs(branch_value(probe,{'R':rail},{'D':lever},load,'V',t),want)
        self.assertEqual([x['status'] for x in probe['response']],
                         ['unpowered','lost','received','other_branch','backfeed'])
        self.assertIsNone(branch_value(probe,{}, {},load,'V',8))

    def test_pin_levels_do_not_prove_a_remote_response(self):
        probe={'B':dict(kind='contact',status=None,continuity=True,points=['s','t'],
                        destinations=[],issues=['recipient'])}
        desired={'B':True}
        frames=[(0,1,dict(B=False)),(1,3,dict(B=True))]
        result=evaluate(frames,desired,probe)
        self.assertTrue(result['terminal'])
        self.assertEqual(result['terminal_at'],1)
        self.assertIsNone(result['held'])
        self.assertIsNone(result['arrived'])
        self.assertFalse(evaluate(frames+[(3,4,dict(B=False))],desired,probe)['terminal'])
        probe['B']['points'][1]='s'
        self.assertIsNone(evaluate(frames,desired,probe)['terminal'])

    def test_zero_is_one_recipient_and_loss_before_end_is_reported(self):
        requirement=literals(F.parse('~A & B'))
        self.assertEqual(requirement,{'A':False,'B':True})
        self.assertIsNone(literals(F.parse('A | B')))
        points=list(episodes([(0,3,True,{'A':False,'B':False}),
                     (3,4,True,{'A':False,'B':True}),
                     (4,7,True,{'A':True,'B':True}),
                     (7,10,True,{'A':False,'B':True}),(10,14,False,{})]))
        probes={k:dict(status=True) for k in ('A','B')}
        result=evaluate(points[0],requirement,probes)
        self.assertFalse(result['held'])
        self.assertEqual(result['signals'][0]['lost'],4)
        self.assertEqual(result['signals'][1]['first'],3)
        probes['B']['status']=None
        self.assertIsNone(evaluate(points[0][1:2],requirement,probes)['held'])

    def test_replay_prefix_must_match_and_last_joint_run_matters(self):
        t=[dict(t=0,delta={'ERR':1}),dict(t=10,delta={'ERR':0,'OK':1}),
           dict(t=15,delta={'OK':0}),dict(t=19,delta={'OK':1})]
        joined=dict(ideal_trace=t,signal_trace=t,source=dict(at=20),winding_trace=[],armatures=dict(events=[]))
        load=dict(config=dict(run_hash='q',permits=['OK']),assumptions=[],duration=20,started_at=10,
                trace=t,delayed_trace=t,windings=[],armatures=dict(events=[]),inputs_seen={},
                delayed_hash='x',summary=dict(matched=True))
        m=dict(logic={'ERR':dict(role='alarm')})
        reply=audit(m,{'service_load':load},joined)
        self.assertEqual(reply['positive_observation_ms'],1)
        self.assertEqual(reply['alarms_before'],['ERR'])
        stimulus=dict(joined['source'])
        other=audit(m,{'service_load':dict(load,delayed_hash='alternate')},joined)
        self.assertEqual(stimulus,joined['source'])
        self.assertNotEqual(reply['response_hash'],other['response_hash'])
        audit(m,{'service_load':dict(load,inputs_seen={'ONLINE':1})},joined)
        self.assertNotEqual(stimulus,joined['source'])
        joined['signal_trace']=t[:-1]
        with self.assertRaises(ValueError):audit(m,{'service_load':load},joined)

    def test_three_groups_and_a_release_use_distinct_slots(self):
        inputs={k:dict(sensing='D',observe='closed',contact_resource=k) for k in 'LR'}
        m=dict(inputs=inputs,resources={'B':dict(article='356362'),'L':dict(article='357155'),
                                     'R':dict(article='357149'),'T':dict(article='357153')})
        def profile():
            return catalogue(m,dict(id='D',breaker_resource='B'),
                      dict(domain='AC220IT',strategy='undervoltage_hold'))[0]
        self.assertTrue(profile()['fits_declared_aux'])
        inputs['T']=dict(sensing='D',observe='open',contact_resource='T')
        self.assertFalse(profile()['fits_declared_aux'])
