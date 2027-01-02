from copy import deepcopy
from unittest import TestCase
import test_mcp
from engine.panel_compare import recovered_controls
from engine.panel_operators import report


class Reallocation(TestCase):
    def source(self):
        old={'findings':[dict(id=tag,signals=['IX'],count=1) for tag in ['overdrawn','controls']]}
        g=dict(owner='SB1',group=2,drive='IX',contacts=['test'],mechanical='nc',
               pins=[['11','12']],assigned=True,source='RX',targets=['block'])
        demand=dict(signal='IX',groups=1,physical_demand={'nc':1},uses=[dict(g)],fits=True)
        device=dict(signal='IX',owner='SB1',assigned=[2],matched=True,terminals=True,
                    slots=[dict(number=2,article='B',pins=['11','12',None])],
                    actual=deepcopy(demand['uses']),kit={'bom':[{'article':'B'}]})
        new=dict(operator_assemblies=[device],input_demand=[demand],group_usage=[g])
        return old,new,['diagnosis.controls','diagnosis.overdrawn']

    def test_no_credit_by_deleting_or_renaming(self):
        a,b,k=self.source()
        self.assertEqual(sorted(recovered_controls(a,b,k)),k)
        for r in ('operator_assemblies','input_demand','group_usage'):
            copy=deepcopy(b)
            copy[r].clear()
            self.assertFalse(recovered_controls(a,copy,k))
        for variant in (dict(owner='SB2'),dict(group=3),dict(assigned=False),dict(pins=[['12','11']])):
            self.assertFalse(recovered_controls(a,dict(b,group_usage=[dict(b['group_usage'][0],**variant)]),k))
        b['group_usage']*=2
        self.assertFalse(recovered_controls(a,b,k))

    def test_no_credit_against_degraded_evidence(self):
        a,b,k=self.source()
        b['operator_assemblies'][0]['slots'][0]['article']=None
        self.assertEqual(recovered_controls(a,b,k),{})
        a,b,k=self.source()
        b['input_demand'][0]['fits']=None
        self.assertEqual(recovered_controls(a,b,k),{})
        a,b,k=self.source()
        b['input_demand'][0]['physical_demand']['no']=1
        self.assertEqual(recovered_controls(a,b,k),{})

    def test_demand_must_precede_operator_report(self):
        with self.assertRaises(ValueError):
            report(dict(settings=dict(controls=dict(IX={}))),dict(input_mechanisms=[
                dict(signal='IX',kit={'bom':[]})]))
