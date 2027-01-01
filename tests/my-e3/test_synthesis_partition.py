from unittest import TestCase
from itertools import product

import test_mcp
import z3
from engine import formula as F, formal
from engine.panel_partition import partition, cost
from engine.panel_control import stage,closed,traverses
from collections import Counter


def verify(case,expression,expected):
    a=F.parse(expression)
    names=sorted(F.names(a))
    env={k:z3.Bool(k)for k in names}
    start=F.normalize(a)
    cut,status=partition(start)
    case.assertLessEqual(status['visited'],96)
    case.assertEqual(expected,cost(cut)[0])
    checker=z3.Solver()
    checker.add(formal.expr(a,env)!=formal.expr(cut,env))
    case.assertEqual(checker.check(),z3.unsat)
    points=[]
    stage(Counter(),'O','s','e',cut,points,'SET')
    for row in product([False,True],repeat=len(names)):
        sample=dict(zip(names,row))
        case.assertEqual(bool(F.ref(a,sample)),bool(traverses(closed(points,sample),'s','e')))
    return cut


class PartialFactor(TestCase):
    def test_partial_series_and_parallel(self):
        verify(self,'A & B | A & C | D',4)
        verify(self,'(~A | B) & (~A | C) & D',4)
        verify(self,'A & B & F | A & C & F | D & E | D & G',7)

    def test_mixed_senses_keep_both_faces(self):
        z=verify(self,'A & B | ~A & C | A & D',5)
        self.assertIn(('no','A'),F.leaves(z))
        self.assertIn(('nc','A'),F.leaves(z))
        _,info=partition(F.normalize(F.parse('A&B|C&D|A&D|B&C')),budget=1)
        self.assertLessEqual(info['visited'],1)
        self.assertFalse(info['explored_all_splits'])
