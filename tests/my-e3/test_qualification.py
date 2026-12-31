"""Independent observations, partial review and time accounting on portable projects."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import test_projects
from engine import activity, panel_delta as delta, panel_lineage, panel_trace
from engine import panel_qualification as owner, api


def intent():
    left=dict(id='BASE',logic={'X':dict(expr='IN',refs=['R']), 'Y':dict(expr='X',refs=['S']),
                               'OTHER':dict(expr='OK',refs=['R'])},
              inputs={'IN':dict(refs=['R']), 'OK':dict(refs=['S'])},
              duties=[{'class':'entry','id':'Q','refs':['R']},{'class':'entry','id':'P','refs':['Z']}])
    right=dict(id='CHECK',scenarios=[dict(id='RUN',field=[dict(live=['Q'])],steps=[],
                                        expect=[dict(expr='Y')],refs=['B']),
                                    dict(id='STATE',field=[dict(live=['P'])],steps=[],
                                        expect=[dict(expr='OTHER')],refs=['C'])])
    return dict(kind='assembly',embedded=True,settings={},modules=[left,right])


class Review(unittest.TestCase):
    def test_experiment_count_does_not_invalidate_physical_paths(self):
        old=intent()
        items=[dict(signal='X',refs=['R'],chain=dict(complete=True),model_observed=True)]
        for field in ('workers','fault_budget','interventions','seed'):
            new={**old,'settings':{field:2}}
            d=delta.compare(old,new,paths=True)
            out=delta.exposed(d,items)
            self.assertEqual(d['recheck_power'],field=='seed')
            self.assertEqual(out['chains'],['X'] if field=='seed' else [])
            self.assertEqual(out['diagnostic_settings'],[] if field=='seed' else [field])

    def test_dependency_is_not_an_editorial_reference(self):
        old=intent()
        new=deepcopy(old)
        new['modules'][0]['logic']['X']['expr']='~IN'
        d=delta.compare(old,new,paths=True)
        self.assertEqual(d['field_changes'],{'logic.X':['expr']})
        self.assertEqual(d['requirements'],['B','R','S'])
        self.assertEqual(d['affected_logic'],['X','Y'])
        self.assertEqual(delta.trail(d['parents'],'scenarios.RUN'),['logic.X','logic.Y','scenarios.RUN'])
        self.assertEqual(d['replay'],{'scenarios.STATE':['plant']})
        items=[dict(signal=n,refs=['R'],chain=dict(complete=True),model_observed=True)
               for n in ('OTHER','Y','X')]
        impact=delta.exposed(d,items)
        self.assertEqual(impact['shared_reference_only'],['OTHER'])
        self.assertEqual(impact['chains'],['X','Y'])
        self.assertFalse(impact['approval_granted'])

    def test_common_screen_not_treated_as_an_actual_edge(self):
        old=intent()
        old['contracts']=[dict(id='LOAD',ref='SHARED',kind='sections',entry='Q')]
        new=deepcopy(old)
        new['modules'][0]['duties'][1]['amps']=48
        d=delta.compare(old,new)
        self.assertEqual(d['changed'],['duties.P'])
        self.assertEqual(d['power_reasons'],{'service_or_load':['duties.P']})
        self.assertNotIn('SHARED',d['requirements'])
        self.assertIn('contracts.LOAD',d['replay'])
        self.assertIn('scenarios.STATE',d['dependent'])
        self.assertIn('scenarios.RUN',d['replay'])

    def test_failure_remains_visible_under_review(self):
        proof={'P':dict(level='review',review=['pending1'],direct=[dict(id='OP',passed=False,observed=True)])}
        page=panel_trace.assessment_index(proof,[])['P']
        self.assertEqual(page['status'],'wrong')
        self.assertTrue(page['in_review'])
        self.assertFalse(page['accepted'])
        self.assertEqual(page['failed_links'],['OP'])
        proof['P']['active']=False
        self.assertEqual(panel_trace.assessment_index(proof,[])['P']['status'],'past')

    def test_embedded_is_not_approval(self):
        model=dict(order=['X','Y'],arcs=[('X','Y')])
        def record(signal,reasons):
            return dict(signal=signal,reasons=reasons,critical=True,execution_open=[],counterexamples=[])
        data=dict(functions=[record('X',['logical_only','basis']),record('Y',[])],
                  inline_terms=[dict(signal='X',output='Y',matched=True)])
        summary=dict(function_progress={})
        panel_lineage.coverage(model,data,summary)
        record=data['functions'][1]['chain']
        self.assertTrue(record['calculated'])
        self.assertFalse(record['complete'])
        self.assertFalse(record['ready_for_review'])
        self.assertEqual(record['mapped'],['X'])
        self.assertEqual(record['basis'],['X'])
        self.assertEqual(summary['function_progress']['joint_calculated'],1)
        data['inline_terms'][0]['matched']=False
        panel_lineage.coverage(model,data,summary)
        self.assertFalse(data['functions'][1]['chain']['calculated'])

    def test_owner_receipt_never_confers_approval(self):
        old=intent()
        b=dict(build=4,revision=3,engine='ABC',identity='M',editor=dict(intent=old),
               results=dict(functions=[dict(signal='X')]))
        with tempfile.TemporaryDirectory() as folder,patch.dict('os.environ',{'MY_E3_SOURCES':folder}), \
             patch('engine.panel_project.base',return_value=(old,{},[])), \
             patch('engine.panel.compiled',return_value=b),patch('engine.panel.engine_hash',return_value='ABC'), \
             patch('engine.panel_project.write',side_effect=lambda n,p,it,*a,**kw:it):
            proof=Path(folder)/'L.csv'
            proof.write_bytes(b'X,1')
            checksum=sha256(proof.read_bytes()).hexdigest()
            it=owner.measurement('P',3,'impact','X',4,'observed','Operator','L.csv',checksum,'event at 10')
            b['editor']['intent']=it
            from_log=owner.proof_status(b,reread=True)[0]
            self.assertTrue(from_log['design_matches'] and from_log['source_available'])
            self.assertFalse(from_log['approved'])
            proof.write_bytes(b'X,0')
            self.assertFalse(owner.proof_status(b,reread=True)[0]['source_available'])
            it['settings']['seed']=99
            self.assertFalse(owner.proof_status(b)[0]['design_matches'])
            with self.assertRaises(ValueError):
                owner.measurement('P',3,'impact','X',4,'observed','Operator','L.csv',checksum,'event')
            self.assertNotIn('my_e3_witness',api.TOOLS)
            self.assertNotIn('my_e3_approve',api.TOOLS)
            self.assertTrue(api.TOOLS['my_e3_panel_qualification']['annotations']['readOnlyHint'])

    def test_concurrent_calls_are_not_wall_clock(self):
        r=activity.spans([dict(start=a,end=b) for a,b in [(1,5),(2,3),(4,9),(12,17)]])
        self.assertEqual(r,dict(sum_s=15,observed_s=16,union_s=13,overlap_s=2,between_s=3))
        with self.assertRaises(api.RequestError):
            api.call('my_e3_panel_qualification',dict(name='Demo',unexpected='should-not-be-saved'))
        last=api.call('my_e3_activity',dict(scope='errors'))['items'][0]
        self.assertEqual(last['field'],'$.unexpected')
        self.assertNotIn('should-not-be-saved',str(last))
