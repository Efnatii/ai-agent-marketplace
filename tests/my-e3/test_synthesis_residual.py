import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_residual import scan,synthesize
from z3 import Abs,Or,Real,Solver,unsat


class Residual(unittest.TestCase):
    def test_bounds(self):
        data=scan(4)
        self.assertEqual([data[key]for key in ('explored','connected','exact')],[63,38,1])
        self.assertEqual(sorted((v['count'],v['divisor'])for v in data['front']),[(3,2)]*4+[(6,1)])
        x=[Real('x_'+str(i))for i in range(4)]
        for q in data['variants']:
            if q['connected']:
                s=Solver()
                s.add(*[Abs(x[a]-x[b])*q['divisor']<1 for a,b in q['pairs']])
                s.add(Or(*[Abs(u-v)>=1 for u in x for v in x]))
                self.assertEqual(s.check(),unsat)
            if q['exact']:continue
            w=q['counterexample']
            y=w['potentials']
            self.assertLess(max(abs(y[a]-y[b])for a,b in q['pairs']),1)
            self.assertGreater(abs(y[w['pair'][0]]-y[w['pair'][1]]),1)

    def test_wrong_port(self):
        t=dict(role='low_voltage',pins=['u','u'],device='',source='x',duty='y',
               signal='LOW',service='c',refs=['source'])
        self.assertEqual(synthesize({'instrument_channels':[t]})['summary']['invalid'],1)
        self.assertIsNone(synthesize({}))
        self.assertEqual(scan(5)['error'],'unsupported_pin_count')
