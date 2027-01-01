"""A source, a partial recording and a check have different denominators."""
from unittest import TestCase

import test_mcp
from engine.panel_basis import nominal


class ServiceRegister(TestCase):
    def test_source_selection_keeps_excerpts_separate_from_complete_tests(self):
        item=dict(kind='registry',records=[dict(id='src',row=7)],criteria=[],
                  contracts=[dict(id='not_run',ref='src')],
                  regime_log=[dict(criterion=dict(id='scope'))])
        common=dict(active=True,assignment='group',source_checked=True,review=[])
        proof=dict(src=dict(common,level='review',links=dict(logic=['flag','aux'],
                   scenarios=['whole','sliced','archived'],modes=['start','other'])),
                   scope=dict(common,level='operating'))
        selected=dict(criterion='scope',outside_contracts=['not_run'],modes=['start'],
                      whole=['whole'],origin=dict(whole=dict(id='whole'),sliced=dict(id='start_only')))
        checks=[dict(id=k,kind='signal',ref='src',retired=k=='retired',passed=v)
                for k,v in [('met',True),('changed',False),('missing',None),('retired',True)]]
        effects=dict(rows=[dict(signal='flag',generated=False,settled=True,changed=True),
                           dict(signal='aux',generated=True,settled=True,changed=True)])
        _,_,result=nominal(item,dict(operating_scope=selected,contract_results=checks,
                                    service_effects=effects),proof)
        self.assertEqual(result['summary']['records'],2)
        self.assertEqual(result['summary']['selected'],1)
        row=next(x for x in result['rows'] if x['ref']=='src')
        self.assertEqual(row['signals'],['flag'])
        self.assertEqual(row['steady'],1)
        self.assertEqual(row['observed'],['whole'])
        self.assertEqual(row['excerpts'],['start_only'])
        self.assertEqual(row['selected_modes'],['start'])
        self.assertEqual(row['excluded_checks'],1)
        self.assertEqual(row['failed'],['changed'])
        self.assertEqual(row['passed'],['met'])
        self.assertEqual(row['pending'],['missing'])
        self.assertFalse(row['acceptance'])
        self.assertFalse(result['summary']['approval'])
