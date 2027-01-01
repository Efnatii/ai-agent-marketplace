"""A search operator can reinforce a proven invariant, never write a net."""
from copy import deepcopy
from unittest import TestCase

import test_mcp
from engine.panel_holdoff import pairs
from engine.panel_campaign import prepare
from engine.panel_examples import read
from engine.panel_rules import policy


def simple():
    trip=dict(role='trip',expr='STOP & KEY',refs=['R'],target='D',supply='P')
    run=dict(role='permit',expr='ENABLE & ~STOP',refs=['R'],target='D',supply='Q')
    request=dict(given='CUT | STOP',must='~RUN & ~START',refs=['R'])
    return dict(inputs=['KEY','STOP','ENABLE','P','Q','START'],order=['CUT','RUN'],
                logic=dict(CUT=trip,RUN=run),properties=dict(EXCLUDE=request))


class Interlock(TestCase):
    def test_only_selects_a_static_consequence(self):
        d=simple()
        self.assertEqual(list(pairs(d,['EXCLUDE'])),[('EXCLUDE','CUT','RUN')])
        for change in (dict(target='other'),dict(expr='ENABLE'),dict(expr='STOP & ~STOP'),
                       dict(behavior='hold'),dict(refs=['S'])):
            m=deepcopy(d)
            m['logic']['RUN'].update(change)
            with self.assertRaises(ValueError):list(pairs(m,['EXCLUDE']))
        d['properties']['EXCLUDE']['must']='~RUN | ~START'
        with self.assertRaises(ValueError):list(pairs(d,['EXCLUDE']))

    def test_only_adds_search_methods(self):
        data=read('pumps')
        root=dict(profile='mixed-panel/1',kind='assembly',registry=data['register'],register=None,
                  parents=[],embedded=True,modules=data['compose']['modules'],settings=policy(data['compose']['settings']))
        old=deepcopy(root)
        trial=dict(id='PART',title='Groups',add_passes=['partition'])
        item=prepare(root,trial)
        self.assertEqual(root,old)
        self.assertEqual(item['modules'],root['modules'])
        self.assertIn('partition',item['settings']['synthesis']['technology'])
        for value in (dict(settings={}),dict(logic={}),dict(add_passes=['unknown']),dict(add_passes=[])):
            with self.assertRaises(ValueError):prepare(root,{**trial,**value})
        with self.assertRaises(ValueError):prepare(item,trial)
