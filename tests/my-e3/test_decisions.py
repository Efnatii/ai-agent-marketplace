"""Regression checks for causality, infeasibility and version-specific evidence."""
from copy import deepcopy
from unittest.mock import patch
from test_projects import LocalCase, e, p
from engine import access, acceptance, build, comparator, feasibility, iteration, ledger, library, timer


class Admission(LocalCase):
    def test_reject_before_topology_or_any_simulator(self):
        for n,rule,expected in [
            ('too narrow',dict(width_mm=5),'width_floor'),
            ('too weak',dict(limit_ma=2),'current_floor'),
        ]:
            s=e.two()
            s['requirements'][0]['check'].update(rule)
            p.new(n,s)
            with patch('engine.recipes.requests',side_effect=AssertionError), \
                 patch('engine.trials.check',side_effect=AssertionError):
                a=build.compile_project(n)
            self.assertEqual(a['attempts'],0)
            self.assertTrue(a['stopped_before_search'])
            self.assertEqual(a['conflicts'][0]['reason'],expected)
            self.assertFalse(a['functions'])
            self.assertEqual(build.read_build(n)['proof']['DC.1']['state'],'failed')

    def test_time_and_analogue_infeasible_before_iteration(self):
        s=e.demo()
        s['settings']={'timer':{'RUN':dict(ms=[140,155],policies=['run'],priority=[1],objective='margin')}}
        next(q for q in s['requirements'] if q['id']=='AN.1')['check']['noise']=20
        p.new('no domain',s)
        with patch('engine.matrix.timer_run',side_effect=AssertionError), \
             patch('engine.matrix.band',side_effect=AssertionError):
            r=build.compile_project('no domain')
        self.assertTrue(r['stopped_before_search'])
        self.assertEqual({q['reason'] for q in r['conflicts']},{'timer_domain','sensor_domain'})
        proof=build.read_build('no domain')['proof']
        self.assertEqual([proof[k]['state'] for k in ['T.1','AN.1']],['failed','failed'])

    def test_exact_affine_windows_against_independent_event_enumeration(self):
        for changes in [{},{'min_ms':158},{'gap_max_ms':278},{'tol_ms':10},{'first_ms':[3,8]}]:
            c=dict(timer.DEFAULT,**changes)
            f=feasibility.timing_window(dict(ref='TIME',limits=c),{})
            found={r['key'] for r in timer.all_timing(c,batch=False) if r['ok']}
            math={f"{r['policy']}-1-{d}"for r in f['alternatives']for d in range(r['low'],r['high']+1)}
            self.assertEqual(math,found)
            self.assertEqual(f['count'],len(found))
        forced={'priority':[0]}
        self.assertEqual(feasibility.timing_window(dict(ref='TIME',limits=timer.DEFAULT),forced)['count'],0)

    def test_hysteresis_band_matches_exhaustive_search(self):
        for n in range(12):
            c=dict(e.sensor()['check'],noise=n,ref='A')
            for x in range(4):
                c.update(tolerance=x)
                self.assertEqual(feasibility.sensor_window(c,{})['ok'],comparator.analogue(c)['ok'])

    def test_pin_cards_and_reject_reuse_of_owner_identity(self):
        p.new('set',e.two())
        m=ledger.prepare(p.read('set')[1]['intent'])
        original=deepcopy(m['lib'])
        with patch.object(library,'DEFAULTS',[]):
            self.assertEqual(original,ledger.prepare(p.read('set')[1]['intent'])['lib'])
        self.assertTrue(access.catalog('set')['frozen'])
        self.assertEqual(original['F41']['groups'],[['11','12','14']])
        s=e.two()
        s['cards']=[dict(original['P1'],mm=1)]
        with self.assertRaises(ValueError):p.new('collision',s)

    def test_loss_restore_and_frozen_baseline(self):
        p.new('plate',dict(e.two(),settings={'workers':1}))
        a=build.compile_project('plate')
        p.propose('plate',1,'test no room',settings={'width_mm':1})
        b=build.compile_project('plate')
        self.assertEqual(b['delta']['lost'],['OUT1','OUT2'])
        self.assertEqual(b['delta']['gained'],[])
        self.assertFalse(b['delta']['fixed'])
        p.propose('plate',2,'restore',settings={'width_mm':100})
        build.compile_project('plate',1)
        c=build.compile_project('plate')
        self.assertEqual(c['delta']['gained'],['OUT1','OUT2'])
        self.assertEqual(c['delta']['lost'],[])
        self.assertEqual(build.read_build('plate')['summary']['baseline']['build'],b['build'])
        self.assertTrue(build.verify('plate')['verified'])
        self.assertTrue(build.verify('plate',a['build'])['match'])

    def test_inherited_and_new_failures_not_merged(self):
        def snap(i,present,bad,passed):
            return dict(id=i,complete=present,count=len(present),problems=bad,requirements=passed,
                        functions={k:dict(assumptions='s') for k in 'ABC'},open=['F0'])
        x=acceptance.delta(snap('1','AB',['F1','F2'],['F3']),snap('2','AC',['F1','F3'],['F2']))
        self.assertEqual([x[k]for k in ('stable','gained','lost','unchanged_issues','fixed','broken','pending')],
                         [['A'],['C'],['B'],['F1'],['F2'],['F3'],['F0']])


