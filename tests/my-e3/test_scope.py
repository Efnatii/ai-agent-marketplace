"""Selection, enforceable constraints and transfers are different operations."""
import hashlib
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_source import _literal,_extra_literal
from engine.panel_scope import _validate,references,route,evaluate,check_policies
from engine.panel_material import reconcile,changed_settings
from engine.panel_functional import classify,verify,check_emission


class SourceScope(unittest.TestCase):
    def test_dynamic_label_is_never_an_expression(self):
        def read(expr,fn=_extra_literal):return fn(SimpleNamespace(value=expr,data_type='f'),42,'label')
        link='=HYPERLINK("#"&ADDRESS(2,1),"row ""B""")'
        self.assertEqual(read(link),'row "B"')
        for expr in ('=HYPERLINK(A2,C2)','=HYPERLINK(A1,"prev","last")',
                     '=IF(TRUE,HYPERLINK("first","caption"),"bad")','=A1'):
            with self.assertRaises(ValueError):read(expr)
        with self.assertRaises(ValueError):read(link,_literal)

    def test_require_named_exclusions(self):
        x=dict(id='FIELD',action='omit',match={'selected':False},owner='External',reason='Out of scope')
        plan={'routing':[x]}
        with self.assertRaises(ValueError):_validate(plan)
        x['match']['ids']=['R1']
        _validate(plan)
        src=dict(row=12,id='R1',area='Adjacent',text='Heat losses')
        self.assertEqual(route(src,{},[],plan)['action'],'omit')
        self.assertTrue(route(src,{},['missing'],plan)['conflict'])
        plan['routing'].append(dict(x,id='HEAT',action='check',owner='Cabinet',match={'mentions':['heat']}))
        got=route(src,{},[],plan)
        self.assertEqual(got['owners'],['Cabinet','External'])
        self.assertEqual(got['action'],'screen')
        self.assertEqual(route(src,{'scope':'cross'},[],plan)['action'],'check')

    def test_actual_reference_bytes(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,MY_E3_SOURCES=d):
            p=Path(d)/'data.tsv'
            p.write_bytes(b'old')
            r=dict(source=dict(references={p.name:hashlib.sha256(b'old').hexdigest()}))
            out=references(r)
            self.assertTrue(out[0]['verified'])
            self.assertIsNone(out[0]['transfer'])
            p.write_bytes(b'new')
            self.assertFalse(references(r)[0]['verified'])
            with self.assertRaises(ValueError):references(r,strict=True)

    def test_negated_class_and_literal_quote(self):
        item=dict(id='X',role='exclude_resource',categories=['converter'],ref='R1',
                  quote='No converter',reason='Shared interface')
        source={'R1':dict(row=7,text='No converter')}
        with self.assertRaises(ValueError):check_policies(dict(policies=[dict(item,quote='Converter required')]),source)
        it={'screening':dict(policies=check_policies(dict(policies=[item]),source))}
        control=lambda x:evaluate(it,{},dict(network=dict(devices=x)),{})['policies'][0]
        self.assertTrue(control([dict(kind='CONVERTER',id='A')])['blocking'])
        self.assertIsNone(control([])['passed'])
        self.assertFalse(control([dict(kind='switch',id='B')])['blocking'])

    def test_required_diagnostic_and_shared(self):
        p=dict(id='P',ref='A',role='require')
        items=[dict(id=k,lead='A',selected=True)for k in 'ABC']
        checks=[dict(id=k+'1',ref=k,passed=True,use='condition',experiment='e1')for k in 'AB']
        checks.append(dict(id='A2',ref='A',passed=False,use='probe',experiment='e2'))
        def read():
            return evaluate(dict(screening=dict(rows=items,policies=[p])),{},dict(contract_results=checks),{})
        got=read()
        self.assertEqual(got['families'][0]['untested'],['C'])
        self.assertEqual(len(got['experiments']),2)
        self.assertEqual(got['policies'][0]['diagnostic_failures'],['A2'])
        self.assertTrue(got['policies'][0]['passed'])
        p['tests']=['A1','B1']
        self.assertTrue(read()['policies'][0]['blocking'])
        p['tests']=['A2']
        self.assertTrue(read()['policies'][0]['blocking'])
        self.assertTrue(read()['policies'][0]['diagnostic_only'])

    def test_joint_is_not_a_break_or_a_cross_connection(self):
        from engine.panel_power import live_network,linked
        item=dict(id='JOIN',kind='custom',owner='vendor',wiring_only=True)
        arcs=[dict(id='J'+str(i),device='JOIN',pole=i,kind='custom',gate=None,when=True,
                   left='L'+str(i),right='R'+str(i)) for i in [1,2]]
        net=dict(devices=[item],arcs=arcs,default={})
        with self.assertRaisesRegex(ValueError,'JOIN'):check_emission(net)
        # With actual disconnection the same housing has a function. Do not remove it.
        for a in arcs:a.update(gate='ISOLATE',when=False)
        graph=check_emission(net)
        for opened in (False,True):
            g=live_network(graph,{'ISOLATE':opened})
            self.assertEqual(linked(g,'L1','R1'),not opened)
            self.assertEqual(linked(g,'L2','R2'),not opened)
            self.assertFalse(linked(g,'L1','R2'))
        self.assertEqual(classify(item,[dict(kind='diode')]),'functional')
        self.assertEqual(classify(item,[dict(directional=True)]),'functional')

    def test_semantics_of_disconnect_and_passive_poles(self):
        passive={'id':'X','kind':'custom','identity_transport':True}
        self.assertEqual(classify(passive),'installation')
        for v in (dict(passive,gate='no'),dict(passive,role='test_switch'),dict(passive,fuse=True)):
            self.assertEqual(classify(v),'functional')
        self.assertEqual(classify(passive,[dict(when='closed')]),'functional')
        self.assertEqual(classify({'kind':'unknown'}),'unclassified')
        edges=[dict(pole=i,device='X',left='L'+str(i),right='R'+str(i))for i in (0,1)]
        ok,details=verify({'network':dict(devices=[passive],arcs=edges)})
        self.assertIs(ok,False)
        self.assertEqual([x['right'] for x in details['individual_conductors']],['R0','R1'])
        self.assertIsNone(verify({'network':dict(devices=[dict(kind='unknown',id='U')])})[0])

    def test_numeric_claims_and_uncertain_boundary(self):
        from engine.panel_scope_checks import conditions,evaluate as study
        source={'A':{'text':'Height 1700 mm'},'B':{'text':'120 + 1600,25 + 80 = 1800,25 mm'}}
        b=[dict(ref=k,quote=v['text'])for k,v in source.items()]
        parts=[dict(value=n,role=r)for n,r in [('120','support'),('1600,25','enclosure'),('80','unknown')]]
        q=dict(kind='stack_mm',limit='1700',total='1800,25',parts=parts,basis=b,
               id='DIM',owner='Cabinet',use='diagnostic',interpretation='check the envelope')
        def check(**kw):
            inputs=conditions({'comparisons':[dict(q,**kw)]},source)
            return study({'screening':{'comparisons':inputs}},{},{},{})[0]
        self.assertIsNone(check()['passed'])
        self.assertTrue(check()['values']['matches_total'])
        self.assertTrue(check()['values']['stack_minus_limit_mm']>0)
        parts[-1]['role']='clearance'
        self.assertTrue(check()['passed'])
        parts[0]['role']='enclosure'
        self.assertFalse(check()['passed'])
        self.assertTrue(check(use='condition')['blocking'])
        with self.assertRaises(ValueError):check(limit='700')
        with self.assertRaises(ValueError):check(total='1800')
        with self.assertRaises(ValueError):check(parts=[*parts,parts[-1]])

    def test_offered_bodies_are_not_independent_channels(self):
        from engine.panel_scope_checks import conditions,evaluate as study
        src={'A':{'text':'Redundancy n+1'},'B':{'text':'Cabinet and battery'}}
        q=dict(kind='capacity_n_plus',basis=[dict(ref=k,quote=v['text'])for k,v in src.items()],
               id='UNIT',owner='Supply',interpretation='One module in the offered package',use='condition',
               reserve=1,offered=1,measure='PS',channels='N',unit_va='UNIT',demand_va='REQUIRED')
        limits=conditions({'comparisons':[q]},src)
        m={'measures':{'PS':{'values':{'N':3,'UNIT':100,'REQUIRED':101}}}}
        def check(meta={}):
            return study({'screening':{'comparisons':limits}},m,{},meta)[0]
        self.assertEqual(check()['values']['required'],3)
        self.assertTrue(check()['values']['model_case']['enough'])
        self.assertTrue(check()['blocking'])
        self.assertFalse(check()['accepted'])
        self.assertIsNone(check({'A':{'outdated':True}})['passed'])
        with self.assertRaises(ValueError):conditions({'comparisons':[dict(q,reserve=2)]},src)
        m['measures']['PS']['values'].pop('UNIT')
        self.assertIsNone(check()['passed'])

    def test_lookup_reads_canonical_scope_even_when_absent_from_projection(self):
        from engine.panel_scope_checks import boundaries,designation
        self.assertEqual(designation(' AA – 1 / B '),designation('aa-1/b'))
        self.assertNotEqual(designation('G12'),designation('G1'))
        src=[dict(id=k,scope='Cross')for k in 'AB']
        row=dict(row=4,area='S',owners=['C'],selected=True,lead='A')
        item=dict(registry=dict(records=src),modules=[dict(id='Q',inputs={'R':dict(refs=['A'])})],
                  screening=dict(rows=[dict(row,id=k)for k in 'AB'],plan=dict(boundary_scopes=['Cross'])))
        d=dict(port_inputs=[dict(signal='R',sources=['IN'],reactions=[{'id':'TEST'}])],
               port_points=[dict(signal=k,interface='IN',carrier='level',role='signal')for k in ('R','T')])
        a,b=boundaries(item,d)
        self.assertEqual([x['signal']for x in a['points']],['R'])
        self.assertFalse(a['loss_verified'])
        self.assertIn('no_clause_test',a['reasons'])
        self.assertEqual(b['points'],[])

    def test_apparent_coil_power_is_not_enclosure_loss(self):
        from engine.panel_scope_checks import _heat
        ok,result=_heat({}, {},dict(coil_power=[dict(source='V',VA=720)]))
        self.assertEqual(result['rails'][0]['all_energised_va'],720)
        self.assertIsNone(result['loss_w'])
        self.assertIsNone(ok)

    def test_measured_keys_and_altered_table(self):
        spec=dict(keys={k:k for k in ('mode','area','family','unit','profile')},
                  values=['measured'],unit='A',tolerance_a=.01)
        hdr=b'mode\tarea\tfamily\tunit\tprofile\tmeasured\n'
        row=b'M\tN\tF\t1\tP\t5.000\n'
        measured=dict(mode='M',area='N',family='F',profile='P',unit=1,peak=[5])
        self.assertTrue(reconcile([measured],hdr+row,spec)['passed'])
        self.assertEqual(reconcile([dict(measured,peak=[5.1])],hdr+row,spec)['changed'],1)
        self.assertEqual(reconcile([dict(measured,unit=2)],hdr+row,spec)['added'],1)
        for raw in (hdr+row+row,hdr+row.replace(b'5.000',b'nan'),hdr+row.replace(b'5.000',b'')):
            with self.assertRaises(ValueError):reconcile([measured],raw,spec)
        def assembly(i):
            return {'editor':{'intent':{'modules':[{'modes':[{'id':'L','values':{'amps':i}}]}]}},
                    'results':{'network':{'devices':[]}}}
        diff=changed_settings(assembly(1),assembly(2),10)
        self.assertEqual(diff['count'],1)
        self.assertFalse(diff['causal_proof'])
