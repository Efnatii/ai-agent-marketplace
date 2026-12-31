from pathlib import Path
import sys
import unittest
from itertools import product

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine import panel_field_evidence as fields, panel_resilience as power
from engine.panel_grid_review import resolve_assignment,analyse
from engine.panel_demand import profile


class GridReview(unittest.TestCase):
    def setUp(self):
        self.q=dict(decision='D1',ref='R1',owner='External',line='X',pole='L1',limit_a=30,
                    family='BASE',grid='B',mode='RUN',profile='C',one_a=0,current_a=31.28)
        self.it=dict(decisions=[dict(id='D1',target='R1',state='accepted',scope='Base')])
        self.obs=dict(unit=0,mode='RUN',area='B',profile='C',family='BASE',passed=False,exceeded=['X'],
                      line='X',pole='L1',current_a=31.284,delta=-1.284,limit_a=30,spare=False,allowed=True)
        self.data=dict(sized_summary=[dict(base=True,family='BASE',total=1)],sized_electrical=[self.obs])
        self.cmd=[dict(request=[0,0],permit=list(p),grid='B',profile='C',mode='RUN',family='BASE',
                command_ok=True,power_ok=False,combined_ok=False,point=0,cap=0,working=True)
                for p in product((False,True),repeat=2)]

    def test_owner_does_not_change_ratings(self):
        value,r=resolve_assignment(self.q,self.it,self.data)
        self.assertTrue(value and r['assigned'])
        self.assertFalse(r['changes_limit'] or r['accepted'] or self.obs['passed'])
        self.assertIsNone(resolve_assignment(dict(self.q,current_a=31.29),self.it,self.data)[0])
        self.assertIsNone(resolve_assignment(dict(self.q,pole='L2'),self.it,self.data)[0])
        self.assertIsNone(resolve_assignment(dict(self.q,profile='X'),self.it,self.data)[0])

    def test_ambiguity_fails_closed(self):
        self.it['decisions'][0]['state']='pending'
        self.assertIsNone(resolve_assignment(self.q,self.it,self.data)[0])
        self.it['decisions'][0]['state']='accepted'
        self.data['sized_electrical'].append(dict(self.obs))
        self.assertIsNone(resolve_assignment(self.q,self.it,self.data)[0])

    def test_four_masks_one_overcurrent(self):
        out=analyse({},dict(self.data,sized_dispatch=self.cmd),[])
        self.assertEqual(out['grid_response']['after'],1)
        self.assertEqual(out['grid_response']['invalid_commands'],0)
        effect,=out['dispatch_effects']
        self.assertEqual(len(effect['commands_here']),4)
        self.assertFalse(effect['further_limiting_possible'])
        self.assertIsNone(effect['issued']['physical_ack'])
        self.assertFalse(effect['actual']['passed'])

    def test_dangling_address_does_not_bind(self):
        self.cmd[2]['point']=4
        out=analyse({},dict(self.data,sized_dispatch=self.cmd),[])
        self.assertIsNone(out['dispatch_effects'][0]['issued'])
        self.assertEqual(out['grid_response']['incomplete'],1)

    def test_duplicate_mask_does_not_count(self):
        self.cmd[2]=self.cmd[1]
        bad=analyse({},dict(self.data,sized_dispatch=self.cmd),[])
        self.assertEqual(bad['grid_response']['incomplete'],1)