class CausalBudget(LocalCase):
    def setUp(self):
        super().setUp()
        self.history=iteration.Policy('fixed')

    def design(self,i,logic='l',time='t',other='X'):
        source=dict(names=['A'],logic=logic,groups='g',time=time)
        return dict(id=i,schema=i,inputs=i),{'A':source,'B':dict(source,time=other)}

    def failure(self,i,measure,time):
        c,d=self.design(i,time=time)
        self.history.observe(c,d,[iteration._issue('screen','A',measure)])

    def test_same_cause_and_two_bad_trials(self):
        self.failure('one',[2,9],'t')
        q=self.history.screen(*self.design('unrelated',other='Y'))
        self.assertEqual(q['reason'],'same_cause')
        self.assertEqual(self.history.screen(*self.design('two',time='t2'))['action'],'retry')
        self.failure('two',[2,10],'t2')
        q=self.history.screen(*self.design('three',time='t3'))
        self.assertEqual(q['reason'],'two_failures')
        self.assertEqual(q['attempts'],['one','two'])
        q=self.history.screen(*self.design('new',logic='cascade'))
        self.assertEqual(q['checks'][0]['action'],'replace_principle')
        replay=iteration.Policy('fixed',self.history.summary())
        self.assertEqual(replay.screen(*self.design('stop',time='t4'))['action'],'stop')
        self.assertEqual(replay.screen(*self.design('one'),known=True)['action'],'reuse')
        self.assertEqual(iteration.Policy('changed',self.history.summary()).screen(*self.design('one'))['action'],'first')

    def test_improvement_resets_streak_but_not_history(self):
        self.failure('one',[2,9],'t')
        self.failure('two',[1,9],'t1')
        self.assertEqual(self.history.screen(*self.design('three',time='t2'))['action'],'retry')
        self.failure('three',[1,10],'t2')
        self.assertEqual(self.history.screen(*self.design('four',time='t3'))['reason'],'two_failures')
        self.assertEqual(self.history.summary()['observations'][1]['streak'],1)
        self.assertFalse(iteration._better([1,10],[2,9]))

    def test_unresolved_bound_is_not_a_zero_excess(self):
        high=dict(status='open',upper_ma=211.5,limit_ma=200,
                  experiment=dict(power=dict(peak=dict(start=5,end=3,ma=175.0))))
        issue=iteration._bound_issue({'ref':'BUS'},high)
        self.assertEqual(issue['measure'],[0,0,11.5])
        self.assertEqual(issue['observed_ma'],175.)
        high['upper_ma']=204.
        better=iteration._bound_issue({'ref':'BUS'},high)
        self.assertTrue(iteration._better(better['measure'],issue['measure']))
        high['status']='failed'
        high['experiment']['power']['peak']['ma']=201.
        bad=iteration._bound_issue({'ref':'BUS'},high)
        self.assertEqual(bad['measure'],[1,1,4])
        self.assertFalse(iteration._better(bad['measure'],issue['measure']))

    def test_rename_cannot_reopen_the_same_current_failure(self):
        c=deepcopy(library.DEFAULTS[0])
        m=dict(order=['Y'],lib={'a':c,'b':deepcopy(c)})
        net=dict(shapes={'Y':'Y.1'},contacts=[dict(id='Y.1',relay='K',owner='Y',kind='no',drive='A')],
                 devices={'K':dict(drive='A',code='a')})
        one=iteration.profiles(m,net)
        trial=dict(id='one',schema='one',inputs='one')
        self.history.observe(trial,one,[iteration._issue('switch_skew',None,[0,0,9],'DC.1')])
        net['devices']['K']['code']='b'
        m['lib']['b']['article']='THE SAME CHARACTERISTICS'
        same=self.history.screen(dict(id='two'),iteration.profiles(m,net))
        self.assertEqual(same['reason'],'same_cause')
        m['lib']['b']['ma_typ']=c['ma_typ']-1
        changed=iteration.profiles(m,net)
        decision=self.history.screen(dict(id='three'),changed)
        self.assertEqual(decision['action'],'retry')
        first=decision['checks'][0]
        self.assertEqual(first['action'],'hardware')
        self.assertEqual(first['effect']['devices'][0]['values']['coil_ma'],[c['ma_typ'],c['ma_typ']-1])
        self.assertEqual(first['previous_key'],'one')
        self.assertEqual(first['previous_measure'],[0,0,9])
        self.assertEqual(iteration.Policy('fixed',self.history.summary()).screen(dict(id='three'),changed),decision)
