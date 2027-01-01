"""Distinguish reference logic, a powered winding and a physical port."""
from types import SimpleNamespace
from unittest import TestCase
import test_mcp
from engine.panel_service_motion import follow,points,output_edges
from engine.panel_pole_replay import PoleBank,timings


class NormalMotion(TestCase):
    def test_report_retains_failed_sample_and_does_not_cross_next_input(self):
        from engine.panel_service_motion import reported_misses
        from engine.panel_release import issue
        probe=dict(t=2,expr='A & ~B',state={'A':False,'B':False},passed=False)
        run=dict(checks=[probe],trace=[dict(t=0,delta={}),dict(t=7,delta={'A':1})])
        misses=reported_misses(run,[1,8])
        self.assertEqual(misses[0]['elapsed_ms'],5)
        self.assertFalse(misses[0]['passed'])
        self.assertEqual(misses[0]['unmet'],['A'])
        self.assertIsNone(reported_misses(run,[7])[0]['next_true'])
        b=dict(summary=dict(passed=False),results=dict(operating_scope={'profile':'nominal'},
               service_motion={'cases':[dict(id='NORMAL',missed=misses,field=True)]}))
        found=issue(b)
        self.assertEqual(found['address'],'service_motion.cases[0].missed[0]')
        self.assertEqual(found['missed_sample']['period'],'NORMAL')
        self.assertIn('в 2 мс не выполнено A & ~B',found['headline'])
        self.assertIn('совпало в 7 мс',found['headline'])
        self.assertIn(found['address'],found['headline'])
        self.assertFalse(found['model_passed'])

    def test_no_credit_for_a_late_or_different_command(self):
        logical=dict(checks=[dict(t=2,expr='Y',state={'Y':True},passed=True)])
        actual=dict(trace=[dict(t=2,delta={'Y':0}),dict(t=7,delta={'Y':1})])
        got=points(logical,actual,[2,10])[0]
        self.assertFalse(got['with_poles'])
        self.assertEqual(7,got['next_true'])
        self.assertIsNone(points(logical,actual,[6])[0]['next_true'])
        events=[dict(t=5,delta={'EN':1}),dict(t=7,delta={'EN':0}),dict(t=12,delta={'EN':1})]
        obj=dict(trace=events,pole_events=dict(terminal_trace=[dict(t=14,delta={'EN':1})]))
        a=output_edges(obj,obj,{'EN':'B'})
        self.assertEqual([None,None,2],[q['delay'] for q in a])

    def test_only_the_last_button_can_cross_the_boundary(self):
        field=[dict(t=0,live=['G'])]
        run=dict(id='RUN',refs=['A'],title='Feed',field=field,steps=[dict(t=0,set={})],
                 expect=[dict(t=21,expr='ARMED')],duration=45)
        base=dict(id='END',refs=['B'],title='End',steps=[dict(t=0,set={'XT':True}),
                   dict(t=10,set={'OFF':True}),dict(t=30,set={'OFF':False})],
                   expect=[dict(t=10,until=29,expr='UNLOAD'),dict(t=32,expr='~ARMED')])
        ref=dict(run='RUN',command='END',button='OFF')
        model=dict(inputs={'OFF':dict(kind='button'),'XT':dict(kind='supply')},
                   scenarios={'RUN':run,'END':base},operating_scope={'profile':'nominal'})
        joined,link=follow(model,ref)
        self.assertEqual((45,20),(link['at'],link['width']))
        self.assertEqual([0,45,65],[x['t'] for x in joined['steps']])
        self.assertEqual([21,45,67],[x['t'] for x in joined['expect']])
        self.assertEqual(64,joined['expect'][1]['until'])
        self.assertFalse(any('XT' in x['set'] for x in joined['steps']))
        self.assertEqual((10,1),(base['steps'][1]['t'],len(run['steps'])))

    def test_command_is_not_a_movement(self):
        from unittest.mock import patch
        from engine.panel_service_motion import feedback
        motor=dict(commands={'open':'STOP','close':'GO'},timings={'open_ms':40,'make_ms':50})
        signals={'OFF':dict(role='open',inferred=False,duty='A'),
                 'ON':dict(role='closed',inferred=False,duty='A')}
        before=dict(t=0,duty='A',event='initial',levels={'OFF':False,'ON':True})
        arrival=dict(t=62,duty='A',event='motion',mechanism='motor',close=False,
                     duration=40,levels={'OFF':True,'ON':False})
        def watch(*events):
            with patch('engine.panel_pickup.catalog',return_value=signals):
                got,=feedback({},dict(network={}),dict(plant_events=events),dict(at=10),
                              {'A':motor},[dict(signal='STOP',level=True,terminal=22)])
            self.assertFalse(got['hardware_verified'])
            return got['status']
        self.assertEqual('arrived',watch(before,arrival))
        self.assertEqual('already',watch(dict(before,levels=arrival['levels'])))
        self.assertEqual('open',watch(before))
        self.assertNotEqual('arrived',watch(before,dict(arrival,t=64)))
        self.assertNotEqual('arrived',watch(before,dict(arrival,levels={'OFF':True})))

    def test_cascaded_windings_move_at_separate_times(self):
        compiled=SimpleNamespace(memo={},positions={},drivers={},reported_inputs={})
        compiled.observe_failure=lambda v:setattr(compiled,'positions',v)
        data=dict(coils=[dict(id='K',driver='X',supply='RAIL',invert=False,start='P'),
                          dict(id='OUT',driver='X',supply='BUS',invert=False,start='W')],
           bodies=[dict(id='K',make=7,release=6,article='A'),dict(id='OUT',make=3,release=4,article='B')],
           cell_plan=[dict(signal='X',output='W',buffer=dict(id='K',rail='RAIL'),
                           ports=[dict(role='isolated_output',inputs=['L','K'],to='W')])],
           wire_contacts=[dict(owner='OUT',id='ARM')],motor_interfaces=[])
        stock=timings(data,downstream=True)
        bank=PoleBank(stock,compiled,[])
        state=dict(RAIL=True,BUS=True,X=True)
        for now in (0,7,10):
            bank.advance(now)
            bank.update(now,state,state if not now else {},set())
            self.assertEqual(now==10,compiled.positions['ARM'])
        self.assertEqual(2,bank.receipt()['arrivals'])
        bank.close()
