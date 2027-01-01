from unittest import TestCase
from copy import deepcopy
import test_mcp
from engine.panel_pairsearch import lattice,prediction
from engine.panel_examples import read
from engine.panel_rules import policy
from engine.panel_solve import solve


class GuardPair(TestCase):
    def test_reference_is_identical_in_its_row(self):
        names=list('ABCD')
        full,allowed,flip,spread=lattice(names)
        for i,k in enumerate(names):
            for j,u in enumerate(names):
                at=i*5+j+1
                self.assertEqual(bool(allowed&(1<<at)),i!=j)
                for v in names:
                    self.assertEqual(bool((flip[v]>>at)&1),(v==k) != (v==u))
                    self.assertEqual(bool((spread(flip[v])>>at)&1),v==k)

    def test_configured_conditioned_replay(self):
        d=read('staircase')
        control=d['compose']['modules'][1]
        control['logic']['UNLIKE']['expr']='LOW & HIGH'
        control['scenarios']=[dict(id='DARK',title='S',refs=['TASK'],
            steps=[dict(t=0,set={'AUX_DC':True}),dict(t=4,set={'LOW':False,'HIGH':False})],
            expect=[dict(t=0,expr='~LIGHT',until=15)])]
        old=deepcopy(control)
        source=dict(profile='mixed-panel/1',kind='assembly',registry=d['register'],register=None,
                    parents=[],embedded=True,modules=d['compose']['modules'],
                    settings=policy(dict(synthesis={'reach_budget':12})))
        _,_,data=solve(source)
        self.assertEqual(old,control)
        self.assertTrue(data['scenarios'][0]['passed'])
        found=[j for j in data['joins']if j.get('conditioned')]
        self.assertEqual({j['source']for j in found if j['sink']=='UNLIKE'},{'LOW','HIGH'})
        for j in found:
            w=j['conditioned']
            self.assertNotEqual(w['guard'],w['input'])
            self.assertTrue(all(w['state'][k][0]==w['state'][k][1] for k in j['context']))
            self.assertNotEqual(*w['state'][j['sink']])
        self.assertLessEqual(len(data['paired_stimuli'])*2+len(data['stimulus_tests']),12)

    def test_mutually_exclusive_states_cannot_be_a_context(self):
        m=dict(logic={'Y':dict(expr='A & B')},order=['Y'])
        plan=prediction(m,{1:('A','Y',('B',))},['A','B'],[('SW','A','B')])
        off={'A':0,'B':0,'Y':0}
        self.assertFalse(plan(off,off,False))
