from unittest import TestCase
import test_mcp
from engine.panel_motor_io import demand,bind,path,observe,traces


class MotorPorts(TestCase):
    def setUp(self):
        card=dict(category='motor_drive',require={'kind':'pulse'},article='357177',
                  id='UNIT',source='manual',limits=dict(coil_v=240,dc=False,make_ms=79,open_ms=1499,min_ms=150))
        self.model=dict(duties={'DEVICE':dict(drive_resource='UNIT',refs=['R'])},
            resources={'UNIT':card},logic={k:dict(strategy=mode,supply='RUN',domain='AC240',target='DEVICE')
                    for k,mode in [('START','close'),('TRIP','open')]})
        self.pack=dict(wire_contacts=[],bodies=[],supply_map={'RUN':dict(pair=['L','N'],domain='AC240',found=True)})
        demand(self.model,self.pack)
        for k in ('START','TRIP'):
            self.pack['bodies'].append(dict(id='REL.'+k,driver=k,article='TEST',
                 groups=[['11','12','14']],make=4,release=8))
        for r in self.pack['motor_contacts']:
            r.update(owner='REL.'+r['drive'],group_no=1,mechanical=r['kind'],
                     pins=['11','12' if r['kind']=='nc' else '14'])

    def test_isolated_load_and_mutual_exclusion(self):
        q=bind(self.pack)[0]
        self.assertEqual({'P1':'L','P2':'N'},q['power'])
        self.assertEqual(q['contacts']['permit']['owner'],q['contacts']['open']['owner'])
        self.assertEqual((False,True),path(q,self.pack['motor_contacts'],True,True))
        self.assertTrue(any(x['double']for x in q['faults']))
        self.assertFalse(q['verified'])

    def test_nominal_does_not_inject_faults_inside_port(self):
        from engine.panel_regime import audit_results
        q=bind(self.pack,nominal=True)[0]
        self.assertFalse(q['faults'])
        self.assertNotIn('weld',q['pending'])
        self.assertEqual(len(q['tests']),4)
        audit_results(self.pack)
        bind(self.pack)
        with self.assertRaisesRegex(ValueError,'motor_interfaces'):
            audit_results(self.pack)

    def test_pins_cannot_be_substituted_or_shared(self):
        r=self.pack['motor_contacts'][0]
        r['pins'][1]='12'
        with self.assertRaises(ValueError):bind(self.pack)
        r['pins'][1]='14'
        self.pack['wire_contacts'].append(dict(owner=r['owner'],group_no=1))
        with self.assertRaises(ValueError):bind(self.pack)

    def test_untyped_motor_is_left_unresolved(self):
        self.model['resources']['UNIT']['article']='UNKNOWN'
        demand(self.model,self.pack)
        self.assertFalse(bind(self.pack)[0]['mapped'])
        self.assertFalse(self.pack['motor_contacts'])

    def test_zero_command_output_and_physical_drop_out(self):
        q=bind(self.pack)[0]
        def example(stop):
            return dict(id='w',duration=300,trace=[dict(t=0,delta={'RUN':1,'START':1}),
                dict(t=stop,delta={'START':0})])
        hit=observe(q,example(146),True)['pulses'][0]
        self.assertEqual(150,hit['ms'])
        self.assertTrue(hit['short'])
        self.assertFalse(observe(q,example(147),True)['pulses'][0]['short'])
        self.pack.update(scenarios=[example(2)])
        x=traces(self.pack)[0]
        self.assertEqual(x['mismatches'][0]['different'][0]['terminal'],0)
        self.assertFalse(x['judged'])
        self.assertEqual({'short_input':1},x['classes'])

    def test_end_of_file_is_not_a_loss(self):
        bind(self.pack)
        self.pack.update(scenarios=[dict(id='tail',duration=300,trace=[
            dict(t=0,delta={'RUN':1}),dict(t=300,delta={'TRIP':1})])])
        row=traces(self.pack)[0]
        self.assertEqual({'horizon':1},row['classes'])

    def test_power_loss_during_interruption(self):
        bind(self.pack)
        self.pack.update(scenarios=[dict(id='power',duration=300,trace=[
            dict(t=0,delta={'RUN':1,'TRIP':1}),dict(t=12,delta={'RUN':0,'TRIP':0})])])
        row=traces(self.pack)[0]
        self.assertEqual({'cut_by_supply':1},row['classes'])

    def test_alignment_is_not_full_gap_proof(self):
        from engine.panel_motor_io import context
        unit=dict(feedback={'open':'O','closed':'C','full_gap':'G'})
        trace=dict(trace=[dict(t=12,delta={'O':1}),dict(t=19,delta={'G':1}),dict(t=21,delta={'C':1})])
        self.assertEqual('unknown',context(unit,trace,0))
        self.assertEqual('gap_unknown',context(unit,trace,13))
        self.assertEqual('reported_open',context(unit,trace,19))
        self.assertEqual('contradiction',context(unit,trace,29))

    def test_jam_common_pole_changes_terminals_only(self):
        from engine.panel_motor_io import experiment
        q=bind(self.pack)[0]
        self.pack.update(scenarios=[dict(id='live',passed=True,duration=700,trace=[
            dict(t=0,delta={'RUN':1,'START':1}),dict(t=300,delta={'TRIP':1})])])
        item=experiment(self.pack,'live',300,q['contacts']['permit']['arm'],'group','hold')
        self.assertEqual(2,len(item['affected_contacts']))
        self.assertEqual({q['open'],q['close']},set(item['changed']))
        self.assertEqual(304,item['first']['t'])
        self.assertIsNone(item['matched_intent'])
        self.assertEqual(item['changed'],experiment(self.pack,'live',300,'REL.TRIP','device','hold')['changed'])
        self.assertFalse(item['approved'])
