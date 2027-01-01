"""Independent event and owner policy checks on a synthetic switch and bus."""
import unittest
from copy import deepcopy
import test_mcp

from engine.panel_authority import guard
from engine.panel_observer import bind,apply
from engine.panel_faults import reference_checks
from engine.panel_jobs import core_key


def fixture():
    first=dict(t=40,expr='READY & RUN')
    case=dict(id='lab',expect=[dict(t=0,expr='~RUN'),first,dict(t=60,expr='~RUN')],
              steps=[dict(t=0,set={})],field=[dict(t=0,live=[])],duration=60)
    model=dict(inputs={'READY':{}},logic={'RUN':{}},duties={'D':{}},scenarios={'lab':case})
    obs=dict(case='lab',previous=deepcopy(first),from_ms=0,until_ms=60,chain=[
        dict(title='Run',expr=first['expr'],when=dict(event='command',duty='D',role='drive',to=True),maintain='READY'),
        dict(title='Stop',expr='~RUN',when=dict(event='switch',duty='D',role='drive',position=False),later=True)])
    rules=dict(observer_log=[dict(fingerprint='owner',rules=[obs])])
    events=[dict(t=15,**obs['chain'][0]['when']),dict(t=25,**obs['chain'][1]['when'])]
    trace=[dict(t=0,delta={'READY':1}),dict(t=15,delta={'RUN':1}),dict(t=25,delta={'RUN':0})]
    return model,rules,events,trace


class PlantObserver(unittest.TestCase):
    def test_complete_ordered_and_old_snapshot(self):
        m,r,events,trace=fixture()
        original=m['scenarios']['lab']
        bind(m,r)
        case=m['scenarios']['lab']
        report,checks,_=apply(case,events,trace,{})
        self.assertTrue(report['passed'])
        self.assertEqual(len(checks),3)
        self.assertFalse(report['previous']['passed'])
        self.assertEqual(report['events'][1]['elapsed_ms'],10)
        self.assertEqual(len(original['expect']),3)
        self.assertEqual(len(case['expect']),2)
        self.assertEqual(report['previous']['use'],'comparison')

    def test_missing_repeated_wrong_order_and_drop(self):
        m,r,events,trace=fixture()
        bind(m,r)
        case=m['scenarios']['lab']
        baseline=apply(case,events,trace,{})[1]
        for kind,bad,history in [
            ('absent',events[1:],trace),('never stopped',events[:1],trace),
            ('duplicate',events+[events[1]],trace),('wrong order',events[::-1],trace),
            ('zero delay',[events[0],dict(events[1],t=15)],trace),
            ('no condition',events,[dict(t=0,delta={}),*trace[1:]]),
            ('interruption',events,[*trace[:2],dict(t=16,delta={'READY':0}),dict(t=18,delta={'READY':1}),trace[2]])]:
            with self.subTest(kind=kind):
                report,checks,_=apply(case,bad,history,{})
                self.assertFalse(report['passed'])
                failed=[c for c in checks if not c['passed']]
                self.assertTrue(failed)
                reference_checks(dict(checks=baseline),case,failed)
                self.assertTrue(any(x.get('baseline_passed')for x in failed))
    def test_cannot_weaken_point(self):
        m,r,_,_=fixture()
        r['observer_log'][0]['rules'][0]['chain'][0]['expr']='RUN'
        with self.assertRaises(ValueError):bind(m,r)
    def test_cli_only_owner(self):
        _,r,_,_=fixture()
        base=dict(profile='mixed-panel/1',kind='registry',registry=dict(source='X',records=[],criteria=[]))
        with self.assertRaises(ValueError):guard(base,dict(base,**r))

    def test_no_cache_fallback(self):
        _,r,_,_=fixture()
        base=dict(registry={},modules=[],settings={})
        self.assertNotEqual(core_key(base,'a'),core_key(dict(base,**r),'a'))
