from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_contact_facts import validate, duty, finder55, enrich, form_for, add_form
from engine.panel_rules import policy
from engine.panel_choices import planner
from engine.panel_hardware import inventory


class Catalogue(unittest.TestCase):
    def stock(self,**kwargs):
        o=policy({'objectives':['count','width','groups','delay'],'relay_series':['finder55'],**kwargs})
        return inventory(o,{'resources':{}}),o

    def test_released_input_keeps_factory_throw(self):
        from engine.panel_contact_facts import primary_faces
        from engine.panel_inputgroups import slots_from
        from engine.panel_wired import Compiled
        from engine.panel_faults import Failure
        src=dict(id='a',article='d',source='maker',category='feedback',require=dict(kind='main_open',model='d'),
                 contact_sets=[dict(common='21',nc='22'),dict(common='11',nc='12',no='14')])
        m=dict(inputs={'X':dict(contact_resource='a')},resources={'a':src})
        spec=dict(owner='D',signal='X',slots=slots_from(src))
        wire=dict(id='p',owner='D',drive='X',group_no=1,left='bus',right='end',kind='no',pins=['21','22'])
        rep=dict(id='D',signal='X',gate='no',group_no=2,after='feed')
        other=dict(owner='helper',drive='X',kind='no')
        primary_faces(m,[spec],[wire,other],[rep])
        self.assertNotIn('released_input',other)
        self.assertEqual((wire['kind'],wire['mechanical'],rep['mechanical']),('no','nc','nc'))
        self.assertEqual(spec['slots'][1]['factory_pins'],['11','12','14'])
        self.assertEqual(spec['slots'][1]['pins'],['11','14','12'])
        pack=dict(coils=[],supply_map={},wire_contacts=[wire],repeaters=[rep],input_demand=[dict(signal='X')],
            circuits=[dict(signal='Y',supply='DRY',source='bus',request='end',reset=None,branches={'SET':['p']})])
        ex=Compiled(m,pack)
        for level in (0,1):
            self.assertEqual(ex.conduct('Y','SET',{'X':level}),bool(level))
        for scope,name,mode,closed in [('device','D','active',False),('input','X','active',True),
                                      ('device','D','hold',True),('group','p','inactive',True)]:
            f=Failure(pack,50,name,scope,mode)
            f(50,{'X':True},ex)
            self.assertEqual(ex.conduct('Y','SET',{'X':0}),closed)
        wire['mechanical']='no'
        self.assertFalse(Compiled(m,pack).conduct('Y','SET',{'X':1}))

    def test_primary_pair_and_common_terminal(self):
        relay,third,four=list(finder55())
        self.assertEqual(relay['groups'],[['11','12','14'],['41','42','44']])
        for z in [relay,third,four]:
            self.assertFalse(z['verified'])
            self.assertGreater(z['mm'],z['device_mm'])
        form=dict(sense='released',counts={'nc':2},source='Operator')
        validate(form,{'contact_capacity':{'no':2}})
        with self.assertRaises(ValueError):
            validate(form,{'contact_capacity':{'nc':2}})

    def test_confirmed_input_is_immutable(self):
        src={'inputs':{'ALARM':{'state':'verified','contact_capacity':{'no':1}}}}
        with self.assertRaises(ValueError):
            add_form([src],'ALARM',dict(sense='released',counts={'nc':1},source='Switch'))

    def test_explicit_series_pack_no_overwrite(self):
        s,o=self.stock()
        plans=planner(s,o)
        for q,groups,mm in [(1,2,23),(2,2,23),(3,4,27),(4,4,27),(5,6,50)]:
            p=plans(220,q,0,0)[0][0]
            self.assertEqual((p['contact_slots'],p['mm']),(groups,mm))
        plan=planner(s,{**o,'objectives':['count','groups','width']})
        self.assertEqual(plan(220,3,0,0)[0][0]['assortment'],['F55_3AC'])
        fixed=list(finder55())[-1]
        stock={'LOCAL':dict(fixed,code='LOCAL',minimum=205,basis='Project')}
        enrich(stock,o)
        self.assertEqual((len(stock),stock['LOCAL']['minimum'],stock['LOCAL']['basis']),(3,205,'Project'))
        self.assertFalse(stock['LOCAL']['verified'])

    def test_switch_limit_cannot_cross_ac_dc(self):
        with self.assertRaises(ValueError):
            duty(dict(article='CO',domain='DC24',category='AC15',min_v=12,max_v=25,
                      source='table',continuous_ma=40,make_ma=95,break_ma=18))

    def test_catalogue_allowlist_kept(self):
        s,o=self.stock(catalog=['F55_2AC'])
        plans=planner(s,o)
        p,denied=plans(220,3,0,0)
        self.assertEqual(p[0]['assortment'],['F55_2AC']*2)
        self.assertTrue(all('catalog'in x['denied'] for x in denied if x['code']!='F55_2AC'))
        self.assertFalse(plans(24,3,0,0)[0])


