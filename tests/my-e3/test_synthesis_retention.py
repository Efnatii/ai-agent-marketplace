from unittest import TestCase
from copy import deepcopy

import test_mcp
from engine.panel_retention import study


def preview():
    ins={n:dict(kind='supply',domain='DC24') for n in ('E','V','TAP')}
    ins.update({v:dict(kind='button',default=False) for v in ('PRESS','STOP')})
    logic=dict(CANCEL=dict(expr='STOP',supply='V',role='trip'),
               HELD=dict(expr='PRESS',behavior='hold',reset='CANCEL',supply='V',role='state'),
               ACT=dict(expr='PRESS',supply='E',role='command'),
               TRIP=dict(expr='STOP',supply='E',role='trip'),
               TEST=dict(expr='PRESS',supply='TAP',role='command'),
               CUT=dict(expr='STOP',supply='TAP',role='trip'))
    tests=[dict(id='GAP',kind='contrast',case='ONE',
                changes=[dict(t=10,input='V',level=False),dict(t=20,input='V',level=True)],
                observations=[dict(t=t,signal='HELD',base=True,trial=True) for t in (9,21)])]
    model=dict(inputs=ins,logic=logic,order=list(logic),scenarios={'ONE':dict(steps=[
        dict(t=0,set={'V':True,'E':True,'TAP':True}),dict(t=2,set={'PRESS':True}),
        dict(t=4,set={'PRESS':False})])})
    data=dict(contract_results=[dict(id='GAP',passed=False)],
              supply_map={n:dict(domain='DC24',found=True,measurement=n=='TAP')for n in ('V','E','TAP')})
    return model,data,tests


class Retention(TestCase):
    def test_control_rail_and_independent_reset(self):
        m,d,q=preview()
        source=deepcopy(m)
        same,trial=study(m,d,q)
        self.assertEqual((same['observed'],trial['observed']),(0,1))
        self.assertEqual(trial['recovered'],['GAP'])
        self.assertEqual(trial['interrupt'][0]['levels'],[1,0,0,0,0])
        self.assertEqual(trial['supply'],'E')
        self.assertFalse(trial['applied'] or trial['approval'])
        self.assertEqual(m,source)

    def test_only_derived_hypothesis_is_compilable(self):
        from engine.panel_retention import proposed_intent
        m,d,q=preview()
        original=dict(modules=[dict(logic=m['logic'])],contracts=q)
        _,row=study(m,d,q)
        trial=proposed_intent(original,m,d,row)
        self.assertEqual(original['modules'][0]['logic']['HELD']['supply'],'V')
        changed=trial['modules'][0]['logic']['HELD']
        self.assertEqual((changed['supply'],changed['admit']),('E','V'))
        self.assertEqual(trial['contracts'],q)
        with self.assertRaises(ValueError):
            proposed_intent(original,m,d,dict(row,supply='TAP'))
        with self.assertRaises(ValueError):
            proposed_intent(original,m,d,dict(row,signals=['ACT']))

    def test_uses_existing_stop_when_it_survives_the_fault(self):
        m,d,q=preview()
        m['logic']['TRIP']['expr']='PRESS'
        m['logic']['LOCAL']=dict(expr='STOP',supply='E',role='trip')
        m['order'].insert(0,'LOCAL')
        from engine.panel_retention import proposed_intent
        source=dict(modules=[dict(logic=m['logic'])],contracts=q)
        _,row=study(m,d,q)
        trial=proposed_intent(source,m,d,row)
        self.assertIn('LOCAL',trial['modules'][0]['logic']['HELD']['reset'])
        self.assertTrue(row['interrupt'][0]['matches'])
        m['logic']['LOCAL']['required']='PRESS'
        _,row=study(m,d,q)
        trial=proposed_intent(source,m,d,row)
        self.assertNotIn('LOCAL',trial['modules'][0]['logic']['HELD']['reset'])
        self.assertIn('STOP',trial['modules'][0]['logic']['HELD']['reset'])

    def test_no_supply_edit_through_exploration(self):
        from engine.panel_campaign import prepare
        for other in (dict(settings={'seed':42}),dict(logic={}),{}):
            with self.assertRaises(ValueError):
                prepare({},dict(id='ALT',title='alternative',retention='0'*64,**other))

    def test_combined_loss_does_not_restore_memory(self):
        m,d,q=preview()
        q[0]['changes'].extend(dict(p,input='E')for p in q[0]['changes'][:])
        _,trial=study(m,d,q)
        self.assertFalse(trial['recovered'])
        self.assertFalse(trial['interrupt'][0]['matches'])

    def test_never_transfer_motive_power_or_pulse(self):
        for extra in (dict(target='DRIVE'),dict(release_ms=70)):
            m,d,q=preview()
            m['logic']['HELD'].update(extra)
            self.assertEqual(study(m,d,q),[])
