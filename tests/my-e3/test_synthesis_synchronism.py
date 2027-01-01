from unittest import TestCase
from types import SimpleNamespace
from copy import deepcopy

import test_mcp
from engine.panel_synchronism import sources,wiring,drift,sweep,single_cut,declare,trace
from engine.panel_power import power
from test_synthesis_release_path import fixture


def example(function='phase_display',domain='DC24'):
    m=fixture()
    m['duties']['NEXT']=dict(m['duties']['PHASE'],zone='MEASURE_C',id='NEXT',service='AUX')
    q=dict(kind='monitor',state='pending',domain='DRY',refs=['SYNC'],
           synchronism=dict(entries=['PRIMARY','AUX'],function=function))
    m['inputs']['OK']=q
    net=power(m,banks=[])
    leg=dict(id='LIMIT',supply='OP',left='L',right='S',output='START')
    uses=[dict(kind='no',pack='P',points=['LIMIT'])]
    feed=dict(OP=dict(found=True,domain=domain,pair=['P','N']))
    return m,net,'OK',uses,{'P':[leg]},feed


class Synchronism(TestCase):
    def test_manufacturer_pins_and_different_sources(self):
        display=wiring(*example())
        self.assertEqual([x['pin']for x in display['output']],['3','4'])
        self.assertEqual(display['auxiliary']['kind'],'incoming')
        go=wiring(*example('sync_command'))
        self.assertEqual([[q['pin'] for q in line['points']]for line in go['groups']],[['24','26'],['29','31']])
        self.assertEqual([q['pin'] for q in go['output']],['10','9'])
        self.assertEqual([q['pin'] for q in go['auxiliary']['points']],['1','3'])
        self.assertTrue({'17','18'}<=set(go['spare']))
        self.assertFalse(go['confirmed'])

    def test_prevent_imitation_and_extra_poles(self):
        a=example()
        a[0]['inputs']['OK']['synchronism']['entries'][1]='PRIMARY'
        with self.assertRaises(ValueError):wiring(*a)
        a=example('phase_permit')
        a[3].extend(a[3])
        with self.assertRaises(ValueError):wiring(*a)
        with self.assertRaises(ValueError):wiring(*example('phase_permit','AC240'))
        a=example()
        a[1]['arcs']=[x for x in a[1]['arcs']if x['service']!='NEXT']
        with self.assertRaises(ValueError):wiring(*a)
        p={'modules':[{'inputs':a[0]['inputs']}]}
        with self.assertRaises(ValueError):declare(p,'OK',dict(synchronism={'function':'phase_display',
                'entries':['PRIMARY','AUX'],'pin':'1'},refs=['SYNC']))

    def test_open_contact_is_an_actual_cut(self):
        terminal=('START','SET')
        c=SimpleNamespace(contact_ids={terminal:['LIMIT']},conditions={terminal:('L','S','OP',('OK','OP'))},
                          legs={terminal:[('L','S','OK',None,False,True)]})
        part=wiring(*example())
        self.assertTrue(single_cut(c,part)['valid'])
        c.legs[terminal].append(('L','S','OP',None,False,True))
        self.assertFalse(single_cut(c,part)['valid'])
        c.legs[terminal].clear()
        self.assertFalse(single_cut(c,part)['valid'])

    def test_angular_budget_is_not_an_approval(self):
        self.assertAlmostEqual(drift(100,0.1),3.6)
        self.assertAlmostEqual(drift(100,0.1,1),5.4)
        with self.assertRaises(ValueError):drift(100,float('nan'))
        budget=sweep(80,[wiring(*example('sync_command'))])
        self.assertAlmostEqual(budget[0]['start_margin_deg'],-0.88)
        self.assertTrue(budget[1]['center_survives'])
        self.assertFalse(budget[0]['center_survives'])

    def test_sampled_break_while_closing(self):
        part=wiring(*example())
        events=[dict(event='motion',duty='AUX',t=90,close=True,welded=False,duration=80),
                dict(event='parallel',t=90,active=True)]
        data=dict(phase_monitors=[part],drive_models=[dict(duty='AUX',commands={'close':'START'})],
            scenarios=[dict(id='RETURN',plant_events=events,trace=[
                dict(t=0,delta=dict(OK=True,OP=True)),dict(t=34,delta=dict(OK=False)),
                dict(t=36,delta=dict(OK=True))])])
        m=dict(inputs=dict(OK={},OP={}),logic=dict(START=dict(expr='OK')))
        row=trace(m,data)[0]['events'][0]
        self.assertEqual(row['losses'],[('OK',34)])
        self.assertFalse(row['maintained'])
        self.assertFalse(row['phase_proved'])
