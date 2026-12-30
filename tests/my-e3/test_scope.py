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
from engine.panel_functional import classify,verify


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
