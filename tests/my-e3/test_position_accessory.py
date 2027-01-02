"""A closed indication needs its own contact if the command has another feed."""
from unittest import TestCase
from copy import deepcopy
import test_mcp
from engine.panel_position_group import KITS, select, group, channels, FACTS
from engine.panel_service_outcomes import measurements
from engine.panel_campaign import module_edits,restore_modules,checked_edits


class SavedTrial(TestCase):
    def test_mapped_expression_requires_every_consumer(self):
        root=dict(kind='inline',signal='S',consumers=['A','B'],status='inline',passed=None,uses_proved=True)
        a=dict(kind='poles',signal='A',closed=True,status='unsat',passed=True)
        b=dict(a,signal='B')
        def proved(*rows):
            return next(measurements(dict(transfer_proof=dict(rows=list(rows)))))[1]
        self.assertIs(proved(root,a,b),True)
        self.assertIsNone(proved(root,a))
        self.assertIsNone(proved(root,a,dict(b,closed=False)))
        self.assertIsNone(proved(dict(root,consumers=[]),a,b))
        self.assertIsNone(proved(dict(root,uses_proved=False),a,b))

    def test_reopen_device_and_its_groups(self):
        old=dict(modules=[dict(logic={'CMD':{'expr':'P0'}},inputs={},
                               resources=[dict(id='C0',article='A'),dict(id='C1',article='A')])])
        changed=deepcopy(old)
        part=changed['modules'][0]
        part['resources'][0].update(article='B', contact_sets=[dict(common='11',no='14')])
        part['logic']['CMD']['expr']='P1'
        diff=checked_edits(old,changed)
        self.assertEqual(set(diff['0']['resources']),{'C0'})
        opened=deepcopy(old)
        restore_modules(opened,diff)
        self.assertEqual(opened,changed)
        opened['modules'][0]['resources'][0]['article']='D'
        self.assertEqual(diff['0']['resources']['C0']['article'],'B')
        self.assertEqual(old['modules'][0]['resources'][0]['article'],'A')
        part['resources'].reverse()
        with self.assertRaisesRegex(Exception,'порядок'):
            module_edits(old,changed)
        dropped=deepcopy(old)
        dropped['modules'][0]['logic'].pop('CMD')
        with self.assertRaisesRegex(Exception,'восстановить'):
            checked_edits(old,dropped)


def assembly():
    kit=KITS[0]
    actuator=dict(breaker_model=kit['models'][0],drive_resource='ACT')
    m=dict(duties=dict(SW=actuator),resources={},
           inputs=dict(CTL=dict(kind='supply',domain='AC220IT'),MOTOR=dict(kind='supply',domain='AC240')),
           logic=dict(DROP=dict(role='trip',target='SW',strategy='open',supply='MOTOR',expr='A & P0')))
    for j,role in enumerate(kit['roles']):
        key='P'+str(j)
        part='C'+str(j)
        m['inputs'][key]=dict(kind='feedback',contact_resource=part,observe=role,sensing='SW',
                             feedback_supply='CTL',domain='DRY',state='pending')
        m['resources'][part]=dict(category='feedback',article=kit['was'],limits=dict(groups=1),
            verified=False,contact_sets=[group(kit['poles'][j])],
            require=dict(model=actuator['breaker_model'],kind=role,mount=kit['mount'],duty='SW',groups=1))
    return m


class Accessory(TestCase):
    def test_catalog(self):
        m=assembly()
        self.assertEqual(select(m,'SW')[2:],('CTL','MOTOR','DROP'))
        for bucket,k,extra in [('inputs','P1',dict(state='verified')),('inputs','P0',dict(feedback_supply='MOTOR')),
                               ('duties','SW',dict(breaker_model='other')),
                               ('resources','C0',dict(verified=True)),
                               ('resources','C1',dict(contact_sets=[dict(common='F11',no='F14')]))]:
            z=deepcopy(m)
            z[bucket][k].update(extra)
            with self.assertRaises(ValueError):select(z,'SW')

    def test_separate_returns(self):
        m=assembly()
        m['resources']['C0']['source']=FACTS
        cfg=dict(signal='P0',card='C0',policy='auto',verified=False,article='357155',
                 slots=[dict(number=1,pins=['F11','F12','F14']),dict(number=2,pins=['F31','F32','F34'])])
        legs=[dict(supply='CTL',load='ALERT',kind='no'),dict(supply='MOTOR',load='DROP',kind='no')]
        rails=dict(CTL=dict(domain='AC220IT',found=True,pair=['x','y']),
                   MOTOR=dict(domain='AC240',found=True,pair=['u','v']))
        direct,rest,primary,second=channels(m,rails,cfg,'CTL',legs)
        self.assertFalse(direct)
        self.assertEqual(primary['pins'][0],'F11')
        self.assertEqual(second['MOTOR']['pins'][2],'F34')
        self.assertEqual(second['MOTOR']['loads'],['DROP'])
        self.assertFalse(second['MOTOR']['approved'])
        rails['MOTOR']['pair'][1]='y'
        with self.assertRaises(ValueError):channels(m,rails,cfg,'CTL',legs)

    def test_stalled_transfer_is_addressable(self):
        row=dict(kind='poles',signal='DROP',status='sat',passed=False,
                 counterexample={'CTL':False,'P0':True},when=dict(terms=[dict(input='P0',supply='CTL')]))
        key,match,issue=next(measurements(dict(transfer_proof=dict(rows=[row]))))
        self.assertFalse(match)
        self.assertEqual(key,'nominal.transfer.DROP')
        self.assertEqual(issue['first']['false_rails'],['CTL'])
        self.assertEqual(set(issue['signals']),{'DROP','CTL','P0'})
        row.update(status='unknown')
        self.assertIsNone(next(measurements(dict(transfer_proof=dict(rows=[row]))))[1])
