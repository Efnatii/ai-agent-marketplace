from unittest import TestCase
from copy import deepcopy

import test_mcp
from engine.panel_contact_facts import primary_faces
from engine.panel_inputgroups import description,allocate
from engine.panel_integral import devices, screen, assess
from engine.panel_contact_ledger import measure


def example():
    row=devices()['terminals'][0]
    form=dict(sense='released',counts={'nc':2},source='factory',article=row['article'])
    inp=dict(kind='button',contact_policy='open_repeater',refs=['R'],contact_capacity={'no':2},contact_form=form)
    m=dict(inputs={'HOOD':inp},logic={},settings=dict(synthesis={'technology':['integral']}))
    return m,inp


class IntegralTests(TestCase):
    def test_two_blocks_with_the_same_iso_numbers(self):
        m,q=example()
        before=deepcopy(q)
        requests=[dict(pack=str(n),load=str(n),points=[str(n)],supply='ACC',kind='no') for n in range(3)]
        spec=description(m,'HOOD',q,requests)
        a,b,p=allocate(m,spec,requests,'ACC')
        self.assertEqual(len(b),2)
        self.assertEqual(p['pins'],['G1:11',None,'G1:12'])
        self.assertEqual(a[0][1]['pins'],['G2:11',None,'G2:12'])
        primary_faces(m,[dict(spec,owner='UNIT')],[],[])
        self.assertEqual([r['factory_kind'] for r in spec['slots']],['nc','nc'])
        self.assertEqual(q,before)
        self.assertFalse(spec['verified'])
        self.assertFalse(spec['catalogue']['approval'])
        data=dict(contact_ledger=[dict(signal='HOOD',owner='UNIT',primary=True,numbered=True,group=1,
            mechanical='nc',catalogue=spec['catalogue'],pins=[p['pins']],load=None)])
        self.assertIsNone(measure(dict(kind='input_terminals',signal='HOOD'),data)[0])

    def test_no_guess_by_shape(self):
        for changed in ('article','kind','policy','counts'):
            m,q=example()
            if changed=='article':q['contact_form']['article']='XB5AS84'
            if changed=='kind':q['kind']='selector'
            if changed=='policy':m['settings'].clear()
            if changed=='counts':q['contact_form']['counts']={'no':2}
            spec=description(m,'HOOD',q,[])
            self.assertNotIn('catalogue',spec)
            self.assertTrue(all(i['pins'] is None for i in spec['slots']))

    def test_no_fictitious_gap_or_inverse(self):
        profile=devices()['auxiliaries'][0]
        ports={'X':'fast_closed','Y':'fast_open','Z':'fast_gap'}
        row=lambda s,k='no':dict(signal=s,logic=k)
        ok=screen(profile,ports,[row('X'),row('Y')])
        self.assertTrue(ok['possible'])
        self.assertEqual([x['integral'] for x in ok['reserved']],[['13X','14X'],['21X','22X']])
        self.assertIsNone(ok['selected'])
        failed=screen(profile,ports,[row('X') for i in range(6)]+[row('Y','nc'),row('Z')])
        self.assertFalse(failed['possible'])
        self.assertEqual(failed['shortage'],dict(no=2))
        self.assertEqual(len(failed['unproved']),1)
        self.assertEqual(len(failed['mirror']),1)
        self.assertEqual(failed['mirror'][0]['relation'],'closed_implies_main_poles_open')
        self.assertFalse(screen(profile,ports,[row('Z')])['possible'])
        self.assertEqual(failed['options'][0]['blocks'],3)
        self.assertEqual(assess({'settings':{}},{}),[])
