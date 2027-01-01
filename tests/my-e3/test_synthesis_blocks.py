from unittest import TestCase
from itertools import product

import test_mcp
import z3
from engine.panel_candidates import previous_blocks,instrument_blocks
from engine.panel_equivalence import path


class AssignmentBlocks(TestCase):
    def test_invariant_needs_two_observations_and_the_same_source(self):
        item=dict(model="B1",source="edition 3",settings={"u":24},
                  physical_confirmed=False,assignment="trial")
        opts={'instruments':{'M':item},'wire_contacts':[dict(drive='M')]}
        rec={instrument_blocks(opts,{'M'})['M']:['A']}
        self.assertFalse(previous_blocks(opts,{'M'},rec))
        next(iter(rec.values())).append('B')
        self.assertEqual(previous_blocks(opts,{'M'},rec),{'M':['A','B']})
        self.assertFalse(previous_blocks(opts,set(),rec))
        self.assertFalse(previous_blocks(dict(opts,wire_contacts=[]),{'M'},rec))
        for key,val in {'settings':{'u':42},'physical_confirmed':True,'source':'edition 4','model':'B2'}.items():
            changed=dict(opts,instruments={'M':{**item,key:val}})
            self.assertFalse(previous_blocks(changed,{'M'},rec))

    def test_bridge_with_reverse_current_and_complement(self):
        # Distinct poles, common actuator, parallel return, isolated islands.
        edges=[('U','a','A',None,False,True),('b','U','C',None,False,True),
               ('b','a','B',None,False,True),('x','y','A',None,False,True),
               ('Z','b','D',None,False,False),('a','Z','C',None,False,False)]
        symbols={k:z3.Bool(k)for k in 'ABCD'}
        value=path(('U','Z','DRY',()),edges,symbols.__getitem__)
        for bits in product([False,True],repeat=4):
            env=dict(zip(symbols,bits))
            connected={'U'}
            for _ in range(len(edges)):
                for a,b,n,_,_,polarity in edges:
                    if env[n]==polarity and {a,b}&connected:connected.update((a,b))
            subst=[(symbols[k],z3.BoolVal(x))for k,x in env.items()]
            self.assertEqual('Z' in connected,z3.is_true(z3.simplify(z3.substitute(value,*subst))))
