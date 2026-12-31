"""Causal diagnosis on real data paths, using synthetic public fixtures only."""
from types import SimpleNamespace
import pickle
import unittest

import test_projects
from test_integrated import p0,blocks
from engine import api,panel,panel_project,panel_delta,storage as st
from engine import panel_clock as clock,panel_records as records,panel_release as release
from engine.panel_wired import Compiled
from engine.panel_diagnosis import witness,ContactConflict

def sample(build=1,engine='v',passed=False,complete=True,invalid=0):
    cases=[dict(id='X',passed=not invalid)]
    functions=[dict(signal='START',chain=dict(complete=complete,own=[],gaps=[] if complete else ['M']))]
    contract=dict(id='T',ref='A',case='X')
    return dict(build=build,revision=build,engine=engine,editor=dict(intent=dict(contracts=[contract])),
        summary=dict(passed=False,scenarios=1,invalid_scenarios=invalid,conduction=dict(violations=0)),
        results=dict(functions=functions,scenarios=cases,contract_results=[
            dict(contract,passed=passed,result={},use='condition')]))


class Checks(unittest.TestCase):
    def test_voltage_loss_identifies_live_route_instead_of_first_contact(self):
        m=dict(order=['DROP'],logic=dict(DROP=dict(expr='A | ~B')))
        circuit=dict(signal='DROP',supply='DRY',source='X',request='Y',reset=None,branches=dict(SET=['C1','C2']))
        coils=[dict(id='K'+k,driver=k,supply='U',invert=False) for k in ('A','B')]
        contacts=[dict(id='C1',owner='KA',drive='A',kind='no',left='X',right='Y'),
                  dict(id='C2',owner='KB',drive='B',kind='nc',left='X',right='Y')]
        graph=Compiled(m,dict(supply_map=dict(U=dict(pair=['P','N'])),circuits=[circuit],coils=coils,wire_contacts=contacts))
        inputs=dict(A=False,B=True,U=False)
        self.assertTrue(graph.conduct('DROP','SET',inputs))
        actual=SimpleNamespace(context=dict(inputs,DROP=True),compiled=graph)
        wanted=SimpleNamespace(context=dict(inputs,DROP=False))
        d=witness(m,actual,wanted,'COLD',0,profile='MIN')
        self.assertEqual((d['owner'],d['point'],d['driver_feed']),('KB','C2',['P','N']))
        self.assertEqual(d['routes'][0]['closed_route'],['C2'])
        restored=pickle.loads(pickle.dumps(ContactConflict(d)))
        self.assertEqual(restored.detail,d)
        self.assertIn('DROP=1/0',str(restored))

    def test_different_engine_preserves_drift_but_not_earned_recovery(self):
        a,b=sample(),sample(2,'v2',True)
        x=release.contracts(a,b)
        self.assertEqual(x['counts'],{'recovered':1})
        self.assertFalse(x['verified_recovery'])
        b['engine']='v'
        self.assertEqual(release.contracts(a,b)['verified_recovery'],1)
        b['editor']['intent']['contracts'][0]['case']='OTHER'
        self.assertEqual(release.contracts(a,b)['counts'],{'changed_basis':1})

    def test_regression_not_hidden_by_better_check(self):
        a,b=sample(),sample(2,passed=True,complete=False)
        d=release.difference(a,b)
        self.assertTrue(d['regression'])
        self.assertEqual(d['lost'],['START'])
        self.assertEqual(d['functions'][0]['added_gaps'],['M'])
        self.assertEqual(d['differences'][1]['gain'],1)

    def test_conduction_and_acceptance_distinct(self):
        b=sample(invalid=1)
        counts=release.counts(b)
        self.assertEqual(counts['passed_scenarios'],0)
        self.assertEqual(counts['conduction']['violations'],0)
        self.assertEqual(release.issue(b)['address'],'scenarios.X')
        b['summary']['invalid_scenarios']=0
        self.assertFalse(release.counts(b)['counters_match'])
        self.assertIsNone(release.counts(b)['passed_scenarios'])

    def test_aggregate_rejection_is_not_one_common_mode(self):
        tests=[dict(id='C'+str(i),kind='current',regime=k,family='R',ref='R1',profiles=['W'])
            for i,k in enumerate(('all','permitted','no_charge'))]
        bank=[dict(family='R',area='B',profile='W',mode='N',unit=i,allowed=i<2,passed=False,
                   line='Q',pole='L1',delta=-i-1) for i in range(3)]
        data=dict(sized_electrical=bank,contract_results=[
            dict(id=q['id'],passed=False,result=dict(failed=3-i))for i,q in enumerate(tests)])
        x=records.current_sets(dict(contracts=tests),data)
        self.assertEqual(x['limit_totals'],dict(tests=3,memberships=6,union=3,common=1,exclusive=1,matched=True))
        data['contract_results'][0]['result']['failed']=1
        self.assertFalse(records.current_sets(dict(contracts=tests),data)['limit_totals']['matched'])

    def test_dropped_policies_including_local_scope(self):
        a=dict(controls=dict(BUTTON=dict(policy='pickup',range=[1,2])),roles=dict(S='relay'))
        b=dict(controls=dict(BUTTON=dict(range=[1,2])),roles={})
        self.assertEqual(panel_delta.lost_fields(a,b),['settings.controls.BUTTON.policy','settings.roles.S'])
        self.assertEqual(panel_delta.lost_fields(dict(A=dict(budget=8)),{},'regions'),['regions.A'])

    def test_counterexample_is_different_from_low_output(self):
        data=dict(scenarios=[dict(id='D',equivalents=False,
            errors=[dict(t=80,signal='M',intent=False,contacts=True)])])
        state,c=records.agreement(dict(case='D'),data)
        self.assertFalse(state)
        self.assertEqual(c['signals'],['M'])
        data['scenarios'][0].update(equivalents=True,errors=[],uncertain=[{'t':0}])
        self.assertIsNone(records.agreement(dict(case='D'),data)[0])

    def test_concurrent_intervals_and_unknown_reserve(self):
        rows=[dict(start=0,end=10,seconds=10,engine='v',build=1,state='complete',kind='compile'),
              dict(start=10,end=30,seconds=20,engine='v',build=1,state='complete',kind='verify')]
        obs=[dict(tool='my_e3_status',category='ok',start=5,end=7)]
        x=clock.reserve(rows,obs,'v',remaining=140)
        self.assertEqual(x['combined']['sum_s'],32)
        self.assertEqual(x['combined']['union_s'],30)
        self.assertIsNone(x['fits'])
        obs.append(dict(tool='my_e3_view',category='ok',start=30,end=39))
        x=clock.reserve(rows,obs,'v',remaining=50,review=3)
        self.assertEqual(x['suggested_s'],52)
        self.assertFalse(x['fits'])
        self.assertFalse(x['guaranteed'])

    def test_bottlenecks_count_each_consumer_once_per_dimension(self):
        data=dict(functions=[dict(signal=s,critical=s=='A',chain={'gaps':['A','A'],'execution':['B']})
                             for s in ('A','B')])
        self.assertEqual(len(records.bottlenecks(data)),2)
        for group in records.bottlenecks(data):
            self.assertEqual((group['critical'],group['affected'],group['sole']),(1,2,2))

    def test_imposed_position_is_not_proof(self):
        m=dict(inputs={'CONTACT':dict(kind='feedback',observe='DEVICE')},logic=dict(RUN={}),
               scenarios={'X':dict(steps=[dict(set=dict(CONTACT=True))],expect=[dict(expr='RUN')],refs=['R'])})
        x=records.origins(m,dict(scenarios=[dict(id='X',passed=True)]))[0]
        self.assertEqual(x['imposed'],['CONTACT'])
        self.assertFalse(x['execution_verified'])
        self.assertEqual(x['calculated'],[])


