"""Checks on real terminal numbers and counterexamples at switching instants."""
from copy import deepcopy
from test_projects import LocalCase, e, p
from engine import access,build,examples,ledger,unit


class UnitTests(LocalCase):
    def sample(self):
        s=e.two()
        s['settings']=dict(workers=1,budget=2)
        p.new('Desk',s)
        build.compile_project('Desk')
        r=build.read_build('Desk')
        q=access.branch(r)
        m=ledger.prepare(r['editor']['intent'])
        return m,r,r['results'][q['pack']]['net'],r['results']['formal']['rows']

    def test_stand_reads_pins_and_physical_path(self):
        m,r,net,rows=self.sample()
        cfg=unit.cut(m,net,rows,'OUT1')
        normal=unit.bench(cfg)
        self.assertTrue(normal['ok'])
        self.assertEqual(normal['state_count'],2)
        self.assertEqual(normal['traces'][1]['path'],['OUT1.1'])
        for column,bad in [('pins',['11','12']),('coil',['IN.B','0V']),('right','LOST')]:
            sample=deepcopy(cfg)
            sample['groups'][0][column]=bad
            self.assertFalse(unit.bench(sample)['ok'])
        sample=deepcopy(cfg)
        sample['cases'].append(((True,),False,()))
        self.assertIn('unit_input_missing',[q['reason']for q in unit.bench(sample)['issues']])

    def test_isolated_region_and_no_invalid_reuse(self):
        m,r,net,rows=self.sample()
        other=deepcopy(net)
        q=next(x for x in other['contacts']if x['owner']=='OUT1')
        q['left']='OTHER_LINE'
        self.assertEqual(unit.cut(m,net,rows,'OUT2'),unit.cut(m,other,rows,'OUT2'))
        self.assertNotEqual(unit.cut(m,net,rows,'OUT1'),unit.cut(m,other,rows,'OUT1'))
        self.assertFalse(unit.bench(unit.cut(m,other,rows,'OUT1'))['ok'])
        with self.assertRaises(ValueError):
            access.progress('Desk',section='unit',output='UNKNOWN')
        self.assertTrue(access.progress('Desk',section='unit',output='OUT2')['bench']['ok'])

    def test_current_is_applied_before_movement(self):
        self.sample()
        items=access.system('Desk',mode='switching')['items']
        energize=next(k for k in items if k['start']==0 and k['end']==1)
        release=next(k for k in items if k['start']==1 and k['end']==0)
        self.assertEqual(energize['points'][0][0],0)
        self.assertGreater(energize['points'][0][1],0)
        self.assertGreater(energize['points'][-1][1],energize['points'][0][1])
        self.assertGreater(release['points'][0][1],0)
        self.assertEqual(release['points'][-1][1],0)

    def test_opposite_has_to_be_explicit(self):
        s=examples.selector()
        self.assertIn('opposite',s['settings']['passes'])
        self.assertNotIn('opposite',ledger.DEFAULT_SETTINGS['passes'])
