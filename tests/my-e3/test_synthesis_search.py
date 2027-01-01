"""Only the test verifier corrupts its own in-memory specimen. No project edits."""
from copy import deepcopy
import unittest

import test_mcp
from engine.panel_examples import read
from engine.panel_rules import policy
from engine.panel_solve import solve
from engine.panel_equivalence import compare, same_traces


def subject():
    doc=read('staircase')
    modules=doc['compose']['modules']
    logic=modules[1]['logic']
    logic['ENABLE']=dict(logic['UNLIKE'],title='Выбор',expr='UNLIKE')
    logic['LIGHT']['expr']='ENABLE'
    return dict(profile='mixed-panel/1',kind='assembly',registry=doc['register'],
                parents=[],embedded=True,modules=modules,settings=policy(dict(synthesis={})))


class Search(unittest.TestCase):
    def test_candidate_has_consumer_evidence(self):
        exp=subject()
        stat,_,res=solve(exp)
        self.assertTrue(stat['passed'])
        self.assertTrue(stat['mapping']['improved'])
        cap=res['compiled_predicates']['UNLIKE']
        self.assertEqual(cap['targets'],['ENABLE'])
        self.assertFalse(cap['independent_terminal'])
        self.assertGreater(len(cap['contacts']),0)
        self.assertTrue(res['wire_equivalence']['passed'])
        self.assertTrue(res['mappings'][0]['review']['traces']['scenarios']['identical'])

    def test_one_predicate_at_independent_consumers_only(self):
        exp=subject()
        logic=exp['modules'][1]['logic']
        del logic['ENABLE'],logic['UNLIKE']['supply']
        logic['LIGHT']['expr']='UNLIKE'
        for i in range(10):
            logic['READY_'+str(i)]=dict(logic['UNLIKE'],expr='UNLIKE',supply='AUX_DC',role='indicator')
        exp['settings']=policy(dict(synthesis=dict(predicates=4,replay=1,goal='count')))
        stat,_,res=solve(exp)
        study=stat['mapping']
        self.assertTrue(stat['passed'])
        self.assertEqual(study['inserted'],1)
        self.assertLess(study['result']['count'],study['base']['count'])
        seen={r['output'] for r in res['wire_contacts'] if r['drive']=='UNLIKE'}
        self.assertTrue(seen)
        self.assertNotIn('LIGHT',seen)
        self.assertIn('LIGHT',{r['output'] for r in res['wire_contacts'] if r['drive']=='LOW'})
        self.assertTrue(res['wire_equivalence']['passed'])
        self.assertTrue(res['mappings'][0]['review']['traces']['scenarios']['identical'])

    def test_screening_cache_keeps_the_whole_dependency(self):
        from unittest.mock import patch
        from engine.panel_wired import Compiled
        from engine.panel_equivalence import proof_footprint
        exp=subject()
        del exp['settings']['synthesis']
        _,_,res=solve(exp)
        peer=deepcopy(res)
        slot=next(c for c in peer['circuits'] if c['signal']=='LIGHT')
        end=slot['request']
        slot['request']='RENAMED'
        for c in peer['wire_contacts']:
            if c['output']=='LIGHT':
                for key in ['left','right']:
                    if c[key]==end:c[key]=slot['request']
        memo=set()
        before=compare({},res,peer,proven=memo)
        self.assertTrue(before['passed'])
        self.assertTrue(memo)
        with patch('engine.panel_equivalence.query',side_effect=AssertionError('repeated proof')):
            self.assertEqual(before,compare({},res,peer,proven=memo))
        def contract():
            return proof_footprint(Compiled({},peer),('LIGHT','SET'),{'ENABLE'})
        old=contract()
        upstream=next(c for c in peer['wire_contacts'] if c['output']=='ENABLE')
        upstream['mechanical']='no' if upstream.get('mechanical',upstream['kind'])=='nc' else 'nc'
        self.assertNotEqual(old,contract())
        next(p for p in peer['coils']if p['driver']=='ENABLE')['supply']='OTHER'
        self.assertFalse(compare({},res,peer,proven=memo)['passed'])
        self.assertEqual(len(memo),1)

    def test_polarity_or_supply_cannot_be_ignored(self):
        inp=subject()
        del inp['settings']['synthesis']
        _,_,res=solve(inp)
        bad=deepcopy(res)
        contact=next(p for p in bad['wire_contacts'] if p['output']=='LIGHT')
        contact['mechanical']='nc' if contact.get('mechanical','no')=='no' else 'no'
        diff=compare({},res,bad)
        self.assertFalse(diff['passed'])
        self.assertEqual(diff['proofs'][0]['status'],'sat')
        self.assertTrue(diff['proofs'][0]['counterexample'])
        bad=deepcopy(res)
        r=next(p for p in bad['coils'] if p['driver']=='ENABLE')
        r['supply']='OTHER'
        self.assertFalse(compare({},res,bad)['passed'])
        altered=deepcopy(res)
        altered['scenarios'][0]['events'][0]['t']+=1
        self.assertFalse(same_traces(res,altered)['scenarios']['identical'])
