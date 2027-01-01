"""Current headroom per conductor and distinct calculated versus installed interfaces."""
from unittest import TestCase
from unittest.mock import patch
import test_mcp
from test_synthesis_data_cut import small
from engine.panel_service_load import envelope,line_deltas,observe
from engine.panel_ingress import propose


class RatedLoad(TestCase):
    def test_compares_identical_conditions_and_observes_the_neutral(self):
        meta=dict(refs=['A','B'],limits=[16,12],neutral=[8,12])
        def point(out,request,phase,neutral):
            return dict(phases=[[phase,2,3,neutral],[1,2,3,1]],peak=[max(phase,3,neutral),3],
                allowed=True,unit=request,profile='normal',family='paired',mode=out,passed=True)
        d=dict(electric_meta=meta,electrical=[point('a',0,4,1),point('b',0,11,1),
                                           point('b',1,12,4),point('a',1,6,7)])
        v=envelope(d)
        self.assertEqual((v[1]['count'],v[1]['worst']['pole'],v[1]['worst']['margin']),(2,'N',1))
        diff=line_deltas(d)
        self.assertEqual((diff[1]['peak'],diff[1]['delta'],diff[1]['climate']),(12,6,'a'))
        self.assertFalse(diff[-1]['affected'])

    def test_preexisting_permission_is_distinct_from_response(self):
        events=[dict(t=0,delta={'B':1}),dict(t=8,delta={'A':1})]
        x,y=observe(events,['A','B'],5,12)
        self.assertTrue(x['single'])
        self.assertFalse(y['single'])
        self.assertEqual(x['edges'],[dict(ms=3,level=1)])

    def test_data_representation_does_not_add_stimuli_or_accept_registers(self):
        m,d=small()
        m['operating_scope']=dict(profile='nominal')
        with patch('engine.panel_freshness.adversaries',side_effect=AssertionError('outside scope')):
            item=propose(m,d)
        self.assertEqual(item['tests']['different'],0)
        self.assertEqual(item['tests']['samples'],5)
        self.assertFalse(item['tests']['injected'])
        self.assertTrue(all(not r['loss'] for r in item['circuits']))
        self.assertTrue(all(r['address'] is None for r in item['sources']))
        self.assertFalse(item['approval'])
