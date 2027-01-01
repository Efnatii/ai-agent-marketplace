"""One source is not many decisions, and an owner's old review cannot float."""
from copy import deepcopy
import unittest
import test_mcp
from engine.common import digest
from engine.panel_authority import guard,OWNER
from engine.panel_basis import live_reviews,_scope,confirm
from engine.panel_solve import solve
from test_synthesis_search import subject


def context():
    case=subject()
    case['reviews']=[dict(id='R1',parent=10,requirements=['TASK'],state='pending',
                     changed=['logic.UNLIKE'],dependent=['logic.LIGHT','logic.ENABLE'])]
    return case


class ReviewTests(unittest.TestCase):
    def test_one_origin_multiple_edges_and_preserved_queue(self):
        exp=context()
        totals,proof,data=solve(exp)
        self.assertEqual(len(data['basis_queue']),1)
        item=data['basis_queue'][0]
        self.assertEqual(item['ref'],'TASK')
        self.assertEqual(sorted(item['direct']),['ENABLE','LIGHT','UNLIKE'])
        self.assertEqual(totals['basis_queue']['assignments'],3)
        self.assertFalse(item['accepted'])
        self.assertEqual(proof['TASK']['level'],'review')
        self.assertEqual(exp['reviews'][0]['id'],'R1')

    def test_unrelated_seed_and_real_dependency_change(self):
        old=context()
        trial=deepcopy(old)
        trial['applicability_log']=[dict(ref='TASK',requests=['R1'],parent_digest=digest(old),
                                             footprint=_scope(old)('TASK'),approval=False)]
        with self.assertRaises(ValueError):guard(old,trial)
        guard(old,trial,authority=OWNER)
        trial['settings']['seed']=738
        self.assertEqual(list(live_reviews(trial))[0]['requirements'],[])
        trial['modules'][1]['logic']['UNLIKE']['expr']='LOW'
        self.assertEqual(list(live_reviews(trial))[0]['requirements'],['TASK'])

    def test_cannot_relabel_a_pending_review(self):
        old=context()
        trial=deepcopy(old)
        trial['reviews'][0]['dependent']=[]
        with self.assertRaises(ValueError):guard(old,trial)
        with self.assertRaises(ValueError):confirm('x',1,'digest','TASK',1,'abc','u','e','note')
