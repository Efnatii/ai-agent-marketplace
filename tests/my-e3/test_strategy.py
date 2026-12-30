from pathlib import Path
from copy import deepcopy
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_economy import economics, constraints
from engine.panel_intent_gate import assess
from engine.panel_campaign import unsuitable
from engine.panel_rules import join
from engine.panel_project import revise_logic, affected
from engine.panel_sequence import Runtime
from engine.panel_retries import plans


def example():
    return dict(kind='assembly',registry=dict(records=[dict(id='R')],criteria=[]),settings={},
        modules=[dict(id='LAB',title='Стенд',applies=['R'],
          inputs={k:dict(title=k,kind='button',refs=['R']) for k in ('START','STOP','ENABLE','READY')},
          logic={'LOCK':dict(title='Занято',role='state',domain='DC24',behavior='hold',refs=['R'],
                              expr='START',reset='STOP',required='ENABLE')})])


class Strategy(unittest.TestCase):
    def test_gate_never_generates_an_edge_or_releases_occupancy(self):
        old=example()
        child=deepcopy(old)
        m=revise_logic(old,child,{'LOCK':dict(expr='START',refs=['R'],admit='READY')})
        self.assertEqual(child['modules'][0]['logic']['LOCK']['required'],'ENABLE')
        self.assertEqual(m['logic']['LOCK']['required'],'(ENABLE) & (READY)')
        self.assertIn(['READY','LOCK'],m['arcs'])
        model=Runtime(m,dict(contacts=[],receivers=[]),physical=False)
        for t,(event,expected) in enumerate([
             ({},0),({'START':1},0),({'ENABLE':1,'READY':1},0),({'START':0},0),
             ({'START':1},1),({'READY':0},1),({'STOP':1},0),({'STOP':0,'READY':1},0),
             ({'START':0,'ENABLE':0},0),({'START':1},0)]):
            model.sample(t,event)
            self.assertEqual(bool(model.context['LOCK']),bool(expected))
        self.assertEqual(affected(old,child)['changed'],['logic.LOCK'])
        with self.assertRaises(ValueError):
            revise_logic(old,child,{'LOCK':dict(expr='START',refs=['R'],required='START')})

    def test_stage_and_closed_scope(self):
        old=example()
        for expr in ('MISS','LOCK'):
            with self.assertRaises(ValueError):
                revise_logic(old,deepcopy(old),{'LOCK':dict(expr='START',refs=['R'],admit=expr)})
        m=revise_logic(old,deepcopy(old),{'LOCK':dict(expr='START',refs=['R'],admit='OPEN',
                    stages={'OPEN':dict(title='Проверить',expr='READY')})})
        self.assertEqual(m['order'],['OPEN','LOCK'])
        self.assertEqual(m['logic']['OPEN']['behavior'],'comb')

    def test_identical_settings_do_not_reopen_a_failure(self):
        hints={'issue':dict(direct=['Y'],category='hardware',policy_can_affect=True,action='hardware')}
        changed={'region':['Y']}
        self.assertTrue(assess(changed,['seed'],hints,{'issue'})['blocked'])
        self.assertFalse(assess({'region':['OTHER']},['seed'],hints,{'issue'})['blocked'])
        self.assertTrue(assess({'region':['OTHER']},['seed'],hints,{},'issue')['blocked'])
        self.assertFalse(assess({'changed':['logic.Y']},[],hints,{'issue'},'issue')['blocked'])
        self.assertFalse(assess({'changed':['logic.OTHER']},[],hints,{'issue'})['blocked'])
        self.assertTrue(assess({'changed':['logic.OTHER']},[],hints,{'issue'},'issue')['blocked'])
        self.assertTrue(assess(changed,['seed'],hints,{},'absent')['blocked'])

    def test_nominal_solubility_does_not_remove_spread(self):
        hint=dict(direct=['VAL'],shared=[],nodes=[],sources=[],policy_can_affect=True,action='bounds',
                  time_fit=dict(sampled_fit='sat',including_spread='unsat'))
        self.assertEqual(assess({},['seed'],{'X':hint},set(),'X')['reason'],'interval')
        self.assertEqual(unsuitable(hint,dict(settings={'seed':2}),dict(changed=[])),'bounds')
        self.assertFalse(assess({},['timers'],{'X':hint},set(),'X')['blocked'])

    def test_targeted_faithful_failure(self):
        item=example()
        item['contracts']=[dict(kind='loss',drive='START',output='LOCK',id='L',ref='R')]
        data=dict(logic={'LOCK':{}},wire_contacts=[
            dict(owner='ONE',drive='START',output='LOCK',id='1'),dict(owner='TWO',drive='START',output='LOCK',id='2')],
            contract_results=[dict(id='L',result=dict(experiments=[dict(owner='ONE',passed=False),dict(owner='TWO',passed=True)]))])
        r=plans(item,data,{'contract_results.L':dict(refs=['R'],signals=[])})[0]
        self.assertEqual(r['failed_owners'],['ONE'])
        self.assertEqual([x['contact']for x in r['connections']],['1'])
        self.assertIn('LOCK',r['inspection'])

    def test_formula_is_not_a_device_or_an_estimate(self):
        q=dict(choices=[dict(function='F',step='direct',chosen=False,contacts=5),
                        dict(function='F',step='factor',chosen=True,contacts=3)],
               bodies=[dict(id='ONE',capacity=3,assigned=2,candidate='X',mm=6),
                       dict(id='TWO',capacity=2,assigned=3,candidate='Y')],
               coils=[dict(supply='P',domain='DC24',ma=2),dict(supply='P',domain='DC24')])
        a=economics(q,dict(costs={'X':4},currency='USD',price_basis='lab'))
        self.assertEqual((a['cases'],a['spare'],a['overdrawn'],a['reduction']),(2,1,1,2))
        self.assertIsNone(a['case_cost'])
        self.assertEqual(a['width_mm']['missing'],1)
        self.assertEqual(a['nominal_coils_ma'][0]['missing'],1)
        b=economics(q,dict(costs={'X':4,'Y':6},currency='USD',price_basis='lab'))
        self.assertEqual(b['case_cost'],10)
        self.assertEqual(b['wiring'],a['wiring'])

    def test_symbolic_network_above_the_old_limit(self):
        from engine.panel_control import exhaustive
        from engine.formula import parse
        from engine.panel_links import local_influence
        terms=['X'+str(i) for i in range(22)]
        p=[dict(left=str(i+1),right=str(i),kind='no',drive=k) for i,k in enumerate(terms)]
        pred=('&',parse(' & '.join(terms[:11])),parse(' & '.join(terms[11:])))
        p.extend([dict(left='ISLAND',right='22',kind='nc',drive='Y'),dict(left='22',right='ISLAND',kind='no',drive='Y')])
        def prove():
            return exhaustive('Q','set',p,'0','22',pred)
        good=prove()
        self.assertTrue(good['passed'])
        self.assertTrue(local_influence(good,'X0'))
        self.assertFalse(local_influence(good,'Y'))
        self.assertEqual(good['rows'],0)
        p.append(dict(left='0',right='22',drive='Y',kind='nc'))
        bad=prove()
        self.assertFalse(bad['passed'])
        self.assertTrue(bad['counterexample']['actual'])
        self.assertFalse(bad['counterexample']['expected'])

    def test_small_mesh_matches_all_cases(self):
        from engine.panel_control import exhaustive
        from engine.panel_symbolic import prove
        from engine.panel_links import local_influence
        from engine.formula import parse
        items=[dict(left=a,right=b,kind=k,drive=q)for a,b,k,q in [
          ('A','B','no','P'),('B','C','nc','R'),('A','D','nc','P'),('D','C','no','T'),
          ('B','D','no','S')]]
        pred=parse('(P & ~R) | (~P & T) | (S & ~R) | (S & T)')
        args=('Q','set',items,'A','C',pred)
        expected=exhaustive(*args)
        self.assertTrue(expected['passed'])
        q=prove('Q','set',expected['inputs'],*args[2:])
        self.assertTrue(q['passed'])
        self.assertEqual(q['influence'],{k:local_influence(expected,k)for k in q['inputs']})
        unknown=prove('Q','set',q['inputs'],*args[2:],seconds=0)
        self.assertFalse(unknown['passed'])
        self.assertIsNone(local_influence(unknown,'P'))

    def test_retention_has_explicit_reset(self):
        source=example()
        cond=source['modules'][0]['logic']['LOCK']
        cond['supply']='BUS'
        source['modules'][0]['inputs']['BUS']=dict(title='Источник',refs=['R'],kind='supply',domain='DC24')
        stage={'VETO':dict(behavior='hold',title='Захват',expr='READY')}
        args={'LOCK':dict(expr='VETO & START',refs=['R'],stages=stage)}
        with self.assertRaises(ValueError):
            revise_logic(source,deepcopy(source),args)
        stage['VETO']['reset']='STOP'
        draft=revise_logic(source,deepcopy(source),args)
        self.assertEqual(draft['logic']['VETO']['supply'],'BUS')
        self.assertEqual(draft['logic']['VETO']['refs'],['R'])

    def test_permissions_are_not_current_limits(self):
        q=constraints(dict(sized_alternatives=[
            dict(index=1,permitted=False,violations=0,max_excess=0),dict(index=2,permitted=True,violations=1,max_excess=2)]))
        self.assertEqual(q['phases']['allowed'],1)
        self.assertEqual(q['phases']['current_ok'],1)
        self.assertEqual(q['phases']['both'],0)
        self.assertEqual(q['phases']['permitted_best']['index'],2)
        self.assertEqual(q['phases']['sensitivity_best']['index'],1)
        self.assertIsNone(q['memory']['proven_savings'])
