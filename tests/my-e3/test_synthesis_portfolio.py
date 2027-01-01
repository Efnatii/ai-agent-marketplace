from unittest import TestCase

import test_mcp
from test_synthesis_search import subject
from engine.panel_solve import solve
from engine.panel_rules import policy
from engine.panel_portfolio import optimize
from engine.panel_contact_window import threshold


def problem():
    def body(code,ma,mm):
        return dict(code=code,article=code,groups=[('11','12','14')],mm=mm,ma=ma)
    stock={'A':dict(body('A',5,9),contact_min_ma=5),'B':body('B',4.3,6),'C':body('C',7,8)}
    def bank(key,parts):
        return dict(key=key,number=1,required=dict(no=1),supply='RAIL',assortment=[parts[0]],
                    options=[dict(verified=False)],considered=[dict(code=k,denied=[]) for k in parts])
    data=dict(bodies=[],switches=[bank('up','A'),bank('down','BC')],coils=[],
              supply_map={'RAIL':dict(domain='AC220IT')},current_bounds=[
                 dict(bank='up',loads=['down'],fixed_ma=0,domain='AC220IT')])
    return dict(plan={},caps=dict(max_coils=2),rails={},goal='width'),stock,data


class Portfolio(TestCase):
    def test_growth_uses_unrounded_winding_ledger(self):
        from engine.panel_portfolio import winding_totals,specification
        q=dict(ma=1/24*1000,supply='bus',domain='DC24')
        power,channels=winding_totals([q]*2)
        self.assertEqual(channels,{'bus':83.33334})
        self.assertEqual(power,2.00000016)
        model=dict(coils=[q]*2,coil_power=[dict(source='bus',ma=83.33333,VA=2)])
        spec=specification({'settings':{}},dict(goal='count',joint=dict(per_supply=True,limit_growth=True)),model)
        self.assertEqual(spec['caps']['max_va'],power)
        self.assertEqual(spec['rails'],channels)
        strict=specification({'settings':{}},dict(goal='width',joint=dict(max_va=2,limit_growth=True)),model)
        self.assertEqual(strict['caps']['max_va'],2)

    def test_lower_bound_is_a_rejection_only(self):
        spec,stock,data=problem()
        _,proof=optimize(spec,stock,data)
        self.assertEqual(proof['lower_bounds']['count'],2)
        self.assertLess(proof['lower_bounds']['pitch_mm'],proof['pitch_mm'])
        spec['caps']['max_coils']=1
        _,proof=optimize(spec,stock,data)
        self.assertEqual(proof['status'],'infeasible')
        self.assertEqual(proof['excess'],{'max_coils':1})
        self.assertFalse(proof['optimal'])

    def test_avoid_losing_calculated_signal_to_an_unverified_input(self):
        from engine.panel_candidates import families,preserve_inputs
        keep={'functions':[dict(signal='OK',chain=dict(calculated=True))]}
        proposed={'input_demand':[dict(signal='OK',verified=False)]}
        self.assertEqual(preserve_inputs(keep,proposed),['OK'])
        proposed['input_demand'][0]['verified']=True
        self.assertEqual(preserve_inputs(keep,proposed),[])
        trials=[dict(id=str(n),actual=dict(width=n),devices={'OK':{'model':'X'}} if n<3 else {})
                for n in (1,2,3)]
        self.assertEqual([x['id'] for x in families(trials,'width',2)],['1','3'])

    def test_downstream_current_changes_choice(self):
        spec,stock,data=problem()
        pick,z=optimize(spec,stock,data)
        self.assertEqual(pick['down'],['C'])
        self.assertEqual(z['pitch_mm'],17)
        self.assertEqual(z['contact_bounds'],1)
        spec['rails']['RAIL']=10
        self.assertEqual(optimize(spec,stock,data)[1]['status'],'infeasible')
        data['current_bounds']=[]
        self.assertEqual(optimize(spec,stock,data)[0]['down'],['B'])

    def test_minimum_watts_is_not_volt_amperes(self):
        device=dict(contact_min_ma=5,contact_min_mw=300)
        self.assertEqual(threshold(device,'DC24'),12.5)
        self.assertEqual(threshold(device,'AC220IT'),5)

    def test_one_replay_including_limits(self):
        a=subject()
        a['settings']=policy(dict(synthesis=dict(joint=dict(max_coils=6,max_va=2))))
        summary,_,result=solve(a)
        self.assertTrue(summary['mapping']['joint']['passed'])
        self.assertTrue(result['wire_equivalence']['passed'])
        joint=result['joint_plan']
        self.assertEqual(len(result['coils']),joint['actual_count'])
        self.assertLessEqual(joint['actual_power_va'],2)
        a['settings']['synthesis']['joint']['max_coils']=1
        summary,_,result=solve(a)
        self.assertFalse(summary['passed'])
        self.assertEqual(summary['mapping']['stop'],'joint_unresolved')
        self.assertFalse(summary['mapping']['joint']['passed'])
        self.assertNotIn('joint_plan',result)
