from unittest import TestCase
from copy import deepcopy
import test_mcp
from engine.panel_release_outage import contrast,common_phase,cut_instead,line_off
from engine.panel_power import power
from test_synthesis_release_path import fixture


class Outage(TestCase):
    def test_do_not_turn_failed_branch_on_when_the_line_returns(self):
        c=dict(steps=[dict(t=0,set={'V':True,'Y':True}),
                      dict(t=7,set={'V':False}),
                      dict(t=9,set={'X':True}),
                      dict(t=11,set={'Y':False}),
                      dict(t=13,set={'V':True})])
        saved=deepcopy(c)
        times,q=contrast(c,dict(V=False,Y=False),'V','Y')
        self.assertEqual(c,saved)
        self.assertEqual(times,[7])
        self.assertEqual([x['set'].get('Y')for x in q['steps']],[True,False,None,False,None])

    def test_restored_from_independent_line(self):
        c=dict(steps=[dict(t=0,set={'V':True,'Y':True}),
                      dict(t=7,set={'V':False}),dict(t=10,set={'V':True})])
        _,q=contrast(c,dict(V=False,Y=False),'V','Y')
        self.assertEqual([x['set']['Y'] for x in q['steps']],[True,False,True])

    def test_no_inference_across_phases_or_same_fuse(self):
        net=power(fixture(),banks=[])
        p={r['id']:r['conductors']for r in net['ports']}
        v=p['VOLT']
        u=p['GUARD']
        self.assertIsNone(common_phase(net,[v[0],v[-1]],u,'VOLT','GUARD'))
        self.assertIsNone(common_phase(net,u,u,'GUARD','GUARD'))
        self.assertIsNone(common_phase(net,[v[1],'WRONG.N'],u,'VOLT','GUARD'))
        a,b=common_phase(net,[v[1],v[-1]],u,'VOLT','GUARD')
        self.assertEqual(a['left'],b['left'])
        self.assertNotEqual(a['id'],b['id'])

    def test_only_one_real_loss_is_replaced(self):
        c=dict(field=[dict(t=i,live=z)for i,z in enumerate([[],['B'],['A','B'],['A'],[],['B'],['A']])])
        saved=deepcopy(c)
        at=line_off(c,'B')
        q,end=cut_instead(c,'B',at)
        self.assertEqual((at,end),(3,5))
        self.assertEqual(c,saved)
        self.assertEqual([j['live'] for j in q['field']],[[],['B'],['A','B'],['A','B'],['B'],['B'],['A']])
