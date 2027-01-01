"""Boundary realization from an interface declaration, separate from receiver approval."""
import copy
from unittest import TestCase
import test_mcp
from engine.panel_dry_ports import inspect,isolate


def example(expr='OK'):
    q=dict(title='Команда',behavior='comb',role='permit',domain='DC24',supply='P',refs=['R'])
    d=dict(inputs=dict(P=dict(kind='supply',domain='DC24')),logic=dict(OK=dict(q,expr='READY'),
                 READY_OUT=dict(q,expr=expr,target='B')),
           external={'B':dict(direction='out',medium='dry contact',expression='READY_OUT',refs=['R'])})
    return d


def compile_pair(d):
    return isolate(d,{'U':{'functions':sorted(d['logic'])}},{'logic.READY_OUT':['U']})


class Dry(TestCase):
    def test_comparison_requires_new_local_evidence(self):
        from engine.panel_compare import operation,changed_criteria
        q=dict(id='OUT',isolated=True,confirmed=False,source='u',end='v',supply='DRY',
               contacts=['P'],issues=[])
        case=dict(results=dict(service_pairs=dict(rows=[q])))
        k='diagnosis.service_pairs.OUT'
        self.assertEqual(operation(case),({k},{},set()))
        q['contacts']=[]
        self.assertEqual(operation(case),(set(),{},{k}))
        old=dict(modules=[dict(external=[dict(id='OUT',expression='CMD')])])
        new=dict(modules=[dict(external=[dict(id='OUT',expression='B')])])
        self.assertEqual(changed_criteria(old,new),{k})
        self.assertFalse(changed_criteria(old,old))

    def test_reuse_powered_request(self):
        d=example()
        raw=d['logic']['READY_OUT']
        plan=compile_pair(d)
        self.assertEqual(plan[0]['driver'],'OK')
        self.assertEqual(plan[0]['proof'],'unsat')
        self.assertNotIn('supply',d['logic']['READY_OUT'])
        self.assertEqual(raw['supply'],'P')
        self.assertEqual(len(d['logic']),2)

    def test_add_local_driver_and_preserve_feedback(self):
        d=example('OK | KEY')
        d['logic']['FEEDBACK']=dict(d['logic']['OK'],expr='READY_OUT & ~READY_OUT2',intent='~READY_OUT2 & READY_OUT')
        plan=compile_pair(d)
        k=plan[0]['driver']
        self.assertTrue(plan[0]['derived'])
        self.assertEqual(d['logic']['FEEDBACK']['expr'],k+' & ~READY_OUT2')
        self.assertEqual(d['logic']['FEEDBACK']['intent'],'~READY_OUT2 & '+k)
        self.assertEqual(d['logic'][k]['supply'],'P')
        self.assertEqual(d['logic']['READY_OUT']['expr'],k)
        self.assertNotIn('target',d['logic'][k])

    def test_unassigned_binary_experiment(self):
        from engine.panel_authority import pin_policy
        from engine.panel_synthesis import validate
        q=example('OK | KEY')
        port=q['external']['B']
        port.update(confirmed=False,medium='binary permit')
        prior=copy.deepcopy(port)
        apply=lambda: isolate(q,{'U':{'functions':['OK','READY_OUT']}},{'logic.READY_OUT':['U']},
                                permits=['READY_OUT'])
        proposal=apply()[0]
        self.assertEqual(port,prior)
        self.assertEqual(proposal['proof'],'unsat')
        self.assertFalse(proposal['hypothesis']['numeric_setpoint'])
        self.assertFalse(proposal['hypothesis']['confirmed'])
        with self.assertRaises(ValueError):pin_policy({},{'synthesis':{'permit_pairs':True}})
        with self.assertRaises(ValueError):validate(dict(permit_pairs=True,isolated_outputs=True))

    def test_keep_declared_voltage_protocol_and_confirmed_ports(self):
        for attrs in (dict(medium='24 В'),dict(medium='Modbus RTU'),dict(confirmed=True),
                      dict(remote='bus'),dict(direction='in')):
            q=example()
            port=q['external']['B']
            port.update(confirmed=False,medium='дискретное разрешение')
            port.update(attrs)
            old=copy.deepcopy(q)
            with self.assertRaises(ValueError):
                isolate(q,{}, {},permits=['READY_OUT'])
            self.assertEqual(old,q)

    def test_no_inference_from_title(self):
        d=example()
        d['external']['B']['medium']='voltage'
        self.assertEqual(compile_pair(d),[])
        d=example()
        d['logic']['READY_OUT']['load_ma']=120
        self.assertEqual(compile_pair(d),[])

    def test_pair_and_contact_are_both_required(self):
        m=example()
        compile_pair(m)
        w=dict(id='p',output='READY_OUT',drive='OK',kind='no',supply='DRY',owner='K',
               group_no=1,pins=['11','14'],left='a',right='b')
        d=dict(wire_contacts=[w],
            bodies=[dict(id='K',article='unit',groups=[['11','12','14']],pins=['p'])],
            circuits=[dict(signal='READY_OUT',source='a',request='b',proof=True,kind='dry',
                         points=['p'],supply='DRY',closed_supply=True)])
        self.assertTrue(inspect(m,d)['rows'][0]['isolated'])
        self.assertFalse(inspect(m,d)['rows'][0]['confirmed'])
        other=copy.deepcopy(d)
        other['wire_contacts'].append(dict(w,id='aux',output='LOCAL',supply='P',left='v',right='r'))
        self.assertIn('group',inspect(m,other)['rows'][0]['issues'])
        d['supply_map']={'DC':{'pair':['a','0']}}
        self.assertIn('shared',inspect(m,d)['rows'][0]['issues'])
