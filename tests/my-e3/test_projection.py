"""Visual projections must preserve evidence, chronology and signal semantics."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_view import frame_terms, sample_index
from engine import formula as F


class Projection(unittest.TestCase):
    def test_formula_is_distinct_from_observed_output(self):
        names=['X','Y','Z','OUT']
        rule=dict(expr='X | ~Y',reset='~Z',required='Y & Z',intent='X & Z')
        frames=[dict(seq=k+1,flags=bytes((k>>i)&1 for i in range(4)).hex())for k in range(16)]
        terms=frame_terms(dict(frame_signals=names,frames=frames,logic={'OUT':rule}))
        for label,s in rule.items():
            t=F.parse(s)
            for i,f in enumerate(frames):
                values=dict(zip(names,bytes.fromhex(f['flags'])))
                self.assertEqual(int(terms['OUT'][label]['levels'][i]),int(F.ref(t,values)))
        self.assertNotEqual(terms['OUT']['expr']['levels'], '0'*8+'1'*8)

    def test_unknowns_are_not_zero(self):
        for byte in ('ff',''):
            data=dict(frame_signals=['X'],frames=[dict(seq=1,flags=byte)],logic={'OUT':dict(expr='~X')})
            self.assertEqual(frame_terms(data),{})

    def test_shared_states_are_separate_events(self):
        frames=[dict(seq=4,flags='01'),dict(seq=7,flags='00')]
        def run(k,delta,t):
            return dict(id=k,duration=15,trace=[dict(t=0,delta={}),dict(t=t,delta=delta),dict(t=15,delta={})])
        d=dict(frames=frames,frame_signals=['S'],scenarios=[run('A',{'S':1},5),run('B',{'S':1},8),
              dict(run('C',{},6),uncertain=['input'])])
        table=sample_index(d)
        self.assertEqual(table['A']['steps'],[[0,7],[5,4],[15,4]])
        self.assertEqual(table['B']['steps'],[[0,7],[8,4],[15,4]])
        self.assertNotIn('C',table)
