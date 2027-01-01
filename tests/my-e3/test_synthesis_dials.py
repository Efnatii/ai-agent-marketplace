from copy import deepcopy
from unittest import TestCase
import test_mcp
from engine.common import digest
from engine.panel_release_dials import patch,setup,preserve,proposals


def sample():
    initial=dict(rated_amps=100,trip_a=80,neutral_a=80,isd_a=320,ii_a=640,tr_s=15)
    duty=dict(id='L',tag='OUT',trip=80,neutral=80,curve='B',breaker_resource='R',breaker_model='A',
              breaker_setup=setup('B',initial))
    card=dict(id='R',article='A',category='breaker_setting',limits=initial,require=dict(duty='L'))
    it=dict(modules=[dict(id='MOD',duties=[duty],resources=[card])])
    target=dict(initial,trip_a=75,neutral_a=75,isd_a=300,ii_a=600)
    item=dict(leaf='A1',changes=[dict(id='A1',card='R',label='OUT',duty='L',article='A',
             previous=initial,next=target)],approval=False)
    return it,item


def seal(d):
    return dict(d,stamp=digest(d))


class OwnerSettings(TestCase):
    def test_current_curve_label(self):
        from engine.panel_breaker import timing_label
        saved=dict(tr_s=60,isd_a=800,tsd_s=.4,ii_a=1200)
        self.assertEqual('tr 120 с · Isd 800 А · tsd 0,4 с · Ii 1200 А',timing_label(dict(saved,tr_s=120)))
        self.assertIsNone(timing_label(dict(rated_amps=20,trip_a=20)))

    def test_apply_paired_changes_without_changing_source(self):
        it,x=sample()
        out=patch(it,seal(x))
        self.assertEqual(it['modules'][0]['duties'][0]['trip'],80)
        self.assertEqual(out['modules'][0]['duties'][0]['neutral'],75)
        self.assertEqual(out['modules'][0]['resources'][0]['limits']['ii_a'],600)
        self.assertNotIn('network',out)
        out['dial_log']=[dict(option=seal(x))]
        with self.assertRaises(ValueError):
            preserve(it,out,False)
        stale=deepcopy(out)
        stale['modules'][0]['duties'][0]['trip']=80
        with self.assertRaises(ValueError):
            preserve(out,stale,False)

    def test_disallow_changed_ratios_pin_physical_card(self):
        for field,value in [('ii_a',640),('neutral_a',80),('rated_amps',200)]:
            it,x=sample()
            x['changes'][0]['next'][field]=value
            with self.assertRaises(ValueError):
                patch(it,seal(x))
        it,x=sample()
        it['modules'][0]['resources'][0]['verified']=True
        with self.assertRaises(ValueError):
            patch(it,seal(x))

    def test_no_proposal_for_an_extra_overload_or_untested_schedule(self):
        a=dict(network=dict(devices=[]),pickup_search=dict(choices=[dict(leaf='L',
            variants=[dict(screen=[],baseline=False,added=1),dict(screen=[],baseline=False,
                       added=0,schedule=None)])]))
        self.assertEqual(proposals(a),[])
