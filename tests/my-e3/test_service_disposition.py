"""A comparison outside a chosen recording must never become an approval."""
from copy import deepcopy
from unittest import TestCase

import test_mcp
from engine.panel_service_disposition import project


class Disposition(TestCase):
    def test_scope_never_substitutes_a_pass(self):
        def check(k,v=None):
            return dict(id=k,kind='port_profile',passed=v,result=dict(
                points=[{}],missing=['on_break']),retired=False)
        profile=lambda k,seen,needs:dict(test=k,missing=needs,outside=['on_break'],constant_normal=seen)
        data=dict(contract_results=[check('A'),check('B'),check('C'),check('D',False),check('E')],
            service_ports=dict(rows=[profile('A',True,[]),profile('B',True,['address']),
                                      profile('C',None,[]),profile('D',True,[])]))
        before=deepcopy(data)
        detail=project(data)
        self.assertEqual(data,before)
        self.assertFalse(detail['approval'])
        self.assertEqual(detail['counts'],{'deferred':1,'pending':3,'different':1})
        a,b,c,d,e=detail['rows']
        self.assertIsNone(a['passed'])
        self.assertEqual(a['deferred'],['on_break'])
        self.assertEqual(b['reason'],'адрес')
        self.assertEqual(e['disposition'],'pending')

    def test_show_observation_and_review_separately(self):
        items=[dict(id='a',kind='function_trace',result=dict(pending=['project']),passed=None),
               dict(id='b',kind='function_trace',result=dict(missing=['energized']),passed=None),
               dict(id='c',kind='input_terminals',result=dict(assignments=[
                   dict(owner='D',pins=[[]]),dict(owner='D',pins=[['a','b']])]),passed=False),
               dict(id='d',kind='mount_span',result=dict(packing=dict(fit=False,shortage_lower_mm=4.5)),passed=False),
               dict(id='e',kind='function_trace',result={},passed=True,retired=True)]
        result=project(dict(contract_results=items))
        self.assertEqual(result['counts'],dict(different=2,revision=1,unseen=1,retired=1))
        self.assertTrue(result['rows'][2]['reason'].endswith('· 1'))
        self.assertIn('4,5 мм',result['rows'][3]['reason'])
