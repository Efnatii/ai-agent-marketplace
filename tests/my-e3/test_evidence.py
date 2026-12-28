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
        self.assertEqual(doc.count('</script>'),2)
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
