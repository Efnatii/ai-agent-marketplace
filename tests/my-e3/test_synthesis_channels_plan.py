from unittest import TestCase
from copy import deepcopy
from itertools import product, permutations

import test_mcp
from engine.panel_ports import bank
from engine.panel_port_design import project


def run(slots, size=3, aliases=(), local=()):
    members = [dict(interface=chr(ord('A')+n), **({'slot':s} if s else {})) for n,s in enumerate(slots)]
    members.extend(dict(interface=x, same_as=y) for x,y in aliases)
    ok, audit = bank(dict(members=members, size=size, bundle='line'))
    m = {x['interface'] for x in members}
    model = dict(external={k:dict(direction='through', expression=k) for k in m},
                 inputs={k:dict(domain='DRY',kind='external') for k in m})
    feed = [dict(audit, passed=ok, ref='R', test='T')]
    frozen = deepcopy(feed)
    result = project(model,feed,[dict(id=x,local=['Y'])for x in local])[0]
    assert feed == frozen
    return ok,result


class ChannelPlans(TestCase):
    def test_exact_cost_for_all_small_assignments(self):
        for slots in product((1,2,3,None),repeat=4):
            ok,row = run(slots)
            optimum = min(sum(w!=s for w,s in zip(slots,perm)) for perm in permutations((1,2,3,4)))
            self.assertTrue(row['optimal'])
            self.assertEqual((row['extra'],row['changed']),(1,optimum))
            self.assertFalse(row['unchanged_satisfies'])
            self.assertFalse(ok)

    def test_dry_conflict_witness_no_assignment(self):
        ok,r=run([1,1,2,2],local=['A'])
        self.assertFalse(ok)
        self.assertEqual(r['extra'],1)
        self.assertEqual(r['changed'],2)
        clash = r['ambiguous'][0]
        self.assertEqual(clash['local'],['A'])
        self.assertEqual(clash['example']['alternative_only'],'B')
        self.assertFalse(r['applied'] or r['physical_approval'])

    def test_references_share_only_when_declared(self):
        ok,row=run([1,2],size=2,aliases=[('C','B'),('D','C')])
        self.assertTrue(ok and row['unchanged_satisfies'])
        self.assertEqual(row['aliases'],{'C':'B','D':'B'})
        self.assertEqual(len(row['placement']),2)
        bad,replaced=run([1,2,None])
        self.assertIsNone(bad)
        self.assertFalse(replaced['unchanged_satisfies'])
        self.assertEqual((replaced['changed'],replaced['extra']),(1,0))
