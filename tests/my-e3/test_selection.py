"""A full selection campaign. Every branch is generated from declared inputs."""
from test_projects import LocalCase, e, p
from engine import access, build


class Selector(LocalCase):
    def test_old_peak_is_not_a_pass_and_an_alternative_exists(self):
        spec=e.selector()
        p.new('Switch',spec)
        outcome=build.compile_project('Switch')
        self.assertEqual(outcome['status'],'passed')
        run=build.read_build('Switch')
        summary=run['summary']
        candidate=access.branch(run)
        self.assertIn('opposite',candidate['branches'])
        self.assertEqual(candidate['trigger']['selector'],'S.1')
        self.assertEqual(summary['progress']['count'],5)
        self.assertEqual(summary['progress']['connected'],len(summary['progress']['connections']))
        self.assertTrue(all(x['state']=='passed' for x in run['proof'].values()))
        self.assertNotIn('excluded',run['results']['coordination']['items'][0])
        old=[]
        seen=False
        for c in summary['candidates']:
            if not c.get('stages') or c.get('same_as'):continue
            s={k:run['results'][v] for k,v in c['stages'].items()}
            check=s['transfers'].get('switching')
            if check and check['violating'] and s['dc']['ok']:
                old.append(check['peak']['ma'])
                self.assertEqual(c['state'],'rejected')
                self.assertEqual(run['results'][c['proof']]['DC.1']['state'],'failed')
            limits=s['separation']
            if limits.get('witnesses') and limits.get('rules',{}).get('TS.1',{}).get('pulses'):
                seen=True
                self.assertEqual(c['state'],'rejected')
        self.assertTrue(any(203.7<peak<203.8 for peak in old))
        self.assertTrue(seen)
        lines=access.system('Switch',mode='switching',limit=1)
        self.assertEqual(lines['total'],4096)
        power=lines['power']
        self.assertEqual(power['violating'],0)
        self.assertTrue(162.6<power['peak']['ma']<162.7)
        bound=lines['bound']
        self.assertEqual(bound['status'],'bounded')
        self.assertEqual(bound['drop_pct'],10)
        self.assertAlmostEqual(bound['direct_ma'],(127.8+50)/.9,places=5)
        self.assertGreater(bound['reserve_ma'],3)
        self.assertTrue(any(c['state']=='open' and c['unverified']==['DC.1']
                            for c in summary['candidates']))
        self.assertGreater(power['points'],200000)
        self.assertEqual(access.system('Switch',mode='diagnosis')['warnings'],16)
        usage=access.progress('Switch',section='unit',output='READY')
        self.assertEqual(usage['bench']['fault_count'],16)
        self.assertEqual(usage['bench']['state_count'],8)
        first=run['results'][candidate['stages']['transfers']]
        self.assertEqual(first['warning_count'],0)
        self.assertEqual(first['count'],4032)
        self.assertEqual(first['switching']['peak']['start'],42)
        self.assertEqual(first['switching']['peak']['end'],47)
        self.assertEqual(first['switching']['peak']['at_us'],0)

    def test_only_the_input_skew_causes_an_overload(self):
        s=e.two()
        s['requirements'][0].update(text='Проверка модели 24 В, предел 20 мА при любом сочетании.')
        s['requirements'][0]['check'].update(limit_ma=20)
        s['requirements'][1]=e.row('INPUT','Два положения A и B.','inputs',signals=['A','B'])
        s['requirements'][3]=e.function('TWO','Второе положение','OUT2','B','alarm')
        s['logic']['OUT2']=e.definition('TWO','Выход II','B')
        s['requirements']+=[
            e.row('CHOICE','В установившемся состоянии ровно один вход.','selector',signals=['A','B']),
            e.row('GAP','Смещение входов до 0,5 мс.','separation',outputs=['OUT1'],
                  skew_us=500,tolerance_us=0,minimum_us=10)]
        s['settings']=dict(catalog=['MR1'],workers=1,budget=2)
        p.new('Overlap',s)
        result=build.compile_project('Overlap')
        sample=build.read_build('Overlap')
        pick=access.branch(sample)
        stage=sample['results'][pick['stages']['separation']]
        self.assertFalse(result['leader'])
        self.assertTrue(sample['results'][pick['stages']['dc']]['ok'])
        self.assertTrue(sample['results'][pick['stages']['transfers']]['switching']['ok'])
        self.assertEqual(stage['supply']['status'],'failed')
        self.assertEqual(sample['proof']['DC.1']['state'],'failed')
        trial=stage['supply']['experiment']
        self.assertTrue(trial['match'])
        self.assertTrue(23.98<trial['power']['peak']['ma']<24)
        self.assertEqual(trial['power']['profile'][1][0],500)
        self.assertLess(trial['power']['profile'][1][1],20)
        self.assertTrue(build.verify('Overlap')['match'])
