"""Regression for over-separating a shared input as well as missing a common failure."""
from copy import deepcopy

from test_projects import LocalCase, e, p
from engine import access, build, continuity, ledger, packing, unit


class MechanismProtection(LocalCase):
    def make(self, name='Bench', *, hard=False, **overrides):
        spec=e.two()
        spec['requirements'].append(e.row('G.A','При отказе механизма с A=0 первый выход не должен включаться.',
                                          'guard',input='A',output='OUT1',fault='mechanism'))
        if hard:
            spec['requirements'].append(e.row('H.A','Отдельные механизмы для каждого контакта A.',
                                              'hardware',signal='A',families=['interface'],separate=True))
        spec['settings']=dict(dict(catalog=['P2'],max_per_signal=2,workers=1,budget=4,
                                   passes=['guard'],explore=['priority']),**overrides)
        p.new(name,spec)
        build.compile_project(name)
        result=build.read_build(name)
        return result,ledger.prepare(result['editor']['intent'])

    def chosen(self, result):
        winner=access.branch(result)
        return result['results'][winner['pack']]['net'],result['results']['formal']['rows']

    def test_protected_pair_shares_only_free_pole_with_unrelated_output(self):
        r,m=self.make()
        net,rows=self.chosen(r)
        self.assertEqual(len(net['devices']),2)
        report=packing.audit(net,m)
        self.assertEqual(report['protected'][0]['ref'],'G.A')
        self.assertEqual(len(set(report['protected'][0]['relays'])),2)
        self.assertEqual((len(report['shared']),report['checked']),(1,3))
        live=continuity.validate(m,net,rows)
        self.assertTrue(live['ok'])
        self.assertEqual(live['guards']['G.A']['violations'],0)
        self.assertGreater(live['guards']['G.A']['cases'],0)
        self.assertTrue(build.verify('Bench')['verified'])

    def test_false_independence_caught_even_with_distinct_valid_pins(self):
        r,m=self.make()
        net,rows=self.chosen(r)
        # Swap two legal poles on a copy so both protective contacts
        # have distinct pins but the same armature. Wiring still functions.
        x=deepcopy(net)
        unrelated=next(c for c in x['contacts'] if c['owner']=='OUT2')
        protected=next(c for c in x['contacts'] if c['relay']!=unrelated['relay'])
        for key in ('relay','group','pins'):
            unrelated[key],protected[key]=protected[key],unrelated[key]
        for ref,dev in x['devices'].items():
            dev['uses']=[c['id'] for c in x['contacts'] if c['relay']==ref]
        with self.assertRaisesRegex(ValueError,'Общий механизм'):
            packing.audit(x,m)
        check=continuity.validate(m,x,rows)
        self.assertGreater(check['guards']['G.A']['violations'],0)
        self.assertEqual(check['guards']['G.A']['example']['kind'],'drive')
        self.assertEqual([a['outputs'] for a in check['normal']],[a['expected'] for a in rows])
        self.assertFalse(unit.bench(unit.cut(m,x,rows,'OUT1'))['ok'])

    def test_explicit_separation_still_covers_every_use(self):
        for i,rule in enumerate([dict(separate=['A']),dict(hard=True)]):
            with self.subTest(rule=rule):
                r,m=self.make('Strict'+str(i),**rule)
                self.assertFalse(r['summary']['leader'])
                r,m=self.make('Large'+str(i),max_per_signal=3,**rule)
                net,_=self.chosen(r)
                self.assertEqual(len(net['devices']),3)
                self.assertEqual(packing.audit(net,m)['independent'],['A'])
                self.assertFalse(packing.audit(net,m)['shared'])

    def test_system_retains_protection_with_nine_devices_and_shows_tradeoff(self):
        spec=e.demo()
        guard=next(row for row in spec['requirements'] if row['id']=='G.1')
        guard.update(text=e.change()['text'],check=e.change()['check'])
        spec['requirements'].append(e.row('ENG.1','Выход HAND устанавливается за 40 мс.',
                                          'settle',output='HAND',max_ms=40))
        spec['settings']=dict(workers=1)
        p.new('System',spec)
        answer=build.compile_project('System')
        self.assertEqual(answer['coverage'],dict(passed=15,failed=0,open=0))
        r=build.read_build('System')
        selected=access.branch(r)
        self.assertEqual(selected['metrics']['housings'],9)
        self.assertEqual(len(set(selected['audit']['protected'][0]['relays'])),2)
        facts=r['results'][selected['stages']['continuity']]['guards']['G.1']
        self.assertEqual((facts['cases'],facts['violations']),(960,0))
        others=[q for q in r['summary']['candidates'] if q['state']=='passed']
        self.assertTrue(any(q['warnings']<selected['warnings'] for q in others))

    def test_upstream_contact_and_shared_feed_are_part_of_guard(self):
        m={'guards':[dict(ref='X',output='LAST',input='A',fault='mechanism'),
                     dict(ref='Y',output='OTHER',input='A',fault='mechanism'),
                     dict(ref='Z',output='OTHER',input='A',fault='contact')],
           'functions':dict.fromkeys(['FIRST','MID','LAST','OTHER'])}
        def contact(tag,owner,drive='A'):
            return dict(id=tag,owner=owner,drive=drive)
        wiring={'contacts':[contact('1','FIRST'),contact('2','MID'),contact('3','LAST'),
                            contact('4','OTHER'),contact('5','LAST','MID')],
                'feeds':{'MID':'FIRST'}}
        self.assertEqual([(g['ref'],g['contacts']) for g in packing.mechanism_limits(m,wiring)],
                         [('X',['1','2','3']),('Y',['4'])])
