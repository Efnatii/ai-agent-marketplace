from unittest import TestCase
from itertools import product
import test_mcp
from engine import formula as F
from engine.panel_release_feed import without,audit
from engine.panel_power import power


def fixture():
    def duty(name,kind,zone='MEASURE_SEC_NE',phase='3L',mode='line',**other):
        return dict({'class':kind},title=name,id=name,zone=zone,phase=phase,refs=['GRID'],mode=mode,
                    domain='AC415' if phase=='3L' else 'AC240',**other)
    duties=[duty(n,'entry',z,poles=4,amps=16)for n,z in (('PRIMARY','SEC_NE'),('AUX','C'))]
    duties.extend([duty('VOLT','premeasure',service='PRIMARY',voltage_ref=True),
                   duty('PHASE','premeasure',service='PRIMARY',mode='sync'),
                   duty('GUARD','release',service='PRIMARY',phase='L2',mode='release')])
    return dict(resources={},duties={d['id']:d for d in duties},logic={'COIL':dict(target='PRIMARY',strategy='undervoltage_hold')},
                inputs={'SENSE':dict(default=True),'Y':dict(default=True)})


class DedicatedRelease(TestCase):
    def test_only_entire_positive_term_is_lifted(self):
        old=F.parse('(~CUT & Y) & (A | ~C)')
        new=F.parse(without('(~CUT & Y) & (A | ~C)','Y'))
        for bits in product((False,True),repeat=4):
            env=dict(zip(('CUT','C','A','Y'),bits))
            self.assertEqual(F.ref(old,env),env['Y'] and F.ref(new,env))
        for bad in ('A | Y','~Y & A','Y & (Y | A)','Y & Y','Y'):
            with self.assertRaises(ValueError):without(bad,'Y')

    def test_reject_other_input_or_absent_phase(self):
        for key,z in [('service','AUX'),('zone','MEASURE_D'),('phase','DC')]:
            m=fixture()
            m['duties']['GUARD'][key]=z
            with self.assertRaises(ValueError):power(m,banks=[])

    def test_independent_failures_on_generated_conductors(self):
        m=fixture()
        net=power(m,banks=[])
        ports={q['id']:q['conductors']for q in net['ports']}
        for correct in (False,True):
            source=ports['GUARD'][0] if correct else ports['VOLT'][1]
            circuit=dict(signal='COIL',source=source,request='LOAD',reset=None,back='GRID.SEC_NE.N',
                         supply='Y' if correct else 'SENSE',branches={'SET':['H']})
            contact=dict(id='H',owner='KEY',drive='CUT' if correct else 'Y',left=source,
                         right='LOAD',kind='nc'if correct else 'no')
            pack=dict(circuits=[circuit],coils=[],supply_map={},wire_contacts=[contact],network=net,
                      instrument_channels=[] if correct else [dict(role='undervoltage_coil',duty='PRIMARY',signal='Y')],
                      scenarios=[dict(id='RUN',trace=[dict(t=0,delta={'COIL':True,'CUT':False})])])
            row,=audit(m,pack)
            self.assertEqual(len(row['tests']),8)
            self.assertEqual(row['consistent'],correct)
            bad=[(v['live'],v['meter_ok'],v['release_ok'])for v in row['tests']if not v['passed']]
            self.assertEqual(bad,[]if correct else [(True,False,True)])
