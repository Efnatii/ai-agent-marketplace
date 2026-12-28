"""Black-box acceptance tests plus isolated, deliberate falsifications of the physical model."""
from copy import deepcopy

from test_projects import LocalCase, e, p, st
from engine import (build, access, comparator, continuity, dc, formal, ledger, matrix,
                    packing, timer, waves)


class Compilation(LocalCase):
    def compile(self,spec=None,name='Desk',**settings):
        cfg=e.two() if spec is None else spec
        cfg['settings']=dict({'workers':1},**settings)
        p.new(name,cfg)
        summary=build.compile_project(name)
        result=build.read_build(name)
        self.assertEqual(summary['stamp'],result['summary']['result_stamp'])
        return result

    def network(self,r):
        v=access.branch(r)
        net=r['results'][v['pack']]['net']
        model=ledger.prepare(r['editor']['intent'])
        return model,net,r['results']['formal']['rows']

    def test_two_distinct_poles_of_one_housing(self):
        r=self.compile()
        chosen=access.branch(r)
        self.assertEqual((chosen['metrics']['housings'],chosen['metrics']['width']),(1,16.0))
        m,net,rows=self.network(r)
        self.assertEqual(len(net['devices']),1)
        self.assertEqual({q['pins'][0] for q in net['contacts']},{'11','21'})
        self.assertEqual({q['role'] for q in net['contacts']},{'control','alarm'})
        self.assertEqual(packing.audit(net,m)['checked'],2)
        self.assertTrue(build.verify('Desk')['verified'])

    def test_reject_reused_pole_unpowered_coil_wrong_role_and_crosswire(self):
        m,net,_=self.network(self.compile())
        for err in ['pole','return','role','wire','terminal']:
            with self.subTest(err=err), self.assertRaises(ValueError):
                x=deepcopy(net)
                a,b=x['contacts']
                if err=='pole':
                    b.update(group=a['group'],pins=a['pins'])
                elif err=='return':
                    x['devices'][a['relay']]['coil'][1]='24V'
                elif err=='role':
                    a['role']='alarm'
                elif err=='wire':
                    b['right']=a['right']
                else:
                    b['pins'][1]='11'
                packing.audit(x,m)

    def test_z3_discovers_inverted_contact_and_graph_agrees(self):
        m,net,rows=self.network(self.compile())
        a=net['contacts'][0]
        a['kind']='nc'
        a['pins'][1]=m['lib'][net['devices'][a['relay']]['code']]['groups'][a['group']][1]
        packing.audit(net,m)
        verdict=formal.prove_pins(m,net)[a['owner']]
        self.assertFalse(verdict['ok'])
        self.assertEqual(verdict['witness'],{'A':False})
        self.assertFalse(continuity.validate(m,net,rows)['ok'])

    def test_responses_falsified_by_one_tick(self):
        m,net,rows=self.network(self.compile())
        self.assertTrue(waves.check(m,net,rows)['ok'])
        u=waves.check(m,net,rows,inject_us=1)
        self.assertFalse(u['ok'])
        self.assertIn('timing_drift',{q['reason']for q in u['issues']})
        self.assertFalse(matrix.joint(u,{})['ok'])

    def test_fixed_intent_vs_wrong_proposal(self):
        cfg=e.two()
        cfg['logic']['OUT2']['expr']='~A'
        r=self.compile(cfg)
        self.assertEqual(r['summary']['status'],'inconsistent')
        self.assertFalse(r['summary']['candidates'])
        self.assertEqual(r['proof']['TWO']['evidence']['formal']['witness'],{'A':False})
        check=build.verify('Desk')
        self.assertTrue(check['match'])
        self.assertFalse(check['verified'])

    def test_unreviewed_intent_is_not_a_pass(self):
        cfg=e.two()
        cfg['requirements'].append(e.row('QA','Фото для владельца.','review',outputs=['OUT1']))
        r=self.compile(cfg)
        self.assertEqual(r['summary']['status'],'open')
        self.assertEqual(r['proof']['QA']['state'],'open')
        self.assertIsNone(r['summary']['leader'])

    def test_no_hardware_under_impossible_width_constraint(self):
        r=self.compile(width_mm=5)
        self.assertIsNone(r['summary']['leader'])
        self.assertEqual(r['summary']['status'],'no_solution_in_search')
        self.assertFalse(any(q.get('schema')for q in r['summary']['candidates']))

    def test_poor_supply_is_a_real_rejection(self):
        cfg=e.two()
        cfg['requirements'][0]['check']['limit_ma']=2
        r=self.compile(cfg)
        self.assertFalse(r['summary']['passed'])
        self.assertEqual(r['proof']['DC.1']['state'],'failed')
        self.assertGreater(r['proof']['DC.1']['evidence']['issues'],0)
        self.assertIsNone(r['summary']['leader'])

    def test_partial_sweep_is_not_a_pass(self):
        r=self.compile(transition_limit=1)
        self.assertTrue(r['summary']['incomplete'])
        self.assertIsNone(r['summary']['leader'])
        self.assertTrue(all(q['state']=='unknown' for q in r['summary']['candidates']))
        self.assertEqual(r['proof']['ONE']['state'],'open')

    def test_change_objective_and_replay_old_build(self):
        a=self.compile()
        self.assertFalse(any(item[1] for item in a['deps'].values()))
        p.propose('Desk',1,'Выбрать узкий вариант',settings={'objectives':['width','housings']})
        one=build.read_build('Desk',1)
        self.assertFalse(one['current'])
        fresh=build.compile_project('Desk')
        b=build.read_build('Desk',fresh['build'])
        self.assertTrue(b['deps']['formal'][1])
        self.assertGreater(fresh['reused'],0)
        self.assertEqual(access.branch(b)['metrics']['width'],12.4)
        self.assertEqual(access.branch(b)['metrics']['housings'],2)
        self.assertTrue(build.verify('Desk',1)['match'])
        self.assertFalse(build.verify('Desk',1)['verified'])
        self.assertTrue(build.verify('Desk',2)['verified'])
        redone=build.compile_project('Desk')
        self.assertEqual(redone['reused'],redone['artifacts'])
        self.assertEqual(redone['stamp'],fresh['stamp'])

    def test_new_formula_rechecks_only_dependencies(self):
        a=self.compile()
        p.propose('Desk',1,'Двойное отрицание',logic={'OUT1':e.definition('ONE','Выход I','~~A')})
        build.compile_project('Desk')
        b=build.read_build('Desk',2)
        self.assertFalse(b['deps']['formal'][1])
        self.assertFalse(b['deps']['function.OUT1'][1])
        self.assertTrue(b['deps']['function.OUT2'][1])
        self.assertEqual(access.branch(a)['schema'],access.branch(b)['schema'])
        self.assertTrue(all(b['deps'][v][1] for v in access.branch(b)['stages'].values()))
        self.assertTrue(build.verify('Desk')['verified'])

    def test_missing_price_is_never_free(self):
        try:
            r=self.compile(objectives=['price','housings'])
        except ValueError as err:
            self.assertRegex(str(err).lower(),'цен|цене|стоим')
        else:
            self.assertIsNone(r['summary']['leader'])

    def test_hard_restriction_on_one_specific_signal(self):
        r=self.compile(separate=['A'],products={'A':['P2']})
        m,net,_=self.network(r)
        self.assertEqual(len(net['devices']),2)
        self.assertTrue(all(d['code']=='P2'for d in net['devices'].values()))
        packing.audit(net,m,['A'])


