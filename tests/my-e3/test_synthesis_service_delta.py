"""Only observed transitions may be paired. No extra run is made by a comparison."""
from unittest import TestCase
import test_mcp
from engine.panel_service_delta import align,sequence
from engine.panel_service_motion import output_edges


class TracePairing(TestCase):
    def test_distinguish_constant_and_inverted(self):
        b=align([0],[0],20,[])
        self.assertEqual((b['status'],b['low'],b['start']),('quiet',None,[1,1]))
        x=align([0,7,11],[2,9,14],17,[])
        self.assertEqual((x['status'],x['low'],x['high'],x['unequal_ms']),('lag',2,3,7))
        self.assertEqual([r['level'] for r in x['deltas']],[1,0,1])

    def test_new_stimulus_excludes_old_pulse(self):
        v=align([7,20],[12,23],30,[0,12])
        self.assertEqual((v['lost'],v['extra'],v['status']),([7],[12],'different'))
        v=align([7,10],[10,17],20,[0])
        self.assertEqual(v['lost'],[7])
        self.assertEqual(v['extra'],[10])

    def test_transient_and_unfinished(self):
        row=align([],[12,19],20,[])
        self.assertEqual((row['extra'],row['unequal_ms'],row['status']),([12,19],7,'different'))
        self.assertEqual(align([],[20],20,[])['status'],'end')
        row=sequence([dict(t=0,delta={'A':1})],[dict(t=0,delta={'A':1}),dict(t=5,delta={'B':1})],
                     dict(at=5),10,{'A':{},'B':dict(generated=True)},'1','A',True)
        self.assertEqual(row['counts'],dict(quiet=1))
        self.assertEqual(row['rows'][1]['before_command'],[0,0])

    def test_extraneous_terminal_must_not_borrow_the_next_command(self):
        src=dict(trace=[dict(t=8,delta={'ACT':1})])
        actual=dict(trace=[dict(t=2,delta={'ACT':1})],
                    pole_events=dict(terminal_trace=[dict(t=3,delta={'ACT':1})]))
        rows=output_edges(src,actual,{'ACT':'M'})
        self.assertEqual((rows[0]['reference'],rows[0]['terminal']),([],3))