class Project(test_projects.LocalCase):
    def setUp(self):
        super().setUp()
        panel.register('Clock',**p0())
        panel_project.compose('Clock',1,'inputs',panel.state('Clock')[-1],blocks(),settings={'workers':1})

    def test_screen_never_grants_delivery_and_creates_no_build(self):
        for scope in ('expectations','hardware','initial'):
            view=api.call('my_e3_panel_preflight',dict(name='Clock',scope=scope))
            self.assertFalse(view['complete'])
            self.assertFalse(view['manufacturing'])
            self.assertIn('dynamics',view['missing'])
        with st.opened('Clock') as db:self.assertEqual(db.execute('SELECT count(*) FROM build').fetchone()[0],0)
        self.assertEqual(api.call('my_e3_panel_checkpoint',dict(name='Clock'))['decision'],'unbuilt')

    def test_checkpoint_addresses_and_temporal_navigation(self):
        b=panel.compile_project('Clock')
        self.assertFalse(b['manufacturing'])
        self.assertIn(b['address'],b['headline'])
        q=api.call('my_e3_panel_checkpoint',dict(name='Clock',section='trials'))
        self.assertEqual(q['build'],b['build'])
        self.assertTrue(q['recorded'])
        self.assertEqual(q['counters']['scenarios'],b['summary']['scenarios'])
        with self.assertRaises(ValueError):
            api.call('my_e3_panel_checkpoint',dict(name='Clock',since_build=b['build']))

    def test_no_invented_counterexample(self):
        pending=dict(id='C',kind='trace_equivalence',case='X',title='Power',ref='F1',quote='Control')
        with self.assertRaises(ValueError):
            records.pin_tests('Clock',{},[pending],dict(C=dict(risk='Relay',build=17,prior_test='A')))
        with self.assertRaises(ValueError):
            records.pin_tests('Clock',{},[pending],dict(C=dict(risk='Relay',negative='injected')))