class FieldEvidence(unittest.TestCase):
    def setUp(self):
        self.m={'duties':{'L':dict(sizing='S',breaker_setup='T',**{'class':'entry'})}}
        self.data={'short_limit':dict(required_ka=2,thermal_ka=1,sizing='S'),
              'network':{'devices':[dict(id='LOCAL',service='L',role='CB',candidate='B')]}}

    def test_quadratic_integral_and_location(self):
        q=dict(kind='cable_stress',service='L',sizing='S',device='UP',article='A',side='upstream',source='Synthetic',
               fault_ka=2,waveform=[dict(t_ms=0,a=-3000),dict(t_ms=200,a=0)])
        fields.validate(q,self.m)
        ok,r=fields.measure(q,self.m,self.data)
        self.assertIsNone(ok)
        self.assertEqual(r['integral_a2s'],600000)
        self.assertTrue(r['model_ok'])
        self.assertFalse(r['approved'])
        self.assertFalse(fields.measure(dict(q,device='LOCAL'),self.m,self.data)[0])
        self.assertIsNone(fields.measure(dict(q,device='LOCAL',article='B',side='downstream',setup='x'),
                                         self.m,self.data)[1]['model_ok'])
        self.assertTrue(fields.measure(dict(q,device='LOCAL',article='B',side='downstream',setup='T'),
                                        self.m,self.data)[1]['model_ok'])
        self.data['short_limit'].pop('sizing')
        self.assertIsNone(fields.measure(q,self.m,self.data)[1]['model_ok'])

    def test_bad_waveform_cannot_shorten_a_fault(self):
        q=dict(kind='cable_stress',service='L',sizing='S',device='D',article='A',side='upstream',source='Synthetic',
               fault_ka=2,waveform=[dict(t_ms=0,a=2000),dict(t_ms=100,a=2)])
        with self.assertRaises(ValueError):fields.validate(q,self.m)
        q['waveform'][1]=dict(t_ms=100,a=0)
        with self.assertRaises(ValueError):fields.validate(dict(q,integral_a2s=3000),self.m)
        del q['waveform']
        self.assertFalse(fields.measure(dict(q,clearing_ms=300),self.m,self.data)[0])

    def test_secondary_route_has_two_legs(self):
        seg=[dict(id='L',leg='send',r_ohm=.06),dict(id='R',leg='return',r_ohm=.06,x_ohm=.16)]
        q=dict(kind='loop_route',arc='L.A',service='L',channel=1,phase='L2',meter_va=.5,segments=seg,source='Synthetic')
        fields.validate(q,self.m)
        data=dict(ct_circuits=[dict(arc='L.A',service='L',channel=1,phase='L2',ratio_match=True,rated_va=5,scale=[25,5])])
        ok,r=fields.measure(q,self.m,data)
        self.assertFalse(ok)
        self.assertAlmostEqual(r['margin_va'],-.5)
        with self.assertRaises(ValueError):fields.validate(dict(q,segments=seg[:1]),self.m)
        self.assertIsNone(fields.measure(dict(q,channel=2),self.m,data)[1]['model_ok'])

    def test_earth_readings_cannot_migrate_on_rewire(self):
        q=dict(kind='bond_test',service='L',path=['PE1','PE3'],endpoint='W',milliohm=5,limit_milliohm=4,
               source='Synthetic',instrument='I')
        fields.validate(q,self.m)
        data=dict(pe_routes=[dict(service='L',endpoint='W',path=q['path'],passed=True)])
        self.assertFalse(fields.measure(q,self.m,data)[0])
        self.assertIsNone(fields.measure(dict(q,path=['PE1','PE2']),self.m,data)[1]['model_ok'])

    def test_short_time_and_continuous_profiles_do_not_mix(self):
        m={'resources':{'A':dict(article='ID')}}
        d=dict(voltage_limits=[dict(id='A',source='dip',lo=18,hi=29,ms=90)])
        q=dict(kind='operating_voltage',resource='A',article='ID',profile='dip',u_min=18,u_max=30,source='Synthetic')
        self.assertIsNone(fields.measure(q,m,d)[1]['model_ok'])
        self.assertFalse(fields.measure(dict(q,duration_ms=89),m,d)[0])
        self.assertTrue(fields.measure(dict(q,duration_ms=91),m,d)[1]['model_ok'])


