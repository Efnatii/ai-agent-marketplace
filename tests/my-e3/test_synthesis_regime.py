"""Operating projection and negative controls, independent of the demonstration panel."""
from copy import deepcopy
from unittest import TestCase
import test_mcp
from engine import panel_regime as rg
from engine.panel_operating import applies
from engine.panel_jobs import core_key


def samples():
    m=dict(scenarios=dict(START=dict(id='START',title='Initial supply',refs=['R'],
          steps=[dict(t=0,set=dict(POWER=True)),dict(t=100,set=dict(POWER=False))],
          expect=[dict(t=50,expr='A'),dict(t=101,expr='~A')])),
          modes=dict(OK=dict(category='grid',values=dict(A=True,B=True,TRANSFER=False)),
                     LO=dict(category='grid',values=dict(A=False,B=True,TRANSFER=True))),
          settings=dict(passes=['direct','faults'],fault_budget=75,synthesis=dict(technology=['rail_gate','dual_reset'])))
    spec=dict(criterion=dict(id='NEW'),modes=['OK'],
              sequences=[dict(source='START',id='NORMAL',title='Normal',through=99)])
    return m,spec


def receipt(m,spec):
    from engine.common import digest
    modes,cases,origin,full=rg._selections(m,spec)
    return dict(regime_log=[dict(spec,profile='nominal',mode_hash=digest(modes),origin=origin,selection=digest(spec))])