class ContactLedger(unittest.TestCase):
    def test_polarity_with_identical_block_labels_preserves_both_sides(self):
        from engine.panel_contact_facts import slots
        spec=dict(article='A',sense='released',counts={'nc':2},source='Maker, contacts',
            url='https://example.org/c',blocks=[dict(section=w,common='11',nc='12')for w in ('a','b')])
        validate(spec,{'contact_capacity':{'no':2}})
        self.assertEqual(slots(spec)[1]['pins'],['b:11',None,'b:12'])
        spec['blocks'][0]['section']='b'
        with self.assertRaises(ValueError):validate(spec,{'contact_capacity':{'no':2}})

    def test_nominal_does_not_approve_peak_or_switching(self):
        from engine.panel_contact_ledger import load_check
        loads=[{'ma':5.3}for _ in range(14)]
        r=load_check(loads,'AC220IT',None)
        self.assertEqual(r['current_ma'],74.2)
        self.assertIsNone(r['within'])
        self.assertCountEqual(r['missing'],['inrush','rating'])
        rate=dict(domain='AC220IT',min_v=200,max_v=245,continuous_ma=90,make_ma=120,break_ma=80)
        self.assertIsNone(load_check(loads,'AC220IT',rate)['within'])
        for t in loads:t.update(pickup_ma=9,pickup_ms=12)
        failed=load_check(loads,'AC220IT',rate)
        self.assertEqual(failed['issues'],['make'])
        rate['make_ma']=126
        self.assertTrue(load_check(loads,'AC220IT',rate)['within'])
        rate['break_ma']=74
        self.assertFalse(load_check(loads,'AC220IT',rate)['within'])
        self.assertFalse(load_check(loads,'DC24',rate)['within'])

    def test_single_and_shared_root_are_distinct(self):
        from engine.panel_common_source import routes
        rows=[dict(owner='button',group=1,drive='SW',feeds=['M','N'],contacts=['IN'],targets=['A','B'],pins=[])]
        for name,dest in [('M','A'),('N','B')]:
            rows.append(dict(owner=name,group=1,drive='SW',targets=[dest],contacts=['T'+name],pins=[]))
        paths,all_found=routes({'group_usage':rows},'SW',['A','B'])
        self.assertTrue(all_found)
        self.assertEqual([x['owner'] for x in paths['A'][0]],['button','M'])
        self.assertEqual([x['owner'] for x in paths['B'][0]],['button','N'])

    def test_formal_buffer_preserves_expectations_and_rewrites_only_whole_terms(self):
        from engine.panel_stages import insert_buffer
        project=dict(modules=[dict(inputs={'V':dict(kind='supply',domain='DC24'),
            'SW':dict(kind='feedback',contact_resource='A',feedback_supply='V',refs=['R'])},
            logic={'A':dict(expr='SW & SW2',intent='SW & SW2'),'B':dict(expr='W',reset='~SW')})])
        spec=dict(refs=['R'],input_buffer=dict(single='ARM',fanout='COPY'))
        insert_buffer(project,'SW',spec)
        rules=project['modules'][0]['logic']
        self.assertEqual(rules['A'],dict(expr='COPY & SW2',intent='SW & SW2'))
        self.assertEqual(rules['B']['reset'],'~COPY')
        self.assertEqual(rules['ARM']['supply'],'V')
        self.assertEqual(rules['ARM']['expr'],'SW')
        self.assertEqual(rules['COPY']['expr'],'ARM')
        with self.assertRaises(ValueError):insert_buffer(project,'SW',spec)

    def test_primary_slots_are_not_counted_as_relay_bodies(self):
        from engine.panel_contact_ledger import inspect
        data=dict(bodies=[dict(id='D',assigned=1,capacity=2),dict(id='R',assigned=1,capacity=1)],
            coils=[dict(id='R',kind='timer_buffer',driver='T',start='X',matched=True,verified=False,domain='DC24')],
            cell_plan=[dict(id='C',signal='T',buffer=dict(id='R'))])
        v=inspect(dict(settings={}),data)['apparatus_counts']
        self.assertEqual((v['distinct'],v['primary'],v['used'],v['spare']),(1,1,1,0))
        self.assertEqual(v['assignment_errors'],[])

    def test_occupied_interval_splits_real_rail(self):
        from engine.panel_mount import validate,read
        q=dict(rails_mm=[60],rails_source='Drawing rev3',gap_mm=2,
               occupied=[dict(row=1,from_mm=24,to_mm=36,reason='Other device',source='Drawing rev3')])
        validate(q)
        d=dict(bodies=[dict(id='A',mm=30)],coils=[dict(id='A')])
        ok,r=read(q,d)
        self.assertIs(ok,False)
        self.assertEqual(r['packing']['available_mm'],48)
        q['occupied'][0].update(from_mm=0,to_mm=12)
        ok,r=read(q,d)
        self.assertTrue(ok)
        self.assertEqual((r['packing']['rows'][0]['rail'],r['packing']['rows'][0]['from_mm']),(1,12))
        self.assertFalse(r['construction_approval'])
        q['occupied']*=2
        with self.assertRaises(ValueError):validate(q)

    def test_conflicting_socket_does_not_certify_fit(self):
        from engine.panel_mount import validate,read
        q=dict(bases=[dict(article='A',socket='S1',pitch_mm=26,source='Source A')],rails_mm=[60])
        d=dict(bodies=[dict(id='K',socket='S2',mm=25,article='A')],coils=[dict(id='K')])
        validate(q)
        ok,r=read(q,d)
        self.assertIsNone(ok)
        self.assertFalse(r['dimensions_complete'])
        self.assertEqual((r['known'],r['unknown']),(0,['K']))
        self.assertIsNone(r['sets'][0]['pitch_mm'])

    def test_winding_cannot_follow_a_short_enable(self):
        from engine.panel_winding import contact
        trace=[[0,1],[1,0],[10,1],[25,0],[26,1],[40,0]]
        self.assertEqual(contact(trace,7,5,50),([[17,1],[45,0]],2,0))
        self.assertEqual(contact([[1,1],[8,0]],7,5,18)[2],1)

    def test_replay_does_not_use_observed_output(self):
        from engine.panel_winding import replay
        p=dict(kind='hold',edge=True)
        measured=[[0,0,1,0,0,0,0,1,1],[3,0,1,1,0,1,0,0,0],[12,0,1,0,1,0,1,1,1]]
        self.assertEqual(replay(p,measured,0),[[3,1],[12,0]])

    def test_return_requires_new_edge(self):
        from engine.panel_winding import bench
        for seq in bench(dict(kind='hold',edge=True),5,7,None):
            self.assertIsNone(seq['before_new_request'])
            self.assertEqual(seq['rearmed_ms'],seq['request_ms']+5)
            self.assertIsNotNone(seq['release_ms'])
