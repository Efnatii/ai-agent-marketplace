"""Changing layout, availability of evidence, and a real causal change are different."""
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
import z3

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine import panel_links as joins,panel_association as association
from engine import panel_differential as differential,panel_transfer_chain as transfer
from engine import panel_topology as graph


class Connections(unittest.TestCase):
    def test_move_does_not_hide_or_change_a_single_witness(self):
        m=dict(inputs={'S':{}},logic={'Y':dict(expr='S')},arcs=[['S','Y']],
               owners={'inputs.S':['LAB'],'logic.Y':['LOAD']},order=['Y'])
        d=dict(local=[dict(name='Y',branch='set',passed=True,inputs=['S'],bitmap='0001')],
             scenarios=[dict(id='RUN',passed=True,trace=[dict(t=0,delta={}),dict(t=1,delta=dict(S=1,Y=1))])])
        left=joins.indexes(m,d)['joins'][0]
        self.assertTrue(left['demonstrated'])
        self.assertFalse(left['internal'])
        m['owners']['logic.Y']=['LAB']
        right=joins.indexes(m,d)['joins'][0]
        self.assertTrue(right['internal'])
        self.assertEqual(right['witness'],left['witness'])
        self.assertEqual(right['demonstrated'],left['demonstrated'])
        d['scenarios'][0]['passed']=False
        self.assertFalse(joins.indexes(m,d)['joins'][0]['demonstrated'])

    def test_coupled_contact_can_be_observed_but_not_credited_as_isolated(self):
        m=dict(inputs={'S':{},'A':{}},logic={'R':dict(behavior='hold',expr='A',reset='S',refs=['R1']),
              'Y':dict(expr='~S & R')},arcs=[['A','R'],['S','R'],['R','Y'],['S','Y']],
               owners={'inputs.S':['LAB'],'inputs.A':['LAB'],'logic.Y':['LOAD'],'logic.R':['LAB']},
               order=['R','Y'])
        d=dict(local=[dict(name='R',branch='set',passed=True,inputs=['A','S'],bitmap='00000100'),
                       dict(name='Y',branch='set',passed=True,inputs=['S','R'],bitmap='00010000')],
             scenarios=[dict(id='RUN',passed=True,trace=[dict(t=0,delta=dict(R=1,Y=1)),
                        dict(t=1,delta=dict(S=1,Y=0,R=0))])])
        r=next(t for t in joins.indexes(m,d)['joins']if (t['source'],t['sink'])==('S','Y'))
        self.assertEqual(r['isolation']['must_change'],['R'])
        self.assertFalse(r['demonstrated'])
        self.assertEqual(association.instruction(r),'joint_observed')
        self.assertFalse(r['joint']['isolated'])
        self.assertIsNone(graph._numbers([])['complete'])
        self.assertEqual(graph._numbers([r])['isolated'],0)

    def test_coherent_feedback_is_additional_not_global(self):
        m=dict(inputs={'IN':dict(sensing='K',observe='closed'),'OUT':dict(sensing='K',observe='open')},
               logic={'F':dict(expr='IN & OUT')},order=['F'])
        z,a,b=joins.solver_model(m)
        self.assertEqual(z.check(b['F']),z3.sat)
        row=dict(source='IN',sink='F',context=['OUT'],status='candidate')
        association.distinguish(m,[row],(z,a,b))
        self.assertEqual(row['coherent']['result'],'unsat')
        self.assertEqual(z.check(b['F']),z3.sat)
        m['inputs']['OUT']['sensing']='OTHER'
        self.assertFalse(association._limits(m,a,b))

    def test_module_projection_cycle_does_not_mean_wired_feedback(self):
        m=dict(inputs={'A':{}},order=['B','C'],logic={'B':{},'C':{}},
               arcs=[('A','B'),('B','C')],owners={'logic.B':['Y'],'logic.C':['X']})
        cuts=[dict(source='A',sink='B',producers=['X'],second='Y'),
              dict(source='B',sink='C',producers=['Y'],second='X')]
        loop,=list(graph._cycles(m,graph._model_graph(m),cuts,{}))
        self.assertEqual(loop['crossings'],[0,1])
        self.assertFalse(loop['physical_loop_proven'])
        self.assertTrue(loop['acyclic'])


def experiment():
    return dict(case='R',changes=[dict(t=1,input='P',level=False)],
                observations=[dict(t=2,signal='Y',base=True,trial=False)],same_inputs_at=2)


