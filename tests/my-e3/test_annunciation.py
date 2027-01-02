from unittest import TestCase
import test_mcp
from engine.panel_annunciation import bind,sound
from engine.panel_service_currents import lamps,reading
from engine.panel_demand import components


class Annunciation(TestCase):
    def test_distinct_physical_loads_and_missing_return(self):
        names=['BEEP','TRIP','TEST']
        m=dict(logic={k:dict(role='alarm',supply='P',refs=['REQ']) for k in names})
        bind(m,{'BEEP':'sound','TRIP':'light'})
        d=dict(supply_map={'P':dict(found=True,pair=['plus','back'],domain='DC24')},
            circuits=[dict(signal=k,supply='P',source='plus',back='back',role='alarm',proof=True,
                          closed_supply=True) for k in names])
        parts={x['id']:x for x in components(m,d)}
        self.assertEqual(set(parts),{'LOAD.BEEP','LOAD.TRIP'})
        self.assertEqual(list(lamps(d,parts)),['LOAD.TRIP'])
        options=sound(d,parts)
        self.assertEqual(list(options),['LOAD.BEEP'])
        self.assertIsNone(options['LOAD.BEEP']['low_ma'])
        at=reading({'LOAD.BEEP'},{'LOAD.BEEP':1},parts,options,1)
        self.assertEqual((at['known_ma'],at['subtotal_ma'],at['unknown_start']),(0,28,['LOAD.BEEP']))
        d['circuits'][0]['back']='other'
        self.assertFalse(sound(d,parts))
        d['circuits'][0]['back']='back'
        d['supply_map']['P']['domain']='AC220IT'
        self.assertFalse(sound(d,parts))
