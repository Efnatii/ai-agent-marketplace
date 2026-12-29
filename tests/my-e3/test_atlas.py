"""Read back the distributed assets and exercise choices with positive and negative controls."""
from copy import deepcopy
from collections import Counter
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
from unittest.mock import patch

from test_projects import LocalCase, e, p
from engine import api, atlas, build, device_checks, access, report


def condition(key, unit, value, op='eq'):
    return dict(property=key,unit=unit,value=value,op=op)


def spec(ref):
    return next(t['check'] for t in e.devices()['requirements'] if t['id']==ref)


class References(LocalCase):
    def test_assets_and_addressability(self):
        for k in ('equipment','symbols'):
            raw=(atlas.PUBLIC/(k+'.json.gz')).read_bytes()
            meta=atlas.index(atlas.PUBLIC)[k]
            self.assertEqual(sha256(raw).hexdigest(),meta['sha256'])
            self.assertEqual(len(gzip.decompress(raw)),meta['size'])
            with self.assertRaises(ValueError):
                atlas._decode(meta['sha256'],meta['size'],raw[:-1])
        self.assertEqual({q.name for q in atlas.PUBLIC.iterdir() if q.is_file()},
                         {'index.json','symbols.json.gz','equipment.json.gz'})
        book=atlas.view()
        cards={c['id']:c for c in book['cards']}
        self.assertEqual(len(cards),428)
        self.assertEqual(len({c['kind'] for c in cards.values()}),76)
        self.assertEqual(len({c['article'] for c in cards.values() if c['article']}),266)
        self.assertFalse('profiles' in book)
        self.assertEqual(len(book['configs']),17)
        for group in book['configs']:
            self.assertTrue(group['parts'])
            self.assertFalse(set(group['parts'])-cards.keys())
        glyphs=atlas.pack('symbols')['symbols']
        ids={g['id'] for g in glyphs}
        self.assertEqual(len(ids),len(glyphs))
        self.assertEqual(Counter(g['kind'] for g in glyphs),{'symbol':3822,'construction':1})
        self.assertEqual(sum(len(g.get('pins',{})) for g in glyphs),7930)
        self.assertEqual(sum(len(g.get('draw',[])) for g in glyphs),29216)
        for g in glyphs:
            self.assertTrue(all(math.isfinite(x) for x in g['box']))
            self.assertTrue(g.get('draw') or g['kind']=='construction')
            for pin in g.get('pins',{}).values():
                self.assertEqual(len(pin),2)
                self.assertTrue(all(math.isfinite(x) for x in pin))
        for card in cards.values():
            self.assertFalse(set(card['related'])-ids)
            if card['article']=='3SU1002-2BF10-0AA0':
                self.assertNotIn('g755_sel4_motion',card['related'])
        self.assertEqual(book.get('origins'),{})

    def test_local_is_explicit(self):
        self.assertFalse(atlas.catalog()['local'])
        for args in (dict(section='pins'),dict(section='profiles'),dict(local=True),
                     dict(section='symbols',limit=101),dict(section='symbols',profile='missing')):
            with self.assertRaises(ValueError):
                api.call('my_e3_reference',args)
        with self.assertRaises(ValueError):
            atlas.inline('local')
        self.assertEqual(atlas.inline('off'),'')
        g=api.call('my_e3_reference',{'section':'symbols','key':'g755_co'})
        self.assertEqual(set(g['rows'][0]['pins']),{'c','nc','no'})
        self.assertTrue(g['rows'][0]['draw'])
        snippet=api.call('my_e3_reference',dict(section='symbols',offset=3822))
        self.assertEqual((snippet['total'],len(snippet['rows']),snippet['more']),(3823,1,False))
        data={'schema':1,'section':'project','counts':{},'cards':[], 'profiles':{},'test':'</script><script>1</script>'}
        root=atlas.private_root()
        root.mkdir()
        original=json.dumps(data).encode()
        raw=gzip.compress(original)
        (root/'project.json.gz').write_bytes(raw)
        (root/'index.json').write_text(json.dumps({'project':dict(size=len(original),counts={},sha256=sha256(raw).hexdigest())}),encoding='utf8')
        self.assertEqual(atlas.inline('local').count('</script>'),2)
        self.assertNotIn('"profiles"',atlas.inline('common'))
        self.assertFalse(atlas.view()['local'])
        self.assertTrue(atlas.view(True)['local'])

    def test_breaker_rating_does_not_create_trip_setting(self):
        query=dict(category='BREAKER',criteria=[condition('In','А',100,'ge')])
        self.assertEqual(api.call('my_e3_select',query)['counts'],dict(match=5,miss=29))
        for item in atlas.lookup(key='356363',category='BREAKER')['rows']:
            self.assertEqual(atlas.evaluate(item,[condition('rated','A',250)])['state'],'match')
            self.assertEqual(atlas.evaluate(item,[condition('Ir','A',100)])['state'],'unknown')
        with self.assertRaises(ValueError):
            api.call('my_e3_select',dict(category='BREAKER',criteria=[condition('In','A',True)]))
        for bad in [dict(category='BREAKER',contacts={}),dict(category='BREAKER',contacts={'NC':0}),
                    dict(category='BREAKER',criteria=[condition('In','A',0,'!=')])]:
            with self.assertRaises(ValueError):
                api.call('my_e3_select',bad)

    def test_ranges_are_inclusive_without_unit_invention(self):
        c=atlas.lookup(category='BUFFER',key='2907913')['rows'][0]
        for x,want in [(22.49,'miss'),(22.5,'match'),(30,'match'),(30.01,'miss')]:
            self.assertEqual(atlas.evaluate(c,[condition('input_voltage','V DC',x,'contains')])['state'],want)
        for unit in ('V','V AC','kV'):
            self.assertEqual(atlas.evaluate(c,[condition('input_voltage',unit,24,'contains')])['state'],'unknown')
        changed=deepcopy(c)
        changed['specs'].append(dict(changed['specs'][0],min=12))
        self.assertEqual(atlas.evaluate(changed,[condition('input_voltage','V DC',24,'contains')])['state'],'unknown')

    def test_groups_and_shared_terminal(self):
        c=atlas.lookup(key='46.52.9.024.0020',category='RELAY')['rows'][0]
        self.assertEqual(atlas.evaluate(c,[],{'NO':1,'NC':1})['state'],'match')
        self.assertEqual(atlas.evaluate(c,[],{'NO':1,'NC':1,'CO':1})['state'],'miss')
        c['groups'][1][0]=c['groups'][0][0]
        self.assertEqual(atlas.evaluate(c,[],{'NO':1})['state'],'unknown')
        c['groups']=[]
        self.assertEqual(atlas.evaluate(c,[],{'NO':1})['state'],'unknown')

    def test_alternatives_and_missing(self):
        rule=spec('DEV.KM')
        answer,z=device_checks.check(rule,{})
        self.assertTrue(answer)
        self.assertEqual(z['article'],'1SFL487102R1111')
        self.assertEqual([x['state']for x in z['choices'][0]['reasons']],['miss','match'])
        rule['articles']=['LC1G225BEEA']
        self.assertIs(device_checks.check(rule,{})[0],False)
        rule['articles']+=['not-listed']
        self.assertIsNone(device_checks.check(rule,{})[0])
        rule['articles']=['LC1G225BEEA']
        a=atlas.lookup(key='LC1G225BEEA',category='CONTACTOR')['rows'][0]
        b=deepcopy(a)
        next(q for q in b['specs'] if q['property']=='main_poles_NO')['value']=4
        with patch.object(device_checks,'_load',return_value={('CONTACTOR','LC1G225BEEA'):[a,b]}):
            self.assertIsNone(device_checks.check(rule,{})[0])
        b['specs']=[q for q in b['specs'] if q['property']=='main_poles_NO']
        a['specs']=[q for q in a['specs'] if q['property']=='coil_voltage']
        with patch.object(device_checks,'_load',return_value={('CONTACTOR','LC1G225BEEA'):[a,b]}):
            self.assertIsNone(device_checks.check(rule,{})[0])

    def test_drive_strict_and_gap(self):
        rule=spec('DEV.S2')
        def pulse(normal,gap):
            rows=[dict(mode=kind,measures=[dict(check='continuous',ok=True,calculated=[151,180],simulated=[n,180])])
                  for kind,n in [('normal',normal),('gap',gap)] if n is not None]
            return device_checks.check(rule,{},timing={'RUN':dict(ok=True,selected=dict(cases=rows))})[0]
        self.assertIs(pulse(151,151),True)
        self.assertIs(pulse(151,150),False)
        self.assertIs(pulse(149,151),False)
        self.assertIsNone(pulse(151,None))

    def test_supply_keeps_every_limit(self):
        rule=spec('DEV.DC')
        grid=dict(supply=dict(mv=24000,limit_ma=200))
        data=dict(dc=dict(matrix=[dict(key='feed',observed=[0,197])]),
                  transfers=dict(state='complete',switching=dict(peak=dict(ma=195))),
                  separation=dict(supply=dict(status='open',upper_ma=210)))
        result,w=device_checks.check(rule,grid,data)
        self.assertIsNone(result)
        self.assertEqual(w['inputs']['required_ma'],262.5)
        data['separation']['supply'].update(status='bounded',upper_ma=199.9)
        result,w=device_checks.check(rule,grid,data)
        self.assertTrue(result)
        self.assertEqual(w['inputs']['required_ma'],250)
        data['transfers']['state']='partial'
        self.assertIsNone(device_checks.check(rule,grid,data)[0])

    def test_proven_contradiction_stops_search(self):
        a=e.devices()
        next(z for z in a['requirements'] if z['id']=='DEV.KM')['check']['articles']=['LC1G225BEEA']
        p.new('Domain',a)
        doc=build.compile_project('Domain')
        self.assertTrue(doc['stopped_before_search'])
        self.assertTrue(any(x.get('reason')=='equipment_domain' and x['ref']=='DEV.KM' for x in doc['conflicts']))
        self.assertEqual(doc['attempts'],0)

    def test_supply_dependency_does_not_block_refinement(self):
        a=e.devices()
        a['settings']['workers']=1
        p.new('Devices',a)
        doc=build.compile_project('Devices')
        self.assertEqual(doc['status'],'passed')
        self.assertEqual(doc['coverage'],dict(passed=18,failed=0,open=0))
        data=build.read_build('Devices')
        self.assertTrue(any({'DC.1','DEV.DC'}<=set(x.get('unverified',[])) for x in data['summary']['candidates']))
        items=access.network('Devices')['selected_equipment']
        self.assertEqual({q['ref']for q in items},{'DEV.DC','DEV.KM','DEV.S2'})
        self.assertTrue(all(z['state']=='passed' for z in items))
        supply=next(z['inputs']for z in items if z['ref']=='DEV.DC')
        self.assertLessEqual(supply['bound_ma'],200)
        self.assertEqual(supply['required_ma'],250)
        self.assertTrue(build.verify('Devices')['verified'])
