"""Independent expectations for commands, position, reset and controller memory."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine import panel_drive_time as drive
from engine import panel_chronology as times
from engine import panel_statecost as history
from engine import panel_lifecycle as life
from engine import panel_request_path as paths
from engine.panel_loop import Loop
from engine.panel_release_motion import Opener
from engine.common import digest


def profile():
    q=dict(category='motor_drive',require=dict(kind='pulse'),limits=dict(min_ms=12),
           id='motor',source='test')
    spec=dict(make_ms=5,open_ms=44,
              basis=dict(source='table',make_lt_ms=6,open_lt_ms=45,open_min_ms=12,reset_ms=50))
    return q,spec


class Motion(unittest.TestCase):
    def test_selected_cases_cannot_hide_a_missing_trigger(self):
        from engine.panel_events import evaluate,relative_order
        observed=dict(id='T',duration=9,trace=[dict(t=0,delta={}),dict(t=2,delta={'A':1}),
                dict(t=6,delta={'B':1}),dict(t=8,delta={'B':0})])
        idle=dict(id='Z',duration=9,trace=[dict(t=0,delta={})])
        spec=dict(id='a',mode='transition',title='test',refs=['R'],cases=['T','Z'],
                  given='A',must='B',within_ms=4,response='rise')
        result=evaluate(spec,[observed,idle])
        self.assertEqual(result['without_trigger'],['Z'])
        self.assertFalse(result['observed'])
        self.assertIsNone(relative_order(spec,[observed,idle])[0])
        spec['cases']=['T']
        ok,r=relative_order(spec,[observed])
        self.assertTrue(ok)
        self.assertEqual(r['rows'][0]['elapsed_ms'],4)
        observed['checks']=[dict(t=9,expr='B',state={'B':0},passed=False)]
        point=times.snapshots(dict(scenarios=[observed]))[0]
        self.assertEqual(point['elapsed_after_end'],1)
        self.assertFalse(point['passed'])
        observed['trace'].insert(2,dict(t=3,delta={'A':0}))
        observed['trace'].insert(3,dict(t=4,delta={'A':1}))
        self.assertFalse(relative_order(spec,[observed])[0])

    def test_changing_a_model_bit_is_not_a_required_response(self):
        model=dict(inputs={'I':{}},logic={'Q':{},'Y':{}})
        data=dict(memory_evidence=[dict(signal='Q',witness=[1,2])],
           frame_signals=['I','Q','Y'],frames=[dict(scenario='A',t=2,seq=1,flags='010000'),
                                                dict(scenario='B',t=8,seq=2,flags='010101')])
        pair=life.observed_pairs(model,data)['Q']
        self.assertFalse(pair['required'])
        self.assertEqual(pair['changed'],['Y'])
        data['frames'][1]['flags']='000101'
        self.assertFalse(life.observed_pairs(model,data))

    def test_strict_bounds_do_not_set_command_duration(self):
        q,spec=profile()
        for k in ('make_ms','open_ms'):
            with self.assertRaises(ValueError):drive.configure(q,dict(spec,**{k:spec[k]+1}))
        drive.configure(q,spec)
        self.assertEqual(q['limits']['min_ms'],12)
        self.assertEqual(q['limits']['make_ms'],5)
        with self.assertRaises(ValueError):drive.configure(q,dict(spec,basis=dict(spec['basis'],open_min_ms=9)))

    def test_close_then_stop_before_minimum(self):
        q,spec=profile()
        drive.configure(q,spec)
        loop=Loop.__new__(Loop)
        loop.motion=Mock()
        loop.motion.update.return_value=False
        loop.locked=set();loop.jams=set();loop.stuck=set();loop.trips=set()
        loop.tripped=set();loop.faults=set();loop.records=[];loop.pending={}
        loop.state=dict(D_CB=False)
        loop.plan=dict(D=dict(commands=dict(close='X',open='Y'),kind='pulse',
            feed='V',release_feed='V',open_min_ms=12,timings=q['limits']))
        loop.opener=Opener(loop.plan)
        close=dict(X=1,Y=0,V=1)
        opened=dict(X=0,Y=1,V=1)
        self.assertFalse(loop.update(1,close))
        self.assertTrue(loop.update(6,close))
        self.assertTrue(loop.state['D_CB'])
        loop.update(10,opened)
        # Releasing an accepted command must not restart its stroke.
        self.assertFalse(loop.update(23,dict(X=0,Y=0,V=1)))
        self.assertTrue(loop.update(54,dict(X=0,Y=0,V=1)))
        self.assertFalse(loop.state['D_CB'])
        m=dict(resources={'motor':q},duties={'D':dict(drive_resource='motor')},
               logic={'X':dict(target='D',strategy='close'),'Y':dict(target='D',strategy='open')})
        trace=[dict(t=1,delta=close),dict(t=10,delta=opened),dict(t=23,delta=dict(Y=0))]
        case=dict(id='T',trace=trace,plant_events=loop.records,duration=55)
        a,b=drive.events(m,dict(scenarios=[case]))
        self.assertTrue(a['short_with_motion'])
        self.assertFalse(a['qualification'])
        self.assertTrue(b['qualification'])
        self.assertEqual(b['motion_ms'],44)
        self.assertIsNone(b['reset_confirmed'])
        # Equality is not enough. An unobserved end never proves shortness.
        trace[2]['t']=22
        self.assertFalse(drive.events(m,dict(scenarios=[case]))[1]['qualification'])
        trace.pop()
        case.update(duration=22,plant_events=[])
        self.assertIsNone(drive.events(m,dict(scenarios=[case]))[1]['qualification'])

    def test_preset_indications_do_not_pollute_computed_intervals(self):
        m=dict(inputs={'K':dict(observe='closed',sensing='D')})
        seq=lambda n:[dict(t=1,delta=dict(C=1)),dict(t=n,delta=dict(K=1))]
        data=dict(actions=[dict(sender='C',receiver='D',role='close')],
                 scenarios=[dict(id='case',trace=seq(67)),dict(id='loop',trace=seq(6),plant_events=[])])
        x=times.relationships(m,data)[0]['bands']
        self.assertEqual(x['external']['low'],66)
        self.assertEqual(x['computed']['high'],5)

    def test_diagnostic_decision_does_not_authorise_operation(self):
        item=dict(target='R',id='M',text='Keep a difference visible',scope='Only active case',
                  edition='current',locator='handbook',state='pending')
        it=dict(decisions=[item,dict(item,id='N',target='R2')],
                contracts=[dict(id='C',decision='M')])
        d=dict(contract_results=[dict(id='C',use='diagnostic',kind='grid_assignment',
                                     ref='R',passed=None,retired=False)])
        row=times.adjudication(it,d)[0]
        self.assertEqual(row['explicit_tests'],['C'])
        self.assertEqual(row['same_response'],['N'])
        self.assertFalse(row['effective'])
        self.assertIsNone(row['order_and_spread'])

    def test_set_path_cannot_be_shortened_through_reset(self):
        m=dict(logic=dict(H=dict(expr='A'),T=dict(expr='H | B'),C=dict(expr='T',reset='~A')))
        r=paths.routes(m,[dict(request='A',done='K',claim='T',command='C',eligible='OK')])['C']
        self.assertEqual(r['forward'],['A','H','T','C'])
        self.assertEqual(r['feedback'],['K'])

    def test_edge_hold_is_visible_without_implying_a_hardware_match(self):
        from engine.panel_timerports import criterion
        turns=[[5,0,1,1,0,1,1,1,1,'pickup'],[7,1,1,0,0,0,1,1,1,None],[13,2,1,0,1,0,0,0,0,'cancel']]
        data=dict(memory_episodes=[dict(signal='Q',changes=turns,case='R',group='scenario',failed=False)],
                  timer_port_events=[dict(signal='Q',case='R',kind='ready',time=5,observed=2,minimum=4)],
                  cell_plan=[dict(signal='Q',device=dict(interface=dict(control='edge')))])
        ok,r=criterion(dict(output='Q',cases=['R','S'],aspect='maintained'),data)
        self.assertIsNone(ok)
        self.assertEqual(r['missing'],['S'])
        self.assertTrue(r['pending'][0]['model_only'])
        self.assertEqual(r['pending'][0]['held_ms'],6)
        self.assertEqual(r['risks']['R'][0]['minimum'],4)
        self.assertEqual(r['control'],'edge')
        data['timer_port_events'].append(dict(signal='Q',case='R',kind='maintained'))
        self.assertIs(criterion(dict(output='Q',cases=['R'],aspect='maintained'),data)[0],False)

    def test_cold_start_does_not_claim_power_reset(self):
        data=dict(cell_plan=[dict(signal='Q',supply='S',device=dict(interface=dict(power_off_ms=3,ready_ms=2)))],
                  scenarios=[dict(id='R',trace=[dict(delta={'S':x},t=t) for t,x in [(0,0),(7,1),(8,0),(10,1)]])])
        first,next_=life.restorations(data)
        self.assertTrue(first['initial'])
        self.assertIsNone(first['reset_interval_ok'])
        self.assertFalse(next_['initial'])
        self.assertIs(next_['reset_interval_ok'],False)

    def test_keep_first_interruption_length(self):
        steps=[[0,0,1,1,0,1,1,1,1,'pickup'],[4,1,1,0,0,0,1,1,1,None],
               [6,2,1,1,0,1,1,1,1,None],[20,3,1,0,1,0,0,0,0,'cancel']]
        x=life.cycles({'changes':steps})[0]
        self.assertTrue(x['interrupted'])
        self.assertEqual(x['held_ms'],2)

    def test_state_first_example_cannot_hide_a_later_consumer(self):
        model=dict(inputs={'I':{}},arcs=[['Q','Y'],['Q','Z'],['B','Z']],
            logic=dict(Q=dict(behavior='hold'),B=dict(behavior='hold'),Y={},Z={}),
            order=['Q','B','Y','Z'])
        data=dict(memory_evidence=[dict(signal='Q'),dict(signal='B')],scenarios=[],preflight=dict(history_points=[]))
        def add(i,q,b,**force):
            data['preflight']['history_points'].append(dict(case=i,t=2,forced=force,inputs=digest('00')))
            data['scenarios'].append(dict(id=i,trace=[dict(t=2,delta=dict(Q=q,B=b,Y=q,Z=q and b))],equivalents=True))
        add('1',0,0,Q=False);add('2',1,0,Q=True)
        add('3',0,0,Y=False);add('4',1,0,Y=True)
        add('5',0,0,Y=False,Z=False);add('6',1,1,Y=True,Z=True)
        d=history.analyse(model,data)
        row=next(x for x in d['history_columns']if x['signal']=='Q')
        self.assertEqual(row['singleton_outputs'],['Q','Y'])
        self.assertEqual([x['target'] for x in row['affected']],['Y'])
        self.assertEqual(row['affected'][0]['occurrences'],4)
        self.assertEqual(row['affected'][0]['frontier'],['Q'])
        self.assertEqual(d['history_groups'][0]['outputs'],['Q'])
