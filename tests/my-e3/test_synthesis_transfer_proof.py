from unittest import TestCase
import test_mcp
from engine.panel_transfer_proof import prove


def case(use,goal='P & V'):
    # P is a dry indication realised on V. The consumer must independently
    # suppress an invalid measurement when the telemetry rail is absent.
    m=dict(order=['P','RUN'],inputs=dict(A={},V={}),logic=dict(P=dict(expr='A'),RUN=dict(expr=goal)),
           arcs=[('A','P'),('P','RUN'),('V','RUN')])
    records=dict(supply_map={},coils=[],wire_contacts=[],circuits=[])
    for n,d,s,p in [('P','A','V',True),('RUN','P',use,False)]:
        records['circuits'].append(dict(signal=n,source='start',request='end',reset=None,
                                supply=s,predicate=p,branches={'SET':[n]}))
        records['wire_contacts'].append(dict(id=n,owner=n,drive=d,kind='no',left='start',right='end'))
    return m,records


class Comparison(TestCase):
    def test_keep_raw_difference_and_prove_consumer(self):
        result=prove(*case('DRY'))
        self.assertEqual(result['summary']['raw_gaps'],1)
        self.assertEqual(result['summary']['contained'],1)
        self.assertFalse(result['rows'][0]['raw']['example']['V'])
        self.assertEqual(result['rows'][0]['consumers'],['RUN'])
        self.assertTrue(result['rows'][1]['passed'])

    def test_unprotected_use_is_detected(self):
        result=prove(*case('DRY','P'))
        self.assertEqual(result['summary']['contained'],0)
        self.assertEqual(result['summary']['mismatched'],1)
        self.assertEqual(result['rows'][1]['counterexample'],{'A':True,'V':False})

    def test_conditional_proof_is_not_evidence_of_energized_feedback(self):
        from engine.panel_service_domain import inspect
        m,d=case('DRY','P')
        m.update(operating_scope=dict(profile='nominal'))
        m['inputs']=dict(A=dict(kind='feedback',feedback_supply='V'),V=dict(kind='supply'))
        d['transfer_proof']=prove(m,d)
        checks=d['transfer_proof']['rows']
        self.assertFalse(checks[1]['passed'])
        self.assertEqual(checks[1]['when']['terms'],[dict(input='A',supply='V')])
        self.assertFalse(checks[1]['when']['unconditional'])
        plant=[dict(t=0,delta={}),dict(t=5,delta={'V':1})]
        contacts=[dict(t=0,delta={}),dict(t=6,delta={'V':1})]
        d['scenarios']=[dict(id='obs',trace=plant)]
        d['service_motion']=dict(cases=[dict(id='obs',field=True,trace=contacts)])
        d['service_trace']=dict(summary=dict(static=0),functions=[
            dict(signal=k,generated=False,direct=True,transfer=False,seen=[0])for k in ('P','RUN')])
        initial=inspect(d)
        self.assertEqual(initial['summary']['origins'],['RUN'])
        self.assertEqual(initial['summary']['inactive'],2)
        self.assertEqual(initial['summary']['conditional'],0)
        self.assertFalse(initial['summary']['approved'])
        self.assertEqual(initial['summary']['under_power'],0)
        d['source_states']=[dict(id='normal',state={'V':True},unresolved=[])]
        d['supply_map']={'V':dict(found=True,pair=['L','N'])}
        matched=inspect(d)
        self.assertEqual(matched['summary']['under_power'],2)
        self.assertEqual(matched['summary']['inactive'],2)
        self.assertEqual(matched['summary']['powered_origins'],['V'])
        d['source_states'][0]['unresolved'].append('power assignment')
        self.assertEqual(inspect(d)['summary']['under_power'],0)
        plant.append(dict(t=10,delta={'A':1}))
        contacts.append(dict(t=11,delta={'A':1}))
        self.assertEqual(inspect(d)['summary']['conditional'],2)
        contacts.append(dict(t=12,delta={'V':0}))
        updated=inspect(d)
        self.assertEqual(updated['summary']['outside'],2)
        self.assertEqual(updated['conditions'][0]['periods'][0]['contact']['first'],12)
        self.assertEqual(updated['summary']['unconditional'],0)
        self.assertFalse(checks[1]['passed'])

    def test_independent_check_of_contact_polarity(self):
        m,d=case('V')
        d['wire_contacts'][1]['kind']='nc'
        result=prove(m,d)
        self.assertFalse(result['rows'][1]['passed'])
        self.assertTrue(result['rows'][1]['counterexample']['V'])
        self.assertFalse(result['summary']['approval'])

    def test_inline_expression_cannot_drive_a_physical_pole_itself(self):
        m,d=case('V')
        d['circuits']=d['circuits'][1:]
        d['embedded']=[dict(signal='P',parents=['RUN'])]
        q=prove(m,d)['rows']
        self.assertFalse(q[0]['uses_proved'])
        self.assertEqual(q[1]['discrepancies'],['orphan:P'])