class Contrasts(unittest.TestCase):
    def test_original_input_is_immutable_and_internal_writes_are_forbidden(self):
        base=dict(steps=[dict(t=0,set=dict(P=True))],expect=[dict(t=2,expr='Y')])
        m=dict(inputs={'P':dict(kind='supply')},logic={'Y':{}},scenarios=dict(R=base))
        q=experiment()
        differential.validate(q,m)
        changed=differential.changed(base,q['changes'])
        self.assertEqual(len(base['steps']),1)
        self.assertEqual(len(changed['steps']),2)
        q['changes'][0]['input']='Y'
        with self.assertRaises(ValueError):differential.validate(q,m)

    def test_actual_equal_inputs_and_missing_reset(self):
        q=experiment()
        m=dict(inputs={'P':{}},arcs=[('P','Y')],scenarios={'R':{}})
        old=dict(passed=True,equivalents=True,trace=[dict(t=0,delta=dict(P=1,Y=1))])
        new=dict(passed=False,equivalents=True,trace=old['trace']+[dict(t=1,delta=dict(P=0,Y=0))])
        self.assertFalse(differential.analyse(q,m,old,new)[0])
        new['trace'].append(dict(t=2,delta=dict(P=1)))
        passed,result=differential.analyse(q,m,old,new)
        self.assertTrue(passed)
        self.assertEqual(result['points'][0]['companions_now'],[])
        self.assertEqual(result['points'][0]['companions_before'],['P'])
        self.assertTrue(result['same_inputs'])
        self.assertIsNone(differential.analyse(q,m,old,dict(new,equivalents=False))[0])
        self.assertIsNone(differential.analyse(q,m,old,old)[0])

    def test_comparison_requires_history_of_other_predecessors(self):
        q=experiment()
        q.pop('same_inputs_at')
        q['pair']=dict(source='S',sink='Y',from_ms=1,to_ms=4)
        q['observations']=[dict(t=t,signal=k,base=False,trial=t==4)for k in ('S','Y')for t in (1,4)]
        m=dict(inputs={'P':{}},arcs=[('S','Y'),('W','Y')],scenarios={'R':{}})
        old=dict(passed=True,equivalents=True,trace=[dict(t=0,delta=dict(P=1))])
        new=dict(passed=True,equivalents=True,trace=old['trace']+[dict(t=1,delta=dict(P=0)),
               dict(t=2,delta=dict(W=1)),dict(t=3,delta=dict(W=0)),dict(t=4,delta=dict(S=1,Y=1))])
        self.assertFalse(differential.analyse(q,m,old,new)[0])
        new['trace']=new['trace'][:2]+new['trace'][-1:]
        self.assertTrue(differential.analyse(q,m,old,new)[0])


class Transfer(unittest.TestCase):
    def test_observed_times_do_not_invent_a_limit(self):
        data=dict(transfer_paths=[dict(id=zone+kind,kind=kind,profile='T',zone=zone,parallel_ms=42,
                           ordered=True,original=True,service='K')for kind in transfer.NORMAL+transfer.FAULT
                           for zone in ('A','B')])
        q=dict(kind='parallel_time',service='K')
        self.assertIsNone(transfer.measure(q,{},data)[0])
        self.assertFalse(transfer.measure(dict(q,maximum_ms=41),{},data)[0])
        self.assertTrue(transfer.measure(dict(q,maximum_ms=42),{},data)[0])
        data['transfer_paths'].pop()
        self.assertIsNone(transfer.measure(dict(q,maximum_ms=42),{},data)[0])

    def test_raw_trace_overrules_false_positive_banner(self):
        p=dict(tie='K',entry={'A':'X'},breakers={'K_CB':dict(close='C',open='O'),
                 'X_CB':dict(close='BACK')},moves=dict(K_FAST='FAST'))
        row=dict(case='R',id='R0',kind='transfer',passed=True,profile='T',terminal={},trace=[
            dict(t=0,delta={'A':1,'Qa':1}),dict(t=5,delta={'A':0,'Qa':0}),dict(t=8,delta={'C':1}),
            dict(t=9,delta={'FAST':1}),dict(t=10,delta={'Qc':1}),dict(t=11,delta={'A':1,'K':1}),
            dict(t=60,delta={'C':0,'BACK':1}),dict(t=80,delta={'Qa':1,'PAR':1,'O':1,'FAST':0}),
            dict(t=90,delta={'PAR':0,'K':0,'Qc':0})])
        cfg=SimpleNamespace(ACCEPT_MS=51)
        self.assertFalse(transfer.events(row,'A',p,cfg)['ordered'])
        row['trace'][3]['delta'],row['trace'][4]['delta']={'Qc':1},{'FAST':1}
        self.assertTrue(transfer.events(row,'A',p,cfg)['ordered'])
        cfg.ACCEPT_MS=52
        self.assertFalse(transfer.events(row,'A',p,cfg)['ordered'])
