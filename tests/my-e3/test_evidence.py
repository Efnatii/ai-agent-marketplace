"""Regression checks for immutable builds, typed inputs and traceability."""
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

from test_projects import LocalCase, e, p, st
from engine import access, build, common, ledger, library, matrix, report, sensors


class Evidence(LocalCase):
    def small(self,spec=None,**options):
        spec=e.two() if spec is None else spec
        spec['settings']={'workers':1,'budget':2,**options}
        p.new('Демо',spec)
        return build.compile_project('Демо')

    def test_single_canvas_keeps_the_evidence_and_plugin_icon(self):
        from base64 import b64decode
        self.small()
        result=report.render('Демо')
        doc=Path(result['path']).read_text('utf-8')
        self.assertIn('<main id="studio"',doc)
        for token in ('id="report"', 'id="returnBoard"', 'data-cmd="report"', 'Подробный отчёт'):
            self.assertNotIn(token,doc)
        icon=re.search(r'href="data:image/svg\+xml;base64,([^"]+)"',doc)
        self.assertIsNotNone(icon)
        svg=(Path(report.__file__).resolve().parents[1]/'assets'/'icon.svg').read_text('utf-8')
        self.assertEqual(b64decode(icon.group(1)).decode('utf-8'),svg)
        self.assertIn('<template id="emblem">'+svg+'</template>',doc)
        evidence=json.loads(re.search(r'<script id="evidence" type="application/json">(.*?)</script>',doc,re.S)[1])
        self.assertEqual(evidence['selected'],result['variant'])
        self.assertTrue(evidence['history'])
        self.assertTrue(evidence['results']['formal']['rows'])
        js=doc.rsplit('<script>',1)[1].split('</script>',1)[0]
        digest=re.search(r"script-src 'sha256-([^']+)'",doc)[1]
        self.assertEqual(sha256(js.encode('utf-8')).digest(),b64decode(digest))
        self.assertIn("connect-src 'none'",doc)
        for resource in ('symbols.js','equipment.js','engineering.js','motion.js','circuit.js','canvas-views.js','canvas.js'):
            ui=Path(report.__file__).resolve().parents[1]/'ui'/resource
            self.assertIn(ui.read_text('utf-8'),js)
        for feature in ('conductingPaths','recordedStrip','inputComparisons','searchFor','toggleReplay'):
            self.assertIn(feature,js)

    def test_reference_symbol_outlines(self):
        # Golden coordinates in mm. A change in the app must not rewrite the reference.
        outlines={
            'coil':[[-3,6,3,6],[3,6,3,-6],[3,-6,-3,-6],[-3,-6,-3,6],[-3,-1,3,1]],
            'breaker':[[-6.477,0,-2.5,0],[6.477,0,2.5,0],[2.5,0,-2.5,2.8867513],[-3.05,0.55,-1.95,-0.55],[-1.95,0.55,-3.05,-0.55],[-0.8660254,1.9433757,-0.3660254,2.8094011],[-0.3660254,2.8094011,1.3660254,1.8094011],[1.3660254,1.8094011,0.8660254,0.9433757]],
            'fuse':[[-3,1.2,3,1.2],[3,1.2,3,-1.2],[3,-1.2,-3,-1.2],[-3,-1.2,-3,1.2],[-3,0,3,0]],
            'no':[[-6,0,-2.5,0],[-2.5,0,2.5,-2.8867513],[2.5,0,6,0]],
            'nc':[[-6,0,-2.5,0],[-2.5,0,3.5,3.4641016],[2.5,0,2.5,2.8867513],[2.5,2.8867513,1.2,2.8867513],[2.5,0,6,0]],
            'converter':[[-7,7,7,7],[7,7,7,-7],[7,-7,-7,-7],[-7,-7,-7,7],[-7,7,7,-7],[-0.714,3.44988,5.866,3.44988],[-0.714,4.95012,0.8652,4.95012],[1.7864,4.95012,3.3656,4.95012],[4.2868,4.95012,5.866,4.95012]],
        }
        data=(Path(report.__file__).resolve().parents[1]/'ui'/'symbols.js').read_text('utf-8')
        area=data.split('const primitives={',1)[1].split('};',1)[0]
        drawn={k:json.loads(v)for k,v in re.findall(r'(?m)^\s*(\w+):(\[\[.*?\]\]),?$',area)}
        self.assertEqual(drawn,outlines)
        self.assertEqual(sum(map(len,drawn.values())),35)

    def test_equipment_from_evidence_only(self):
        from engine import api
        demo=api.call('my_e3_example',dict(case='apparatus'))['spec']
        p.new('Аппараты',demo)
        x=api.call('my_e3_catalog',dict(name='Аппараты'))
        self.assertEqual(api.call('my_e3_catalog',{})['interfaces'],x['interfaces'])
        kinds=[v['kind']for v in x['equipment']]
        self.assertCountEqual(kinds,['source','selector','sensor','push_no','push_no','push_nc',
            'switch_no','indicator','indicator','lighting','receiver','resistive','timer'])
        self.assertEqual(next(v for v in x['equipment']if v['kind']=='selector')['ports'],['IN.AUTO','IN.MAN'])
        y=next(v for v in x['equipment']if v['kind']=='timer')
        self.assertEqual((y['ports'],y['model']),(['Y.RUN'],'time_window'))
        p.new('Как есть',e.selector())
        old=api.call('my_e3_catalog',dict(name='Как есть'))['equipment']
        self.assertEqual(next(v for v in old if v.get('signal')=='STOP')['kind'],'terminal')
        self.assertEqual(next(v for v in old if v.get('output')=='LIGHT')['kind'],'resistive')

    def test_conflicting_or_unknown_equipment_rejected(self):
        for i,(ref,patch) in enumerate([('I.1',{'operators':{'LEVEL':'push_no'}}),
                 ('I.2',{'operators':{'AUTO':'push_nc'}}),('I.1',{'operators':{'X':'terminal'}}),
                 ('I.2',{'operators':{'STOP':'unsupported'}}),('F.3',{'receiver':'motor'})]):
            with self.subTest(ref=ref,patch=patch):
                spec=e.apparatus()
                next(r for r in spec['requirements']if r['id']==ref)['check'].update(patch)
                with self.assertRaises(ValueError):
                    p.new('Отказ'+str(i),spec)

    def test_equipment_network_and_html_agree(self):
        from html import unescape
        data=e.two()
        data['requirements'][1]['check']['operators']={'A':'push_nc'}
        data['requirements'][2]['check']['receiver']='indicator'
        self.small(data)
        info=access.network('Демо')
        parts=info['equipment']
        devices=[v for v in parts if v['kind']=='relay']
        self.assertEqual(len(devices),len(info['assignment']['devices']))
        self.assertTrue(all(t['ports']==['IN.A','0V'] for t in devices))
        self.assertEqual(next(t for t in parts if t['kind']=='indicator')['ports'],['Y.OUT1','0V'])
        html=Path(report.render('Демо')['path']).read_text('utf8')
        model=json.loads(unescape(re.search(r'<template id="equipment">(.*?)</template>',html)[1]))
        self.assertEqual(model,[t for t in parts if t['kind']!='relay'])

    def test_untrusted_data_and_readback(self):
        s=e.two()
        text='</script><script>window.unwanted=1</script> & "кавычки"'
        s['requirements'][0]['text']=text
        self.small(s)
        a=report.render('Демо')
        data=Path(a['path']).read_bytes()
        self.assertEqual(a['sha256'],sha256(data).hexdigest())
        doc=data.decode('utf8')
        self.assertNotIn(text,doc)
        records=json.loads(re.search('<script id="evidence" type="application/json">(.*?)</script>',doc,re.S)[1])
        self.assertEqual(records['history']['DC.1']['text'],text)
        # Three inert JSON payloads and exactly one executable script.
        blocks=re.findall(r'<script([^>]*)>(.*?)</script>',doc,re.S|re.I)
        self.assertEqual(len(blocks),4)
        self.assertEqual(doc.count('</script>'),4)
        self.assertEqual([meta for meta,_ in blocks],[
            ' type="application/json" id="atlas-catalog"',
            ' type="application/json" id="atlas-symbols"',
            ' id="evidence" type="application/json"', ''])
        self.assertEqual(json.loads(blocks[0][1])['section'],'equipment')
        self.assertEqual(json.loads(blocks[1][1])['section'],'symbols')
        self.assertNotIn('window.unwanted',blocks[3][1])
        from base64 import b64encode
        digest=b64encode(sha256(blocks[3][1].encode('utf-8')).digest()).decode('ascii')
        self.assertIn("script-src 'sha256-"+digest+"'",doc)
        compact=Path(report.render('Демо',references='off')['path']).read_text('utf8')
        self.assertEqual(compact.count('</script>'),2)
        self.assertNotIn('id="atlas-catalog"',compact)
        self.assertIn("connect-src 'none'",doc)
        self.assertEqual(a,report.render('Демо'))
        Path(a['path']).write_text('edited',encoding='utf8')
        with self.assertRaises(ValueError):
            report.render('Демо')
        self.assertEqual(Path(a['path']).read_text(encoding='utf8'),'edited')

    def test_checksums_for_memo_binding_and_dependency(self):
        self.small()
        class Undo(Exception):
            pass
        for sql in ["UPDATE memo SET value='{}' WHERE role='formal'",
                    "UPDATE binding SET result='{}' WHERE requirement='ONE'",
                    "DELETE FROM dependency WHERE stage='formal'",
                    "UPDATE build SET summary='{}'"]:
            with self.subTest(sql=sql),self.assertRaises(Undo):
                with st.opened('Демо',True)as db:
                    self.assertEqual(db.execute(sql).rowcount,1)
                    with self.assertRaises(ValueError):
                        st.build(db,1)
                    raise Undo()
        self.assertTrue(build.verify('Демо')['verified'])

    def test_incompatible_card_is_not_a_free_equivalent(self):
        s=e.two()
        base=next(x for x in library.DEFAULTS if x['code']=='P2')
        s['cards']=[dict(base,code='CTRL',functions=['control'],price=100),
                    dict(base,code='ALARM',functions=['alarm'],price=120)]
        r=self.small(s,catalog=['CTRL','ALARM'],objectives=['price'])
        net=access.network('Демо')
        self.assertEqual(r['status'],'passed')
        self.assertEqual(net['resources']['price'],220)
        self.assertEqual(net['resources']['housings'],2)
        data=net['assignment']
        for link in data['contacts']:
            expected={'control':'CTRL','alarm':'ALARM'}[link['role']]
            self.assertEqual(data['devices'][link['relay']]['code'],expected)

    def test_required_review_of_old_logic_and_unchanged_source(self):
        self.small()
        g=e.row('NEW','Две независимые катушки','hardware',signal='A',
                separate=True,families=['interface'])
        g.update(level=2,target=None,reason='Общий якорь',action='add')
        p.propose('Демо',1,'Усилить проверку',changes=[g])
        self.assertFalse(build.read_build('Демо',1)['current'])
        with self.assertRaisesRegex(ValueError,'приостановлен'):
            build.compile_project('Демо')
        result=p.owner_review('Демо',2,'Нужна независимость',accept=['NEW'])
        self.assertEqual({item['area']for item in result['issues']},{'OUT1','OUT2'})
        with self.assertRaises(ValueError):
            build.compile_project('Демо')
        keys=p.preview('Демо',section='impact')['review_keys']
        p.owner_review('Демо',3,'Обе формулы нужны',confirm=keys)
        build.compile_project('Демо')
        self.assertEqual(access.network('Демо')['resources']['housings'],2)
        self.assertEqual(access.evidence('Демо','NEW')['result']['state'],'passed')
        self.assertTrue(build.verify('Демо',2)['verified'])
        self.assertEqual(access.network('Демо',1)['resources']['housings'],1)

    def test_mixed_signal_path_and_adversarial_threshold(self):
        s=e.two()
        i=e.sensor()
        i['check']['signal']='A'
        s['requirements'].append(i)
        self.small(s)
        example=access.system('Демо',mode='analog',index=0)['record']
        self.assertTrue(example['ok'])
        self.assertEqual(example['tests'],2)
        self.assertEqual(example['consumers'],['OUT1','OUT2'])
        self.assertEqual(example['checks'],32)
        up=example['examples'][0]['points']
        self.assertEqual([q['signal'] for q in up],[0,0,0,1,1,1,0])
        self.assertTrue(all(q['actual']==q['expected']for q in up))
        z=build.read_build('Демо')
        a=deepcopy(z['results']['sensor.A'])
        a['pick']['low']=51
        self.assertTrue(sensors.signals(a)[1])

    def test_reject_duplicate_key_and_nonfinite(self):
        for data in ['{"logic":0,"logic":1}','NaN','Infinity']:
            with self.assertRaises(ValueError):
                common.loads(data)

    def test_status_of_preview_and_complete(self):
        self.small()
        task=build.incoming('Демо')
        try:
            _,row=p.read('Демо')
            b=build.Pipeline('Демо',row,task['token'])
            self.assertTrue(b.initial())
            tmp=report.render('Демо',token=task['token'])
            self.assertTrue(tmp['partial'])
            self.assertIsNone(tmp['build'])
            self.assertFalse(tmp['current'])
            self.assertEqual(access.status('Демо',task['token'])['phase'],'criteria')
        finally:
            build.execute(task)
        x=access.target('Демо',token=task['token'])
        self.assertEqual(x['build'],2)
        self.assertTrue(x['current'])
