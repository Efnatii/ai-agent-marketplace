"""Passive branches need proof at every receiving point."""
from copy import deepcopy
import unittest
import test_mcp
from engine.panel_embedded import review
from engine.panel_rules import join,policy
from engine.panel_solve import solve
from test_synthesis_search import subject


class Embedded(unittest.TestCase):
    def test_shared_factor_requires_the_same_outer_truth_table(self):
        from engine.panel_inline import witness
        from engine.panel_control import parse
        # The second branch also mentions Y. Its value is fixed by Z.
        base=parse('X & Y')
        condition=parse('P & (X | Z) & (Y | Z)')
        self.assertEqual(witness(base,condition,'P',(),())[0],'unsat')
        st,pair=witness(base,condition,'P',(),(),shared=True)
        self.assertEqual(st,'sat')
        self.assertEqual(pair[2],[0,1])
        # Without a common mask the second branch changes as well.
        self.assertEqual(witness(base,parse('P & X & Y'),'P',(),(),shared=True)[0],'unsat')

    def test_dry_output_keeps_both_paths(self):
        exp=subject()
        logic=exp['modules'][1]['logic']
        del logic['ENABLE'],logic['UNLIKE']['supply']
        logic['LIGHT']['expr']='NOTIFY'
        logic['NOTIFY']=dict(logic['UNLIKE'],expr='UNLIKE',role='dry')
        exp['settings']=policy({})
        _,_,data=solve(exp)
        item=data['passive_map']['UNLIKE']
        self.assertEqual(item['targets'],['LIGHT','NOTIFY'])
        self.assertTrue(item['complete'])
        data['inline_terms']=[r for r in data['inline_terms']if r['output']!='LIGHT']
        self.assertFalse(review(join(exp),data)['UNLIKE']['complete'])

    def test_external_signal_needs_all_receivers(self):
        exp=subject()
        logic=exp['modules'][1]['logic']
        del logic['ENABLE'],logic['UNLIKE']['supply']
        logic['LIGHT']['expr']='UNLIKE'
        logic['TELL']=dict(logic['UNLIKE'],expr='UNLIKE',supply='AUX_DC',role='indicator')
        exp['settings']=policy({})
        _,_,data=solve(exp)
        item=data['passive_map']['UNLIKE']
        self.assertTrue(item['complete'])
        self.assertEqual(item['targets'],['LIGHT','TELL'])
        self.assertFalse(item['independent_terminal'])
        model=join(exp)
        missing=deepcopy(data)
        missing['inline_terms']=missing['inline_terms'][:1]
        self.assertFalse(review(model,missing)['UNLIKE']['complete'])
        wrong=deepcopy(data)
        wrong['inline_terms'][0]['contacts']=['OTHER.PIN']
        self.assertFalse(review(model,wrong)['UNLIKE']['complete'])
        blocked=deepcopy(data)
        blocked['inline_terms'][0].update(matched=False,status='coupled')
        self.assertFalse(review(model,blocked)['UNLIKE']['complete'])
