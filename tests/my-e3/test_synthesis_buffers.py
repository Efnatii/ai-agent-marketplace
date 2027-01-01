from unittest import TestCase
import test_mcp
from engine import panel_buffers as buff


class BufferStages(TestCase):
    def setUp(self):
        self.bank=dict(units=3,article='622430',mode='SSE2430',chosen=True,available=81000,
                       buffer_v=22,high_v=26.01,min_u=24.49,charging=7.2)
        self.group=dict(article='622430',selected=True,max_w=100,source_article='PS',regulator='R')
        self.source=dict(reserve_options=[self.bank],battery_selection=self.group)
        self.card=buff.card(self.source)
        self.spec=dict(RESERVE=600,V_ERR=.02,DROP=.5,V_SET=25.5,T_AMBIENT=50)

    def test_device_contact_does_not_certify_energy(self):
        result=buff.criteria(self.bank,self.card,self.spec,100)
        self.assertTrue(result['open_wire_indistinguishable'])
        self.assertIsNone(result['confirmed_ready'])
        self.assertFalse(result['control_credit'])
        self.assertTrue(result['warning_possible'])
        self.assertEqual(result['voltage'][1]['reserve_v'],.05)
        self.assertTrue(result['energy'][0]['possible'])
        self.assertFalse(result['energy'][1]['possible'])

    def test_model_and_article_must_match(self):
        self.bank['mode']='unrelated'
        self.assertIsNone(buff.card(self.source))
        self.bank['mode']='SSE2430'
        self.group['article']='not the installed variant'
        self.assertIsNone(buff.card(self.source))

    def test_range_also_respects_source_power(self):
        p=dict(ampacity=20,nominal=24,range=29.5,watts=480)
        m=dict(resources=dict(PS=dict(article='PS',category='source_option',limits=p),
                     R=dict(article='R',category='reserve_regulator',limits=dict(low_v=18,high_v=30))),
               measures={'BUFFER':dict(values=dict(ETA_DC=.98,LEAK=.011))})
        calc=lambda:buff.tuning(m,self.bank,self.group,self.card,self.spec)
        fit=calc()
        self.assertGreater(fit['balanced']['min_margin_v'],.05)
        self.assertFalse(fit['applied'])
        p['watts']=180
        self.assertEqual(calc()['feasible'],0)
        self.assertIsNone(calc()['balanced'])