class SupplyEvidence(unittest.TestCase):
    def setUp(self):
        self.d=dict(battery_selection=dict(max_w=10),
                 reserve_options=[dict(id='B',units=2,available=140,chosen=True,eligible=True)])
        self.c=dict(kind='store_cycle',bank='B',initial=1,units=2,lost_units=0,bus_intact=True,
                    duration_s=10,recovery_s=10,source='Synthetic')

    def test_second_discharge_has_bounds(self):
        power.validate(self.c,None)
        passed,r=power.cycle(self.c,self.d)
        self.assertTrue(r['first'])
        self.assertIsNone(passed)
        self.assertEqual(r['lower'][1]['served_s'],4)
        self.assertEqual(r['upper'][1]['served_s'],10)
        self.assertEqual(r['required_recovery_w'],6)
        self.assertTrue(power.cycle(dict(self.c,recovery_w=6,power_basis='Lab'),self.d)[0])
        self.assertFalse(power.cycle(dict(self.c,recovery_w=5,power_basis='Lab'),self.d)[0])

    def test_bank_loss_and_common_bus_are_different(self):
        a,b=[power.cycle(dict(self.c,**x),self.d)[1]for x in (dict(lost_units=1),dict(bus_intact=False))]
        self.assertEqual(a['lower'][0]['served_s'],7)
        self.assertEqual(b['lower'][0]['served_s'],0)
        self.assertIsNone(power.cycle(dict(self.c,units=1),self.d)[0])
        self.assertFalse(power.cycle(dict(self.c,initial=.2),self.d)[0])
        with self.assertRaises(ValueError):power.validate(dict(self.c,recovery_w=1),None)

    def test_external_battery_does_not_add_local_capacity(self):
        d=dict(self.d,battery=dict(U=21.5,minimum_bus=21.2,minutes=12,fits=True))
        good=dict(owner='X',minimum_s=600)
        self.assertTrue(power.external(good,d)[0])
        self.assertFalse(power.external(dict(good,extra_drop_v=.4),d)[0])
        self.assertFalse(power.external(dict(good,minimum_s=721),d)[0])

    def test_shared_start_is_separate_from_running(self):
        q=dict(kind='startup_scope',keyed='key',locked='locked',absent='backup',operating=['line'],
               controlled=['A'],support=['B'],device='BUS')
        power.validate(q,None)
        states=[dict(id=k,grid=['X'],mode='K',stored=False,state=dict(A=k in ('key','line'),B=True),
                commands={'manual':k=='key'}) for k in ('key','locked','backup','line')]
        pairs=[dict(first='B',second='A',profile=k,survive=k=='line',common=[]if k=='line'else ['BUS'],tested=1)
               for k in ('key','line')]
        data=dict(source_pairs=pairs,source_states=states)
        self.assertIsNone(power.startup(q,data)[0])
        self.assertTrue(power.startup(dict(q,require_start_independence=False),data)[0])
        self.assertFalse(power.startup(dict(q,require_start_independence=True),data)[0])
        states[1]['state']['A']=True
        self.assertFalse(power.startup(dict(q,require_start_independence=False),data)[0])

    def test_actual_peak_restarted_on_restored_voltage(self):
        frames=[dict(t=0,delta=dict(V=True,A=False)),dict(t=19,delta=dict(V=False)),
             dict(t=40,delta=dict(V=True,B=True)),dict(t=80,delta=dict(B=False))]
        case=dict(trace=frames,id='X',duration=120)
        counts=[dict(id='K',supply='V',kind='coil',invert=True,signal='A',ma=10,pickup_ma=25,pickup_ms=5),
                dict(id='U',supply='V',kind='load',invert=False,signal='B',ma=12,pickup_ma=None,pickup_ms=None)]
        observed,_=profile('V',counts,case)
        peak=max(observed,key=lambda x:x['envelope_ma'])
        d=dict(scenarios=[case],load_envelope=[dict(supply='V',peak=peak,items=2,no_ma=[],no_peak=['U'],
             maximum_ma=None,maximum_pickup_ma=None)],power_components=counts)
        self.assertEqual(peak['t'],40)
        report=power.review({},d,[])
        self.assertEqual(report['simultaneous'][0]['known_ma'],37)
        self.assertEqual(report['power_envelope']['unknown_surge'],1)
        self.assertEqual(report['power_envelope']['different'],[])
        self.assertEqual(report['contributors'][0]['age_ms'],0)

    def test_shared_supply_does_not_grant_free_power(self):
        q=dict(kind='current_basis',signal='A',line='V',method='external_contact',source='Test',device='J1')
        power.validate(q,None)
        self.assertIsNone(power.current(q,dict(power_components=[dict(signal='A',supply='V',kind='load',id='A')]))[0])
        with self.assertRaises(ValueError):power.validate(dict(q,permanent_ma=0),None)


if __name__=='__main__':unittest.main()
