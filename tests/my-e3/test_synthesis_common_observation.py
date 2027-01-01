"""Separate two observations from a claim of two independent contact poles."""
import sys,unittest
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_inputgroups import slots_from
from engine.panel_common_observation import analyse,candidates,mirror,physical_pairs,excluded_terminals
from engine.panel_alias import words


class SharedObservation(unittest.TestCase):
    def test_exact_ownership(self):
        q=dict(domain='DRY',kind='feedback',sensing='Fan',observe='open')
        m=dict(inputs=dict(a=q,b=q,c=dict(q,sensing='Pump'),d=dict(q,observe='closed'),
                e=dict(q,observe='supply_quality'),f=dict(q,observe='supply_quality'),
                g=dict(q,kind='analog'),h=dict(q,domain='DC24')))
        self.assertEqual(list(candidates(m)),[('Fan','open','a','b')])
        self.assertEqual(analyse(m,{},10),[])

    def test_single_schedule_keeps_criteria(self):
        c=dict(steps=[dict(t=0,set={'a':True,'c':False}),dict(t=5,set={'a':False})],
               expect=[dict(t=1,expr='SAFE')])
        baseline=deepcopy(c)
        trial,key=mirror(c,'b','a')
        self.assertEqual((key,trial['expect']),('a',c['expect']))
        self.assertEqual([e['set']['b']for e in trial['steps']],[True,False])
        self.assertEqual(c,baseline)
        self.assertEqual(mirror(trial,'a','b'),(None,'both'))
        self.assertEqual(mirror(dict(c,field={}), 'a','b'),(None,'automatic'))
        self.assertEqual(mirror(dict(c,steps=[dict(set={'a':1.02})]),'a','b'),(None,'not_binary'))
        self.assertEqual(mirror(c,'d','b'),(None,'neither'))
        self.assertEqual(words(dict(trace=[dict(t=0,delta=dict(A=1)),dict(t=5,delta=dict(A=0))]),
                               ['A'],5),{'A':[0,5]})

    def test_primary_only(self):
        pole=dict(owner='F',origin=dict(kind='auxiliary'))
        self.assertEqual([r['owner']for r in physical_pairs([pole,dict(owner='R')])],['F'])

    def test_shared_return_is_not_a_free_auxiliary(self):
        u=dict(service='Line',release='A9A26946',id='Line.CB')
        d=dict(network=dict(devices=[u]))
        self.assertEqual(excluded_terminals(d,'Other'),[])
        self.assertEqual(excluded_terminals(d,'Line')[0]['pins'],['11','C2'])
        with self.assertRaisesRegex(ValueError,'11 и C2'):
            slots_from(dict(article='a9a26946',contact_sets=[dict(common='11',nc='12')]))
        self.assertEqual(len(slots_from(dict(id='F',article='other',contact_sets=[dict(common='11',nc='12')]))),1)


if __name__=='__main__':unittest.main()
