"""Check source and repeated groups independently in a healthy operating point."""
from unittest import TestCase
import test_mcp
from engine.panel_service_sources import attach
from engine.panel_contact_ledger import load_rows


class SourceUse(TestCase):
    def test_local_group_has_the_same_label_as_the_unassigned_source(self):
        source=dict(owner='S',group=1,assignment='pickup',mechanical='nc',contacts=['S.1'],
                    pins=[[]],assigned=False,source='A')
        record=dict(signal='L',type='external',groups=1,uses=[source])
        row=dict(signal='L',numbered=False,**source)
        ledger=[row,dict(row,owner='K',numbered=True,pins=[['11','14']])]
        d=dict(input_demand=[record],contact_ledger=ledger)
        t=attach(d)
        self.assertEqual((t['local_only'],t['local_numbered'],t['missing'],t['numbered']),(1,1,1,0))
        self.assertEqual(t['by_type'],{'external':1})
        self.assertFalse(t['approval'])
        ledger[0]=dict(row,source='OTHER')
        self.assertEqual(attach(d)['conflicts'],1)

    def test_instrument_implements_formal_signal(self):
        source=dict(owner='S',group=2,kind='no',mechanical='no',contacts=['LED.1'],
             pins=[['21','24']],assigned=True,source='B',drive='OK',targets=['LED'])
        record=dict(signal='OK',type='monitor',groups=1,uses=[dict(source,assignment='direct')],fits=True)
        data=dict(input_demand=[record],group_usage=[source,dict(source,owner='K')],
            bodies=[dict(id='S',mechanism='meter'),dict(id='K',candidate='fanout')])
        data['contact_ledger']=load_rows(dict(inputs={},resources={}),data)
        self.assertEqual([r['primary']for r in data['contact_ledger']],[True,False])
        self.assertEqual(attach(data)['numbered'],1)

    def test_primary_contact_is_bound_by_instance_and_not_by_signal(self):
        from engine.panel_service_sources import trace_origins
        g=dict(owner='S',group=2,kind='no',contacts=['S.2'],matches=True,pins=[])
        v=dict(signal='LEVEL',groups=[g])
        a=dict(owner='S',group=2,contact='S.2',kind='no',signal='LEVEL',
            pins=[],conditional=False,reverse=False)
        intervals=[dict(case='FIRST',start=9,feed=[a,dict(a,owner='LOCAL')],back=[]),
                   dict(case='NEXT',start=9,feed=[dict(a,owner='LOCAL')],back=[])]
        d=dict(input_demand=[dict(source_groups=v)],
               service_energy=dict(coils=[dict(id='LAMP',periods=intervals)]))
        summary=trace_origins(d)
        self.assertEqual(summary['pickups_pending'],1)
        self.assertEqual(summary['groups_seen'],1)
        self.assertEqual(summary['conflicts'],0)
        self.assertEqual(g['pickups'][0]['case'],'FIRST')
        self.assertFalse(g['pickups'][0]['assigned'])
        a.update(pins=['14','11'],reverse=True)
        g.update(pins=[['11','14']])
        self.assertEqual(trace_origins(d)['groups_pending'],0)
        self.assertEqual(len(g['pickups']),1)
        a.update(contact='S.1')
        self.assertEqual(trace_origins(d)['conflicts'],1)
        self.assertEqual(v['in_path'],0)
