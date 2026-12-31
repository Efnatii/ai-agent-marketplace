from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_mount import validate,read
from engine.panel_faults import accounting
from engine.panel_release import equipment

def demand(kind='switch'):
    model=dict(external={},logic={},inputs={'HEALTH':dict(kind=kind,title='Status',refs=[])})
    source=dict(id='T',driver='HEALTH')
    spec=dict(signal='HEALTH',available={'no':1},factory_capacity={'nc':1},sense='released')
    pack=dict(bodies=[source],input_mechanisms=[spec],coils=[],wire_contacts=[],
              repeaters=[dict(signal='HEALTH',id='T',after='Z',gate='no',mechanical='nc',
                              origin='P',assigned=True,confirmed=False)])
    return accounting(model,pack)['input_demand'][0]


class ContactScope(unittest.TestCase):
    def test_logical_uses_do_not_overwrite_factory(self):
        r=demand()
        self.assertEqual((r['demand'],r['available']),({'no':1},{'no':1}))
        self.assertEqual((r['physical_demand'],r['factory_capacity']),({'nc':1},{'nc':1}))
        self.assertTrue(r['fits'])
        self.assertFalse(r['verified'])
        self.assertFalse(r['uses'][0]['assigned'])

    def test_telemetry_needs_no_invented_mechanism(self):
        row=demand('telemetry')
        self.assertEqual(row['demand'],{'no':1})
        self.assertEqual([row[k]for k in ('available','fits','factory_capacity','physical_demand')],[None]*4)

    def test_legacy_recount_still_detects_a_change(self):
        new=demand()
        old=dict(new,physical_demand={'no':1})
        def build(r):return dict(results=dict(input_demand=[r]))
        self.assertFalse(equipment(build(old),build(new))[0]['changed'])
        rewired=dict(new,uses=[dict(new['uses'][0],mechanical='no')])
        self.assertTrue(equipment(build(old),build(rewired))[0]['changed'])
        self.assertEqual(old['physical_demand'],{'no':1})

    def test_full_and_fragmented_rails(self):
        q=dict(rails_mm=[30,50],rail_labels=['A','B'],rails_source='Rev 2',gap_mm=2,
               occupied=[dict(row=i,from_mm=a,to_mm=b,reason='supply',source='Rev 2')
                          for i,a,b in [(1,0,30),(2,20,30)]])
        validate(q)
        d=dict(bodies=[dict(id=str(n),mm=15)for n in range(3)],coils=[dict(id=str(n))for n in range(3)])
        ok,r=read(q,d)
        self.assertIs(ok,False)
        p=r['packing']
        self.assertEqual([p[k]for k in ('gross_mm','blocked_mm','available_mm','need_lower_mm','shortage_lower_mm')],
                         [80,40,40,47,7])
        self.assertEqual(p['rows'],[])
        self.assertEqual([x['label']for x in p['rails']],['A','B'])
        self.assertEqual((len(p['rails'][0]['free']),len(p['rails'][1]['free'])),(0,2))
        self.assertFalse(p['construction_approval'])

    def test_rail_labels_need_one_per_row(self):
        for labels in (['X'],['X','x '],['A','B','C']):
            with self.assertRaises(ValueError):validate(dict(rails_mm=[50,40],rail_labels=labels))
