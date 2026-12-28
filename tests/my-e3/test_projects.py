"""The release suite uses only synthetic projects, each in its own temporary home."""
import os
import sys
import tempfile
import unittest
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

PLUGIN=Path(__file__).resolve().parents[2]/'plugins'/'my-e3'
sys.path.insert(0,str(PLUGIN))
from engine import examples as e, projects as p, storage as st
from engine.common import pathof, digest


class LocalCase(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory(prefix='MY E3 test ')
        self.before=os.environ.get('MY_E3_HOME')
        os.environ['MY_E3_HOME']=self.dir.name

    def tearDown(self):
        if self.before is None:
            os.environ.pop('MY_E3_HOME',None)
        else:
            os.environ['MY_E3_HOME']=self.before
        self.dir.cleanup()


class Projects(LocalCase):
    def test_p0_p1(self):
        p.new('Desk',e.demo())
        self.assertFalse(p.preview('Desk')['issues'])
        waiting=p.propose('Desk',1,'Поступило замечание',changes=[e.change()])
        self.assertEqual([x['reason']for x in waiting['issues']],['pending'])
        conflict=p.owner_review('Desk',2,'Общая механика',accept=['DEC.1'])
        areas={i['area']for i in conflict['issues']}
        self.assertEqual(areas,{'READY','HAND','RUN'})
        self.assertEqual(set(conflict['delta']['unchanged']),{'LIGHT','WARN'})
        self.assertEqual(p.preview('Desk',1)['issues'],[])
        keys=p.preview('Desk',section='impact')['review_keys']
        with self.assertRaises(ValueError):
            p.owner_review('Desk',3,'Чужое подтверждение',confirm={'READY':'bogus'})
        r=p.owner_review('Desk',3,'Условия оставлены после проверки',confirm={k:keys[k] for k in areas})
        self.assertFalse(r['issues'])
        view={q['id']:q for q in p.preview('Desk',section='requirements')['items']}
        self.assertFalse(view['G.1']['active'])
        self.assertTrue(view['DEC.1']['active'])
        self.assertEqual(view['DEC.1']['target'],'G.1')

    def test_invalid_replacements(self):
        p.new('A',e.demo())
        for patch in [dict(target='NotAnID'),dict(action='cancel'),dict(action='replace',level=2),
                      dict(state='accepted'),dict(reason=''),dict(action='add')]:
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                p.propose('A',1,'тест',changes=[dict(e.change(),**patch)])
        self.assertEqual(p.preview('A')['revision'],1)

    def test_declined_proposal_does_not_change_binding(self):
        p.new('A',e.demo())
        p.propose('A',1,'Оценить',changes=[e.change()])
        d=p.owner_review('A',2,'Сохраняем исходное требование',reject=['DEC.1'])
        self.assertFalse(d['issues'])
        self.assertFalse(d['delta']['requirements'])

    def test_independent_roles_and_required_links(self):
        p.new('A',e.two())
        b=e.definition('ONE','Связь ошибочна','A')
        z=p.propose('A',1,'Подмена ссылки',logic={'OUT2':b})
        self.assertIn('missing_ref',[a['reason']for a in z['issues']])
        with self.assertRaises(ValueError):
            p.propose('A',2,'Произвольный код',logic={'OUT2':dict(b,expr='input()')})
        with self.assertRaises(ValueError):
            p.propose('A',2,'Сырые контакты',logic={'OUT2':dict(b,contacts=[])})
        with self.assertRaises(ValueError):
            p.propose('A',2,'Сырые сети',settings={'graph':[]})

    def test_pin_and_adopt(self):
        p.new('M',e.module())
        p.new('S',e.services(),[dict(name='M',revision=1)])
        old=p.preview('S')
        self.assertFalse(old['issues'])
        p.propose('M',1,'Эквивалентная формула',logic={'READY':e.definition('F.1','Готовность','A & (B | LEVEL)')})
        review=p.preview('S',section='impact')
        self.assertTrue(review['parents'][0]['requires_review'])
        self.assertEqual(review['fingerprint'],old['fingerprint'])
        a=p.owner_review('S',1,'Использовать закреплённое основание',retain=review['observations_checksum'])
        self.assertFalse(a['issues'])
        z=p.propose('S',2,'Обновление M',parents=[dict(name='M',revision=2)])
        self.assertEqual(z['delta']['affected'],['HAND','READY','RUN'])
        self.assertEqual({q['area']for q in z['issues']},{'HAND','READY','RUN'})

    def test_missing_parent_snapshot(self):
        p.new('M',e.module())
        p.new('S',e.services(),[dict(name='M',revision=1)])
        pathof('M').rename(Path(self.dir.name)/'offline')
        view=p.preview('S',section='logic')
        self.assertIn('READY',view['logic'])
        self.assertEqual(view['parents'][0]['status'],'offline')
        self.assertTrue(view['mandatory_review'])

    def test_cycle_and_diamond(self):
        p.new('A',e.two())
        a=dict(name='A',revision=1)
        p.new('B',{},[a])
        p.new('D',{},[a])
        parents=[dict(name=n,revision=1)for n in ('B','D')]
        self.assertFalse(p.new('S',{},parents)['issues'])
        with self.assertRaisesRegex(ValueError,'Цикл'):
            p.propose('A',1,'Зависимость от собственного потомка',parents=[dict(name='S',revision=1)])
        with self.assertRaises(ValueError):
            p.new('X',{},[dict(a,fingerprint='different')])

    def test_cycle_in_logic(self):
        spec=e.two()
        spec['logic']['OUT1']['expr']='OUT2'
        spec['logic']['OUT2']['expr']='OUT1'
        with self.assertRaisesRegex(ValueError,'Цикл'):
            p.new('X',spec)
        self.assertFalse(pathof('X').exists())

    def test_branch_and_rollback(self):
        p.new('A',e.two())
        p.propose('A',1,'иной порядок',settings={'seed':312})
        with self.assertRaises(ValueError):
            p.propose('A',1,'неявное ветвление',settings={'seed':50})
        p.propose('A',1,'ветвление',settings={'seed':13},branch=True)
        self.assertEqual(p.preview('A',2,'logic')['settings']['seed'],312)
        self.assertEqual(p.preview('A',3,'logic')['settings']['seed'],13)
        with self.assertRaises(RuntimeError):
            with st.opened('A',True)as db:
                db.execute('DELETE FROM revision WHERE id=3')
                raise RuntimeError
        self.assertEqual(p.preview('A')['revision'],3)

    def test_mutated_ancestor(self):
        p.new('A',e.two())
        p.propose('A',1,'случайный порядок',settings={'seed':4})
        with st.opened('A',True)as db:
            db.execute("UPDATE revision SET note='changed' WHERE id=1")
        with self.assertRaisesRegex(ValueError,'изменение'):
            p.preview('A',2)

    def test_file_and_name_limits(self):
        for name in ['..','..\\outside','NUL','C:private','scheme.py/xyz','out.','COM1.test']:
            with self.subTest(name=name),self.assertRaises(ValueError):
                p.new(name,e.two())
        p.new('Русское имя',e.two())
        with self.assertRaises(FileExistsError):
            p.new('Русское имя.my_e3',e.demo())
        self.assertEqual(len(p.preview('Русское имя')['functions']),2)


if __name__=='__main__':
    unittest.main()
