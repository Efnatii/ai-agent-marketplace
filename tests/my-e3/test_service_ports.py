from unittest import TestCase
from copy import deepcopy

import test_mcp
from engine.panel_service_ports import projection


def sample():
    ports=[dict(id='C',direction='in'),dict(id='E',direction='outside',owner='outside')]
    point=dict(signal='A',role='signal',normal='low',mapped=True,missing=['on_break'],meaning='Ready')
    case=dict(id='start',field=True,trace=[dict(t=0,delta={'B':1})])
    check=dict(id='cx',kind='port_profile',ref='src',result=dict(interface='C',origin='field',
        carrier='level',sink='panel',points=[point]))
    return dict(external=ports,contract_results=[check],scenarios=[dict(id='start',trace=[])],
                service_motion=dict(cases=[case]),frame_signals=['A','B'],
                service_effects=dict(periods=[dict(id='start',duration=12)]))


class Observation(TestCase):
    def test_initial_sparse_low_is_local_to_the_named_signal(self):
        d=sample()
        before=deepcopy(d)
        q=projection(d)
        self.assertEqual(d,before)
        self.assertEqual(q['summary']['normal_seen'],['cx'])
        self.assertEqual(q['summary']['unprofiled'],0)
        self.assertEqual(q['external_only'][0]['id'],'E')
        self.assertFalse(q['rows'][0]['confirmed'])
        self.assertFalse(q['summary']['approval'])
        self.assertEqual(q['rows'][0]['outside'],['on_break'])
        d['frame_signals'].remove('A')
        self.assertIsNone(projection(d)['rows'][0]['constant_normal'])
    def test_equal_end_is_not_a_stable_signal(self):
        d=sample()
        case=d['service_motion']['cases'][0]
        case['trace'].extend([dict(t=1,delta={'A':1}),dict(t=8,delta={'A':0})])
        q=projection(d)
        self.assertEqual(q['summary']['only_outside'],['cx'])
        self.assertEqual(q['rows'][0]['changes'],2)
        self.assertFalse(q['rows'][0]['constant_normal'])
        self.assertEqual(q['summary']['normal_seen'],[])
        case['field']=False
        self.assertEqual(projection(d)['summary']['observed'],0)
    def test_unknown_and_external_remain_separate(self):
        d=sample()
        point=d['contract_results'][0]['result']['points'][0]
        point['missing'].append('address')
        self.assertEqual(projection(d)['summary']['only_outside'],[])
        point.update(role='passive')
        self.assertEqual(projection(d)['summary']['observed'],0)
        point.update(role='signal',normal='hold')
        self.assertIsNone(projection(d)['rows'][0]['expected'])
