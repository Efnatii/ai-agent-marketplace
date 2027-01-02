"""Synthetic transducers, no document identifiers or project data."""
import unittest
from copy import deepcopy
from itertools import product
import test_mcp

from engine import formula as F
from engine.panel_control import parse
from engine.panel_technology import instruments,assignment_context,simplify_rail,validate


def laboratory():
    bank=dict(sensed_property={'A':'phase','B':'frequency'},platforms=[
        dict(function='three_phase_quality',requires=['phase','frequency'],power='measurement_only',
             grid='3L',part='instrument',mechanism='all',source='laboratory',pages='1',config={},
             ports=['P1','P2','P3'],outputs=[dict(common='1',no='2')],review=['delay'])])
    frame=dict(kind='monitor',observe='supply_quality',sensing='feed')
    m=dict(order=['X'],settings={},logic={'X':dict(role='monitor',domain='AC240',title='OK',
        expr='P & F & L',intent='L & (P & F)')},
        inputs={'P':dict(frame,contact_resource='phase'),'F':dict(frame,contact_resource='hz'),
                'L':dict(kind='supply',source='tap')},arcs=[('P','X'),('F','X'),('L','X'),('X','run')],
        resources={'phase':dict(article='A',id='phase'),'hz':dict(article='B',id='hz')},
        duties={'tap':dict(id='tap',phase='3L',service='feed',voltage_ref=True,**{'class':'premeasure'})})
    return m,{'L':dict(found=True)},bank


class Technology(unittest.TestCase):
    def test_isolated_measurement_supply_requires_matching_inputs(self):
        from engine.panel_technology import feedback_origins
        m=dict(settings={},logic={'MATCH':dict(expr='ON & ~GAP',role='monitor')},
               inputs={k:dict(kind='feedback',feedback_supply='SENSE') for k in ('ON','GAP')})
        sources={'SENSE':dict(pair=['XS','YS'],domain='DC24',found=True),
                 'WORK':dict(pair=['XW','YW'],domain='DC24',found=True)}
        eligible=lambda:feedback_origins(m,sources,{'MATCH':'WORK'})
        self.assertEqual(eligible()['MATCH']['power'],'SENSE')
        self.assertFalse(eligible()['MATCH']['confirmed'])
        m['inputs']['GAP']['feedback_supply']='WORK'
        self.assertFalse(eligible())
        m['inputs']['GAP']['feedback_supply']='SENSE'
        sources['SENSE']['pair'][1]='YW'
        self.assertFalse(eligible())
        sources['SENSE']['pair'][1]='YS'
        m['logic']['MATCH']['critical']=True
        self.assertFalse(eligible())

    def test_nested_position_condition_requires_live_reference(self):
        from engine.panel_technology import feedback_origins
        m=dict(settings={},logic={'POS':dict(expr='ON & ~OFF',role='monitor'),
                                  'READY':dict(expr='POS & AUX',role='monitor')},
               inputs={k:dict(kind='feedback',feedback_supply='MEASURE') for k in ('ON','OFF')})
        m['inputs']['AUX']=dict(kind='feedback',domain='DRY',sensing='CB')
        feed={k:dict(pair=[k+'a',k+'b'],domain='DC24',found=True) for k in ('MEASURE','USE')}
        def pick():
            return feedback_origins(m,feed,{'READY':'USE'},cascade=True)
        self.assertFalse(feedback_origins(m,feed,{'READY':'USE'}))
        self.assertEqual(pick()['READY']['power'],'MEASURE')
        self.assertEqual(pick()['READY']['passive'],['AUX'])
        m['logic']['READY']['expr']='POS | AUX'
        self.assertFalse(pick())
        m['logic']['READY']['expr']='POS & AUX'
        m['logic']['POS']['critical']=True
        self.assertFalse(pick())

    def test_supply_is_a_gate_only_for_its_own_path(self):
        for text in ['L & A','(L & B) | (~L & C)','L | (B & C)','L & ~L','A & B']:
            notes=[]
            tree=parse(text)
            chosen=simplify_rail('pilot',dict(role='indicator'),'L',tree,dict(L=dict(found=True)),notes)
            for bits in product([False,True],repeat=4):
                env=dict(zip('LABC',bits))
                self.assertEqual(env['L'] and F.ref(tree,env),env['L'] and F.ref(chosen,env))
            if text=='L & A':self.assertEqual(chosen,'A')
            self.assertEqual(simplify_rail('pilot',dict(critical=True),'L',tree,dict(L=dict(found=True)),[]),tree)
            self.assertEqual(simplify_rail('pilot',dict(role='permit'),'B',tree,{},[]),tree)

    def test_builtin_has_source_and_finite_contacts(self):
        m,feed,bank=laboratory()
        saved=deepcopy(m)
        proposed=instruments(m,feed,bank)
        self.assertEqual(set(proposed),{'X'})
        self.assertFalse(proposed['X']['physical_confirmed'])
        act=assignment_context(m,dict(instruments=proposed))
        self.assertEqual(m,saved)
        row=act['resources'][act['inputs']['X']['contact_resource']]
        self.assertEqual(row['require']['groups'],1)
        self.assertFalse(row['verified'])
        for bits in product([False,True],repeat=3):
            values=dict(zip('PFL',bits))
            self.assertEqual(all(values[t] for t in proposed['X']['inputs']),F.ref(parse(m['logic']['X']['intent']),values))

    def test_lookalikes_are_rejected(self):
        for change in (
                lambda m: m['logic']['X'].update(intent='P | L | F'),
                lambda m: m['logic']['X'].update(expr='~P & F & L'),
                lambda m: m['logic']['X'].update(critical=True),
                lambda m: m['resources']['phase'].update(article='B'),
                lambda m: m['arcs'].append(('P','other')),
                lambda m: m['inputs']['F'].update(sensing='elsewhere'),
                lambda m: m['duties']['tap'].update(phase='1L')):
            m,feed,bank=laboratory()
            change(m)
            self.assertEqual(instruments(m,feed,bank),{})
        for choice in [dict(wire='direct'),['gate'],['instrument','instrument']]:
            with self.assertRaises(ValueError):validate(choice)