class Independent(LocalCase):
    def test_426_direct_runs_not_just_good_examples(self):
        fast=timer.all_timing(timer.DEFAULT,batch=True)
        direct=timer.all_timing(timer.DEFAULT,batch=False)
        self.assertEqual(len(fast),426)
        self.assertEqual(fast,direct)
        self.assertEqual(sum(q['ok']for q in fast),15)
        self.assertFalse(any(q['ok']for q in fast if not q['stop_first']))

    def test_strict_boundary_and_stop(self):
        # The shortest allowed current pulse is 151 ms including tolerance.
        self.assertFalse(timer.review(timer.DEFAULT,'run',1,155)['ok'])
        self.assertTrue(timer.review(timer.DEFAULT,'run',1,156)['ok'])
        self.assertFalse(timer.review(timer.DEFAULT,'run',0,162)['ok'])
        z=timer.review(timer.DEFAULT,'run',1,162,True)
        self.assertEqual(z['mask'],'1111')
        self.assertEqual(z['cases'][0]['observed'][0][-1],[172,212])
        self.assertEqual([q['mode']for q in z['cases']],list(timer.MODES))

    def test_noise_with_memory_and_no_valid_setting(self):
        spec=e.sensor()['check']
        a=comparator.analogue(spec)
        self.assertEqual((a['pick']['low'],a['pick']['high']),(43,56))
        self.assertEqual(len(a['variants']),165)
        self.assertTrue(all(z[-1]==[0,1,1,1,0]for z in a['paths']))
        self.assertFalse(comparator.analogue(dict(spec,noise=20))['ok'])
