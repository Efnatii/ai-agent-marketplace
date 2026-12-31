from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_contact_paths import incidences, inspect
from engine.panel_contact_options import expand
from engine.panel_economy import economics


class Conductors(unittest.TestCase):
    def test_articulation_loop_is_not_a_sink_and_parallel_contacts_are_alternatives(self):
        edges=[dict(id=q,left=s,right=t) for q,s,t in (
            ('required','S','A'),('parallel1','A','B'),('parallel2','A','B'),
            ('short','B','C'),('long1','B','D'),('long2','D','C'),
            ('last','C','OUT'),('dead','C','V'),('loop','V','W'),('loop2','W','C'))]
        self.assertEqual(incidences(edges,'S','OUT'),dict(required=True,parallel1=False,
            parallel2=False,short=False,long1=False,long2=False,last=True))
        self.assertEqual(incidences(edges,'S','OTHER'),{})

    @staticmethod
    def series():
        rating=dict(domain='DC24',min_v=20,max_v=26,continuous_ma=30,break_ma=15,make_ma=50)
        rows=[dict(mode='direct',domain='DC24',source='P',contacts=[key],rating=rating) for key in ('A','B')]
        data=dict(wire_contacts=[dict(id='A',left='P',right='MID'),dict(id='B',left='MID',right='END')],
           circuits=[dict(signal='X',request='END',source='P',closed_supply=True,supply='P',
                     back='N',points=['A','B']),dict(signal='Y',request='P',source='P',points=[],supply='P')],
           coils=[dict(id='K',start='END',back='N',supply='P')],
           power_components=[dict(id='K',signal='X',kind='coil',ma=11,pickup_ma=25,pickup_ms=12,supply='P'),
                             dict(id='L',signal='X',kind='load',ma=6,pickup_ma=10,pickup_ms=7,supply='P')])
        return data,rows

    def test_all_series_contacts_see_full_load_and_direct_taps_are_not_orphans(self):
        data,rows=self.series()
        result=inspect(data,rows)
        self.assertEqual(result['by_method'],dict(series=2))
        self.assertFalse(result['without_path'])
        self.assertEqual(result['direct'][0]['signal'],'Y')
        for q in rows:
            self.assertEqual(q['paths']['consumers'],['K','L'])
            self.assertEqual(q['paths']['nominal_ma'],17)
            self.assertEqual(q['paths']['peak_ma'],35)
            self.assertEqual(q['load']['issues'],['break'])
            self.assertFalse(q['load']['within'])

    def test_missing_peak_is_not_zero_or_success(self):
        data,rows=self.series()
        data['power_components'][0].pop('pickup_ms')
        rows[0]['rating']['break_ma']=30
        inspect(data,rows)
        self.assertIsNone(rows[0]['paths']['peak_ma'])
        self.assertIsNone(rows[0]['load']['within'])
        self.assertEqual(rows[0]['paths']['missing_peak'],['K'])

    def test_load_behind_control_module_is_not_a_direct_consumer(self):
        data,rows=self.series()
        data['circuits'][0]['behavior']='hold'
        inspect(data,rows)
        self.assertEqual(rows[0]['paths']['kind'],'port')
        self.assertIn('command_port',rows[0]['paths']['unknown'])
        self.assertFalse(rows[0].get('load'))

    def test_external_dry_contact_and_return_mismatch_stay_open(self):
        data,rows=self.series()
        c=data['circuits'][0]
        c.update(supply='DRY',closed_supply=False)
        inspect(data,rows)
        self.assertEqual(rows[0]['paths']['unknown'],['external_load'])
        data,rows=self.series()
        data['coils'][0]['back']='foreign'
        inspect(data,rows)
        self.assertIsNone(rows[1]['paths']['nominal_ma'])
        self.assertIn('different_return',rows[1]['paths']['unknown'])

    def test_parallel_upper_bound_is_not_a_switching_approval(self):
        data,rows=self.series()
        data['wire_contacts'][0]['right']='END'
        data['wire_contacts'][1]['left']='P'
        inspect(data,rows)
        self.assertEqual(rows[0]['paths']['kind'],'envelope')
        self.assertEqual(rows[0]['paths']['nominal_ma'],17)
        self.assertFalse(rows[0].get('load'))

    def test_counts_only_installed_coils_and_deduplicates_bodies(self):
        q=dict(id='K',candidate='RU',capacity=2,assigned=1)
        data=dict(bodies=[q,dict(q),dict(id='S',capacity=2,assigned=2)],
                  group_usage=[dict(owner='K'),dict(owner='S')],
                  coils=[dict(id='K',domain='DC24',supply='P',ma=15)])
        p=economics(data,dict(costs=dict(RU=25),price_basis='lot',currency='USD'))
        self.assertEqual([p[k] for k in ('cases','source_records','primary_records','spare','case_cost','installed_groups','contact_groups')],
                         [1,3,1,1,25,1,2])
        data['coils'].append(dict(id='unknown',domain='DC24',supply='P',ma=1))
        self.assertIsNone(economics(data,dict(costs=dict(RU=25),price_basis='lot',currency='USD'))['case_cost'])

    def test_timer_buffer_is_counted_once_and_awaits_confirmation(self):
        from engine.panel_timerbuffer import attach
        p=dict(eligible=True,rail='P',pair=['L','N'],ma=5,source='mock',article='sample',scope='mock',
               make_ms=10,open_ms=5)
        cells=[dict(id='CELL',signal='Q',device=dict(buffer=p),ports=[{}],pair=['P','N'],output='X',refs=['R'])]
        pack=dict(coils=[],bodies=[],allocation=dict(bodies=0,catalogue=0,repeaters=0),
                  coil_power=[],cell_plan=cells,group_usage=[])
        attach(pack,cells)
        self.assertEqual(pack['allocation']['unconfirmed'],1)
        self.assertEqual(economics(pack,{})['installed_groups'],1)
        pack['group_usage'].append(dict(owner='K.BUF.Q'))
        self.assertEqual(economics(pack,{})['installed_groups'],1)
        self.assertEqual(economics(pack,{})['buffer_groups'],0)

    def test_other_voltage_and_other_function_cannot_cover_a_changeover(self):
        co=[['11','12','14']]
        no=[['11',None,'14'],['21',None,'24']]
        items=[('A','P','F',co),('B','P','F',no),('C','Q','F',co),('D','P','G',co)]
        data=dict(bodies=[dict(id=key,groups=g) for key,v,f,g in items],
                  switches=[dict(key='P.F',options=[dict(count=2)],required=dict(no=1,co=1))])
        rows=[dict(id=k,key=v+'.'+f,source=v,signal=f,target='Bus',basis_type='wire',
                    assignment_matches=True,spare=1) for k,v,f,g in items]
        expand(data,rows)
        obs=rows[0]['substitution']
        self.assertFalse(obs['repack'])
        self.assertEqual(obs['within'],['B'])
        self.assertEqual(obs['shortage']['co'],1)
        self.assertEqual(obs['excluded'][0]['reason'],'source')
        self.assertEqual(obs['same_drive'],2)
        data['bodies'][1]['groups']=co+no
        expand(data,rows)
        self.assertTrue(rows[0]['substitution']['repack'])
        self.assertIsNone(rows[0]['substitution']['purchase_saving'])
