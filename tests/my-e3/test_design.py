"""Input constraints, compiled mechanism response and evidence boundaries."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

import test_projects  # Make the local plugin importable in an isolated runner.
from engine import panel_design as design, panel_inputgroups as groups
from engine import panel_reserve as reserve, panel_timerbuffer as buffer
from engine import panel_motion as motion, panel_breaker as cb, panel_condition as supply


class Design(unittest.TestCase):
    def test_cold_indicator_owns_contact(self):
        panel = {'logic':{'A':dict(role='interlock'), 'Z':dict(role='indicator')},
                 'duties':{'M':{'class':'premeasure','service':'E'}},
                 'inputs':{'X':dict(observe='supply_quality',sensing='E'), 'P':dict(source='M')}}
        legs=[dict(supply=u, load=k, pack=k+u, kind='no') for u,k in [('C','A'),('P','Z'),('D','A')]]
        config = dict(signal='X', policy='auto', actuator=None,
                      slots=[dict(kind='co',number=i) for i in (1,2)])
        direct, remaining, rep = groups.allocate(panel, config,legs,'C')
        self.assertEqual([row['load'] for row, _ in direct], ['Z'])
        self.assertEqual(len(remaining), 2)
        self.assertNotEqual(direct[0][1]['number'], rep['number'])
        panel['duties']['M']['service'] = 'OTHER'
        self.assertEqual(groups.allocate(panel, config,legs,'C')[0][0][0]['load'], 'A')

    def test_output_pair_and_energy_are_one_selection(self):
        from engine import panel_output as out
        info = dict(source='test', url='https://example.org/data',refs=['REF'])
        pair = dict(info, id='PAIR', article='SW', category='output_pair',
                    require=dict(duty='U',groups=2,dc=True,coil_v=24),
                    limits=dict(poles=4, rated_amps=40, low_v=20, high_v=30, dc=True, coil_v=24,
                                watts=5, pull_va=12, make_ms=42, open_ms=18))
        supply = dict(info, id='SRC', article='POWER', category='source_option', require=dict(dc=True),
                      limits=dict(model='a', nominal=24, range=27, low_v=150, high_v=265, frequency=50,
                                  ampacity=15,watts=360))
        bank = dict(info, id='B', category='buffer_bank',article='CAP', limits=dict(current=2))
        cards={c['id']:c for c in (pair, supply, bank)}
        for kind in ('main','reserve'):
            cards[kind]=dict(id=kind, category='switch_response',require=dict(duty='U',kind=kind),
                             limits=dict(dc=True,coil_v=24,make_ms=50,open_ms=15))
        duties={k:{'zone':k, 'class':'emergency','refs':['REF'],'amps':5} for k in ('A','B')}
        duties['U']={'class':'ups_out','id':'U','amps':30,'poles':2,'refs':['REF']}
        buf=dict(I_RATED=8,V=24,PS_CHARGE=2,KM_W=1)
        measures=dict(BUFFER=dict(id='BUFFER',values=buf),STORE_DESIGN=dict(id='STORE_DESIGN',values=dict(MAX_CHARGE_A=2)))
        mods=[dict(measures=list(measures.values()),duties=list(duties.values()),modes=[dict(values=dict(EP_A=2))])]
        plan=dict(pair='PAIR', supply='SRC', bank='B', count=3, previous_a=2, previous_w=1,
                  source='test',url='https://example.org')
        out.assign(mods,cards,duties['U'],plan)
        model=dict(duties=duties,resources=cards,measures=measures,inputs={})
        self.assertEqual(out.configured(model),(pair,supply))
        self.assertEqual((buf['KM_W'],buf['PS_CHARGE'],buf['I_RATED']), (24,6,15))
        self.assertEqual(cards['main']['limits']['open_ms'],18)
        self.assertEqual(cards['main']['limits']['make_ms'],50)
        self.assertEqual(duties['A']['amps'],5)
        buf['KM_W']=23
        with self.assertRaises(ValueError):
            out.configured(model)
        with self.assertRaises(ValueError):
            out.assign(mods,cards,duties['U'],plan)

    def test_immutable_acceptance(self):
        trial = dict(id='RAMP', steps=[dict(t=0)], expect=[dict(t=5, until=12, expr='OUT')])
        item = dict(modules=[dict(scenarios=[trial])], registry=dict(records=[], criteria=[]))
        original = deepcopy(trial)
        for x in ({'wires': {}}, {'observe_until_ms': {'RAMP': 11}},
                  {'observe_until_ms': {'UNKNOWN': 15}}, {'contacts': {'OUT': 'NOT_PRESENT'}}):
            with self.assertRaises(ValueError):
                design.revise(item, x)
        self.assertEqual(original, trial)
        design.revise(item, {'observe_until_ms': {'RAMP': 15}})
        self.assertEqual(trial, dict(original, duration=15))
        with self.assertRaises(ValueError):
            design.revise(item, {'observe_until_ms': {'RAMP': 13}})

    def test_basis_extends_only_the_owner(self):
        obj = dict(refs=['BASE'], expr='S')
        mod = dict(applies=['BASE'], logic={'PERMIT': obj})
        item = dict(modules=[mod], registry=dict(records=[dict(id='BASE'), dict(id='NEW')], criteria=[]))
        def add(x):
            design.revise(item, dict(basis=dict(logic=dict(PERMIT=[x]))))
        for key in ('BASE', 'MISSING'):
            with self.assertRaises(ValueError):
                add(key)
        add('NEW')
        self.assertEqual(mod['applies'], ['BASE', 'NEW'])
        self.assertEqual(obj, dict(refs=mod['applies'], expr='S'))

    def test_auxiliary_polarity_and_clash(self):
        def part(kind, pin):
            return dict(id='PART', category='feedback', article='sample', url='https://example.org/a',
                        require=dict(mount='left', kind=kind, duty='Q', model='DEMO', groups=1),
                        contact_sets=[dict(common=pin+'1', nc=pin+'2', no=pin+'4')])
        a, b = part('open', '1'), part('closed', '2')
        def inputs(role, name):
            return dict(sensing='Q', observe=role, kind='feedback', contact_resource=name)
        m = dict(resources={'A': a, 'B': b}, inputs={'X': inputs('open','A'), 'Y': inputs('closed','B')})
        def join():
            row = dict(id='Q.CB', candidate='DEMO')
            groups.auxiliaries(m, {'Q.CB': row})
            return row['auxiliaries']
        self.assertEqual(groups.slots_from(a)[0]['pins'], ['11', '14', '12'])
        self.assertEqual(len(join()), 1)
        b['contact_sets'][0]['common'] = '11'
        with self.assertRaises(ValueError):
            join()

    def test_separation_is_not_discrimination(self):
        s = dict(trip_a=64, tol_pct=10, isd_a=400, ii_a=800, tr_s=8, tsd_s=.1)
        margin = cb.gaps(dict(settings=dict(s, isd_a=600, tr_s=16)), dict(settings=s))
        self.assertAlmostEqual(margin['pickup']['trip_a']['gap'], -12.8)
        self.assertEqual(margin['pickup']['isd_a']['gap'], 100)
        self.assertTrue(margin['same_ir'])
        self.assertIsNone(margin['accepted'])
        card = dict(category='breaker_setting', article='DEMO', url='https://example.org',
                    source='example', require=dict(duty='SUP', kind='C', poles=2, ac=True),
                    limits=dict(rated_amps=32, trip_a=25))
        with self.assertRaises(ValueError):
            cb.validate(card)

    def test_mechanical_delay_and_weld(self):
        card = dict(id='D', category='switch_response', refs=['H'], source='test',
                    require=dict(duty='F', kind='main'),
                    limits=dict(make_ms=25, open_ms=8, coil_v=24, dc=True))
        model = dict(duties={'F': {'class':'ups_out', 'refs':['H']}},
                     logic={'CUT':dict(target='F', strategy='main', supply='SRC', domain='DC24')},
                     resources={'D':card})
        loop = SimpleNamespace(m=model, state={'F_MAIN': False}, note=lambda *a, **k: None)
        p = motion.Motion(loop)
        for t, state, out in [(0,True,False), (24,False,False), (25,True,False), (49,True,False),
                              (50,True,True)]:
            p.update(t, {'CUT':state})
            self.assertEqual(loop.state['F_MAIN'], out)
        p.field(dict(stuck_on=['CUT']))
        p.update(51, {'CUT':False})
        p.update(70, {'CUT':False})
        self.assertTrue(loop.state['F_MAIN'])
        p.field({})
        p.update(71, {'CUT':False})
        self.assertEqual(p.wakes(), {79})
        self.assertTrue(p.update(79, {'CUT':False}))
        self.assertFalse(loop.state['F_MAIN'])
        card['limits']['dc'] = False
        with self.assertRaises(ValueError):
            motion.plan(model)

    def test_sinking_stage_needs_own_rail(self):
        r = dict(article='H5CC-AS', limits=dict(model='E', min_ms=1, open_ms=3, tolerance=.00005))
        v = dict(source='CONTROL', domain='DC24', found=True, pair=['P','N'])
        for sources in ({}, {'X':v, 'Y':v}, {'X':dict(v, found=False)}):
            self.assertFalse(buffer.select(r,sources,'hold')['eligible'])
        row = buffer.select(r,{'X':v},'hold')
        self.assertTrue(row['eligible'])
        self.assertFalse(row['confirmed'])
        self.assertGreater(row['ma'], row['nominal_ma'])

    def test_bypass_window(self):
        stage = dict(category='ac_conditioner', article='DEMO', source='input', url='https://example.org',
                     limits=dict(low_v=160, high_v=290, low_hz=45, high_hz=55, rated=230,
                                 tolerance=.02, VA=800, watts=20, bypass_min=180, bypass_max=245))
        binding = dict(card=stage, stage='ST', paths=2, loads=1, demand_va=700)
        initial = dict(lo=170, hi=250, passes_range=False, catalog_min=200, catalog_max=260)
        row = dict(initial)
        supply.assess(row,binding,[49,51])
        self.assertTrue(row['passes_range'])
        self.assertTrue(row['failure_bypass']['incompatible'])
        self.assertTrue(row['failure_bypass']['drops'])
        supply.assess(row,dict(binding, demand_va=850),[49,51])
        self.assertFalse(row['passes_range'])

    def test_parallel_charge_and_single_source_limit(self):
        card = dict(id='CAP', title='buffer', article='demo', category='buffer_bank',
                    limits=dict(current=1.5, capacity=90, nominal=80, ampacity=3))
        spec = dict(count=2, source='test', url='https://example.org', previous_a=2, charging_a=3)
        modes = [dict(values=dict(EP_A=x)) for x in (0,2,2)]
        measures = [dict(id='STORE_DESIGN',values=dict(MAX_CHARGE_A=2)),
                    dict(id='BUFFER',values=dict(PS_CHARGE=2,I_RATED=4))]
        mods = [dict(modes=modes, measures=measures)]
        with self.assertRaises(ValueError):
            reserve.parallel(mods,card,dict(spec, charging_a=2))
        reserve.parallel(mods,card,spec)
        self.assertEqual([m['values']['EP_A'] for m in modes], [0,3,3])
        (base, n1), (pair, n2) = reserve.banks([card])
        self.assertEqual((n1,n2), (1,2))
        self.assertEqual(pair['limits']['capacity'], 2*base['limits']['capacity'])
        self.assertEqual(pair['limits']['ampacity'], base['limits']['ampacity'])
        self.assertEqual(pair['limits']['current'], 3)