class NominalTests(TestCase):
    def test_prefix_is_a_new_case_and_does_not_pass_old_observer(self):
        m,s=samples()
        frozen=deepcopy(m)
        it=receipt(m,s)
        x=rg.project(it,m)
        self.assertEqual(frozen,m)
        self.assertEqual(list(x['modes']),['OK'])
        self.assertEqual(list(x['scenarios']),['NORMAL'])
        self.assertEqual(x['scenarios']['NORMAL']['expect'],[dict(t=50,expr='A')])
        self.assertEqual(x['settings']['synthesis']['technology'],['rail_gate'])
        self.assertNotIn('faults',x['settings']['passes'])
        self.assertFalse(applies(dict(kind='scenario',case='START'),x))
        self.assertFalse(applies(dict(kind='loss'),x))
        self.assertFalse(applies(dict(kind='independent'),x))
        self.assertTrue(applies(dict(kind='phase'),x))
        self.assertFalse(x['operating_scope']['excluded_as_passed'])
        self.assertIs(rg.project({},m),m)

    def test_no_arbitrary_workload_in_scoped_or_historical_build(self):
        m,s=samples()
        it=receipt(m,s)
        for action in ('panel_fault','panel_shift','panel_test'):
            self.assertIsNone(rg.check_request({},{},action))
            for source in (it,{}):
                with self.assertRaisesRegex(ValueError,'NEW'):rg.check_request(it,source,action)
        for op in ('verify','panel_preflight'):
            with self.assertRaises(ValueError):rg.check_request(it,{},op)
            self.assertIsNone(rg.check_request(it,it,op))

    def test_paginated_selection_and_summary_are_read_only(self):
        from engine.panel_nominal import inspect
        m,s=samples()
        it=receipt(m,s)
        x=rg.project(it,m)
        state=x['operating_scope']
        state.update(actual=dict(trials=0,cuts=0,scenarios=['NORMAL'],modes=['OK']),
                     selected_contracts=['C'],outside_contracts=['D'])
        d=dict(operating_scope=state,contract_results=[dict(id='C',use='condition',passed=True)])
        b=dict(build=44,identity='read',revision=2,editor=dict(intent=it),results=d,summary={})
        old=deepcopy(b)
        data=inspect(b,{})
        self.assertIsNone(data['full_scope_passed'])
        self.assertFalse(data['manufacturing'])
        self.assertEqual(data['checks']['matched'],1)
        self.assertEqual(data['excluded']['modes'],1)
        summary=inspect(b,dict(section='selection',offset=2,limit=1))
        self.assertEqual((summary['total'],summary['next_offset']),(5,3))
        rec=summary['items'][0]
        self.assertEqual((rec['id'],rec['through'],rec['source']),('NORMAL',99,'START'))
        self.assertEqual(b,old)
        state['actual']['trials']=1
        with self.assertRaises(ValueError):inspect(b,{})

    def test_rejected_boundaries(self):
        for change in ('overlap','reuse','missing','later','loss','drift','inject','unknown'):
            with self.subTest(change=change), self.assertRaises(ValueError):
                m,s=samples()
                q=s['sequences'][0]
                if change=='overlap':m['scenarios']['START']['expect'][0]['until']=106
                if change=='reuse':q['id']='START'
                if change=='missing':q['through']=15
                if change=='later':q['through']=101
                if change=='loss':s['modes']=['LO']
                if change=='inject':q['wires']=[]
                if change=='unknown':s['modes']=['XYZ']
                it=receipt(m,s)
                if change=='drift':m['scenarios']['START']['steps'][0]['set']['POWER']=False
                rg.project(it,m)

    def test_nominal_source_envelope_applies_to_every_retained_event(self):
        m,s=samples()
        m['duties']={k:{'class':'entry'} for k in ('L','R')}
        m['duties']['F']={'class':'feeder'}
        events=m['scenarios']['START']['field']=[
            dict(t=0,live=['L','R'],start_open=['F']),
            dict(t=20,live=['R','L']),
            dict(t=100,live=['L'])]
        # Only the prefix through 99 is used.
        self.assertEqual(len(rg._selections(m,s)[1]['NORMAL']['field']),2)
        for event in (dict(live=['L']),dict(live=['R','L','L']),dict(open_manual=['L'])):
            copy=deepcopy(m)
            copy['scenarios']['START']['field'][1].update(event)
            msg='перечень' if len(event.get('live',()))==3 else 'ввод'
            with self.assertRaisesRegex(ValueError,msg):
                rg._selections(copy,s)
        events[0]['start_open']=['R']
        with self.assertRaisesRegex(ValueError,'ввод'):
            rg._selections(m,s)

    def test_optional_instrument_diagnosis_is_off_for_nominal_runs(self):
        from engine.panel_sensing import analyse
        from unittest.mock import patch
        d=dict(mappings=[dict(id='X',instrument_wiring=dict(READY=dict(fits=True,ports=[1],repeaters=0)))])
        with patch('engine.panel_sensing.table',side_effect=AssertionError('unexpected study')), \
             patch('engine.panel_technology.instruments',side_effect=AssertionError('unexpected study')):
            self.assertEqual(analyse(dict(operating_scope={'profile':'nominal'}),d),[])
        with self.assertRaisesRegex(ValueError,'sensing_options'):
            rg.audit_results(dict(sensing_options=[dict(individual_failure=True)]))

    def test_verify_scope_at_end_of_search(self):
        d=dict(operating_scope=dict(actual=dict(cuts=0,trials=0,scenarios=['Q'],modes=['R']),
                  modes=['R'],sequences=['Q'],selection='v',selected_contracts=['C'],outside_contracts=['D'],
                  injected_faults=False,excluded_as_passed=False),contract_results=[dict(id='C',passed=False)],
               scenarios=[dict(id='Q',passed=False)],mappings=[dict(id='M')])
        rg.audit_results(d,complete=True)
        self.assertEqual(d['operating_scope']['final_scope']['contracts'],1)
        self.assertFalse(d['contract_results'][0]['passed'])
        for extra in [dict(mappings=[dict(release_faults=[1])]),dict(scenarios=[]),
                      dict(contract_results=[dict(id='D')]),dict(trial_sources=[dict(faults=[1])])]:
            with self.assertRaises(ValueError):rg.audit_results(dict(d,**extra),complete=True)

    def test_topology_is_selected_without_injecting_switch_states(self):
        from engine import panel_power
        from unittest.mock import patch
        branch=dict(id='T1',fast=True,separate=True)
        with patch.object(panel_power,'product',side_effect=AssertionError('extra states')):
            result=panel_power.break_choices(branch,nominal=True)
        self.assertEqual([x['variant'] for x in result if x['eligible']],['series'])
        self.assertEqual(result,panel_power.break_choices(branch))

    def test_nominal_radial_and_panel_modes(self):
        m,s=samples()
        for k,v in [('ac_case',dict(grid='only_A')),('panel',dict(REPAIR=True))]:
            m['modes']['OK']=dict(category=k,values=v)
            with self.assertRaisesRegex(ValueError,'ввод|Ремонт'):
                rg._selections(m,s)
        m['modes']['OK']=dict(category='ac_case',values=dict(grid='split'))
        self.assertEqual(list(rg._selections(m,s)[0]),['OK'])

    def test_owner_scope_is_not_a_tuning_knob(self):
        m,s=samples()
        it=receipt(m,s)
        with self.assertRaises(ValueError):rg.preserve({},it,False)
        with self.assertRaises(ValueError):rg.preserve(it,{},True)
        with self.assertRaises(ValueError):
            rg.select('other',1,'','',s,'X','Y','Z')
        settings=dict(m['settings'],synthesis=dict(goal='count'))
        seed=dict(modules=[],settings=settings,registry={})
        self.assertNotEqual(core_key(seed,'1'),core_key(dict(seed,**it),'1'))
