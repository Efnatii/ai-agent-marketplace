"""Pilot lights, including a physical common and its two throws."""
import sys,unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_lights import study,upper


class PilotLights(unittest.TestCase):
    def setUp(self):
        self.m=dict(inputs={'F':dict(observe='closed')},arcs=[('F','GREEN'),('F','RED')],
             logic={n:dict(role='indicator',supply='LIVE',expr=e) for n,e in [('GREEN','F'),('RED','~F')]})
        self.d=dict(supply_map={'LIVE':dict(domain='AC220IT',found=True,pair=['1','2'])},
            circuits=[dict(signal=n,source='1',back='2',supply='LIVE',role='indicator',
                  group='P',kind='indicator',points=['N','C'],request=n)for n in self.m['logic']],
            power_components=[dict(signal=n,kind='load',ma=None)for n in self.m['logic']])
        for x in self.d['power_components']:x['supply']='LIVE'
        self.d.update(wire_contacts=[
             dict(id=i,supply='LIVE',left='1',right=n,kind=s,owner='A',group_no=2,drive='F')
             for i,n,s in [('N','GREEN','no'),('C','RED','nc')]],
             scenarios=[dict(id='BASE',trace=[dict(t=1,delta={'GREEN':True})])])

    def test_upper_allows_faulty_feedback(self):
        u=upper(self.m,['GREEN','RED'])
        self.assertEqual(u['ceiling'],1)
        self.assertEqual(u['reason'],'static')
        self.m['logic']['RED']['expr']='B'
        self.assertEqual(upper(self.m,['GREEN','RED'])['ceiling'],2)

    def test_all_supplies_and_real_paths(self):
        q=study(self.m,self.d)
        g,=q['pilot_branches']
        self.assertEqual((g['total'],g['matched']),(4,4))
        self.assertGreater(g['fault_effects']['overlap'],0)
        self.assertNotIn('overlap',g['mechanical_effects'])
        self.assertIn('false_light',g['mechanical_effects'])
        panel,=q['pilot_options']
        self.assertEqual(panel['stable_bound'],1)
        self.assertTrue(panel['consistent'])
        self.assertEqual({x['stable_ma']for x in panel['options']},{15})
        self.assertTrue(all(x['rating'][0]<=220<=x['rating'][1]for x in panel['options']))
        self.assertFalse(panel['selected'])

    def test_open_path_and_false_lamp_are_observable(self):
        self.d['wire_contacts'][0]['right']='X'
        q=study(self.m,self.d)
        g,=q['pilot_branches']
        self.assertEqual(g['matched'],3)
        self.assertFalse(g['approval'])
        self.d['wire_contacts'][0]['right']='GREEN'
        self.d['scenarios'][0]['trace'][0]['delta']['RED']=True
        self.assertFalse(study(self.m,self.d)['pilot_options'][0]['consistent'])

    def test_unknown_port_is_not_an_indicator(self):
        self.m['logic']['RED']['role']='alarm'
        self.d['circuits'][1]['role']='alarm'
        q=study(self.m,self.d)
        self.assertEqual(q['pilot_branches'][0]['missing_receiver'],['RED'])
        self.assertEqual(q['pilot_options'][0]['signals'],['GREEN'])
