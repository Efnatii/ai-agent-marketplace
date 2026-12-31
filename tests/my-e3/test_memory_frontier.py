from pathlib import Path
from copy import deepcopy
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_campaign import prepare
from engine.panel_memory_trial import assess, finish
from engine.panel_rules import join
from engine.panel_sequence import Runtime


def task():
    return dict(kind='assembly',registry=dict(records=[dict(id='R')],criteria=[]),settings={},
        modules=[dict(id='LAB',title='Стенд',applies=['R'],
          inputs={k:dict(title=k,kind='button',refs=['R'],default=False) for k in ('START','STOP','ENABLE')},
          logic={'LOCK':dict(title='Занято',role='state',domain='DC24',behavior='hold',critical=False,refs=['R'],
                      expr='START',reset='STOP',required='ENABLE'),
                 'LAMP':dict(title='Индикация',role='state',domain='DC24',behavior='comb',refs=['R'],expr='LOCK')},
          scenarios=[dict(id='RUN',title='Нажали и отпустили',refs=['R'],
             steps=[dict(t=0,set={'ENABLE':True}),dict(t=1,set={'START':True}),
                    dict(t=3,set={'START':False}),dict(t=8,set={'STOP':True})],
             expect=[dict(t=1,until=7,expr='LAMP')])])])


def trial():
    return dict(id='LESS',title='Непосредственный пуск',recompute=dict(LOCK=dict(expr='START',refs=['R'])))


def events(it):
    m=join(it)
    clock=Runtime(m,dict(contacts=[],receivers=[]),False)
    rows=[]
    for step in m['scenarios']['RUN']['steps']:
        delta=clock.sample(step['t'],step['set'])
        rows.append(dict(t=step['t'],delta=delta))
    return dict(scenarios=[dict(id='RUN',duration=8,equivalents=True,checks=[dict(t=1,expr='LAMP',passed=True)],trace=rows)])


class Memory(unittest.TestCase):
    def test_explicit_cancellation_and_no_edit(self):
        old=task()
        saved=deepcopy(old)
        new=prepare(old,trial())
        self.assertEqual(old,saved)
        state=join(new)['logic']['LOCK']
        self.assertNotIn('reset',state)
        self.assertEqual(state['required'],'ENABLE')
        clock=Runtime(join(new),dict(contacts=[],receivers=[]),False)
        for t,(event,expected) in enumerate([({'START':True},0),({'ENABLE':True},1),({'STOP':True},0)]):
            clock.sample(t,event)
            self.assertEqual(clock.context['LAMP'],bool(expected))

    def test_held_observation_lost_between_user_samples(self):
        it=task()
        result=assess(it,prepare(it,trial()),events(it),trial()['recompute'])
        self.assertEqual((result['lost'],result['examples'][0]['t']),(1,3))
        self.assertEqual(result['memory']['divergent']['receiver'],['RUN'])
        self.assertEqual(result['memory']['events']['cancel_edges'],1)
        self.assertIsNone(result['memory']['physical_saving'])

    def test_incomplete_or_unreplayed_basis_never_a_match(self):
        it=task()
        prior=events(it)
        prior['scenarios'][0]['trace'][0]['delta']={}
        full=assess(it,prepare(it,trial()),prior,trial()['recompute'])
        self.assertEqual(full['memory']['exclusions'],{'replay_differs':1})
        self.assertEqual(full['checked'],0)

    def test_protect_safety_and_locked_programs(self):
        for extra in ({'critical':True},{'critical':None},{'release_ms':3},{'role':'trip'},{'admit':'ENABLE'}):
            it=task()
            it['modules'][0]['logic']['LOCK'].update(extra)
            with self.assertRaises(ValueError):prepare(it,trial())
        for patch in (dict(settings={'seed':12}),dict(recompute={'LOCK':dict(expr='START',refs=['T'])}),
                      dict(recompute={'LOCK':dict(expr='LAMP',refs=['R'])}),dict(recompute={})):
            with self.assertRaises(ValueError):prepare(task(),{**trial(),**patch})

    def test_diagnostic_stays_unavailable_for_adoption(self):
        row=dict(eligible=True,blocked_by=[],screen={'memory':{}},new=[],recovered=[],lost={},unobserved=[],
                 changed_test=[],wiring_changed=True,physical_delta=dict(cases=-1))
        finish(row)
        self.assertFalse(row['eligible'])
        self.assertEqual(row['blocked_by'],['diagnostic_memory'])
        self.assertEqual(row['screen']['memory']['full_trial']['physical_delta']['cases'],-1)
