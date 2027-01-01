"""The operating envelope is a measurement, not an approval."""
from unittest import TestCase
import test_mcp
from engine.panel_service_delta import sequence
from engine.panel_service_effects import collect, routes
from engine.panel_release import counts


class EffectScope(TestCase):
    def test_cycle_path_and_common_target(self):
        graph={'a':{'b','d'},'b':{'d','c'},'c':{'a'},'d':set()}
        self.assertEqual(dict(routes(graph,'a',{'c','d'})),{'d':['a','d'],'c':['a','b','c']})

    def test_winding_transient_without_extra_output(self):
        functions=dict(a={},b={},c={})
        cases=[]
        runs=[]
        initial=dict(t=0,delta={'c':1})
        field=[initial,dict(t=2,delta={'b':1})]
        observed=[initial,dict(t=3,delta={'a':1}),dict(t=5,delta={'b':1}),
                  dict(t=10,delta={'a':0})]
        for name,live,events in [('input',False,[initial]),('startup',True,observed)]:
            cases.append(dict(id=name,field=live,
                    winding_trace=[dict(t=3,delta={'coil':1}),dict(t=10,delta={'coil':0})] if live else []))
            runs.append(sequence(field,events,{},20,functions,name,name))
        labels=[dict(signal=n,outputs=['b'] if n=='a' else [],module='m',role='comb',refs=['r'],
                     stale_refs=['r'],basis_current=False,target='drive' if n=='b' else None) for n in functions]
        traces=[dict(signal=n,generated=False,transfer=True,direct=True)for n in functions]
        d=dict(functions=labels,service_trace=dict(functions=traces),service_delta=dict(series=runs),
               external=[dict(id='port',direction='out',expression='c')],
               service_motion=dict(cases=cases),power_components=[dict(id='coil',kind='coil',signal='a')])
        r=collect({},d)
        s=r['summary']
        self.assertEqual((s['settled'],s['paired'],s['same'],s['route']),(3,2,1,3))
        self.assertEqual((s['paired_outputs'],s['edges_paired'],s['with_destination']),(2,1,2))
        self.assertEqual((s['basis_current'],s['powered'],s['input_vectors']),(0,1,1))
        self.assertEqual(s['direct_mismatches'],0)
        transient=next(v for v in r['details']if v['signal']=='a')
        self.assertEqual(transient['energy'][0]['width'],7)
        self.assertEqual(transient['targets'][0]['path'],['a','b'])
        self.assertEqual(transient['targets'][0]['high'],3)
        self.assertFalse(transient['causality'])
        # Two equal traces must have identical output destinations. A read of
        # an unlabelled intermediate in the first trace cannot create an output.
        repeated=dict(runs[-1],id='repeat')
        d['service_motion']['cases'].append(dict(cases[-1],id='repeat'))
        both=collect({},dict(d,service_delta=dict(series=[runs[-1],repeated])))
        first,second=[p for p in both['details'] if p['signal']=='a']
        self.assertEqual(first['targets'],second['targets'])
        self.assertEqual([p['targets'] for p in second['targets']],[['drive']])
        self.assertEqual(second['conflicting'],0)
        view=counts(dict(results=d,summary=dict(operating_scope={'profile':'nominal'},service_effects=s)))
        self.assertEqual(view['nominal_observations'],s)
        self.assertIsNone(view['approved'])
        # If only an unpowered input vector is supplied, a missing column is not a pass.
        d['service_delta']['series']=runs[:1]
        r=collect({},d)
        self.assertEqual(r['summary']['settled'],0)
        self.assertIsNone(r['rows'][0]['settled'])
