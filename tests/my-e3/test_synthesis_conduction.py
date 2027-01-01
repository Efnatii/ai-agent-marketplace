"""Static circuit reductions retain reverse feeds, loops and rail loss."""
from itertools import product
import unittest

import test_mcp
import z3

from engine.panel_equivalence import path
from engine.panel_wired import path_level


class Conduction(unittest.TestCase):
    def test_bridge_both_supply_directions(self):
        names=('x','y','u','v','a','b')
        lines=[
            ('s','p','x',None,False,True),
            ('q','s','y','a',False,True),
            ('q','p','u',None,False,True),
            ('t','q','v','b',True,False),
            ('t','p','y','b',True,True),
            ('s','p','v',None,False,True),
            ('q','leaf','v','a',False,False),
            ('leaf','leaf','x','b',False,True)]
        for source,end,rail in [('s','t','a'),('t','s','DRY'),('p','q','b'),('s','none','DRY'),('s','s','a')]:
            cond=(source,end,rail,names)
            result=path(cond,lines,z3.Bool)
            for values in product([False,True],repeat=len(names)):
                state=dict(zip(names,values))
                expected=path_level(cond,lines,state)
                pairs=[(z3.Bool(k),z3.BoolVal(v))for k,v in state.items()]
                actual=z3.simplify(z3.substitute(result,*pairs))
                self.assertEqual(z3.is_true(actual),expected,(cond,state))

    def test_disconnected_return(self):
        self.assertTrue(z3.is_false(path(('s','t','DRY',()),(),z3.Bool)))
