"""Demand is read from a selected sequence and marked as a subtotal."""
from unittest import TestCase
import test_mcp
from engine.panel_service_currents import lamps,profile,reading,substitutions


class EventLoad(TestCase):
    def test_physical_winding_and_conditional_pickup(self):
        rail={'P':dict(domain='DC24',found=True,pair=['plus','back'])}
        part=dict(signal='GO',supply='P',kind='load',invert=False)
        items={'K':dict(part,kind='coil',ma=9),'Q':dict(part,ma=None),'M':dict(part,ma=None)}
        opt=[dict(matched=True,selected='A',card=dict(article='A',model='x',coil=24,
           begin_w=12,hold_w=.9,urls=[]),members=[dict(id='X',source='P',dc=True,coil_v=24,command='GO')])]
        # Never assign one article to two entries for the same signal.
        self.assertEqual(substitutions(opt,items,rail),{})
        items['M']['signal']='AUX'
        refs=substitutions(opt,items,rail)
        case=dict(end=30,trace=[dict(t=0,delta={'P':1,'GO':1}),dict(t=12,delta={'AUX':1})],
                  windings=[dict(t=5,delta={'K':1})])
        row=profile(case,items,refs,{'K'},rail)['feeds'][0]
        self.assertEqual((0,500),(row['pickup']['t'],row['pickup']['on_pickup_ma']))
        self.assertEqual([0,9,9],[x['coils_ma'] for x in row['records']])
        self.assertEqual([500,37.5,37.5],[x['candidate_edge_ma'] for x in row['records']])
        self.assertEqual(row['missing'],['M'])
        self.assertEqual(row['estimate']['subtotal_ma'],46.5)
        self.assertFalse(row['verified'])
        self.assertIsNone(items['Q']['ma'])

    def test_rated_range_checks_feed_including_return_and_frequency(self):
        p=dict(id='P',signal='RUN',kind='load',supply='S',ma=None)
        parts={'P':p}
        row=dict(role='indicator',proof=True,closed_supply=True,signal='RUN',
                 supply='S',source='A',back='Z')
        d=dict(circuits=[row],rated_power=dict(frequency_hz=50),
               supply_map={'S':dict(found=True,pair=['A','Z'],domain='AC220IT')})
        options=lamps(d,parts)
        self.assertEqual(reading({'P'},{'P':0},parts,options,0)['lamps_ma'],[5,15])
        self.assertEqual(reading({'P'},{'P':0},parts,options,0)['unknown_start'],['P'])
        d['rated_power']['frequency_hz']=400
        self.assertEqual(lamps(d,parts),{})
        d['rated_power']['frequency_hz']=50
        row['back']='N'
        self.assertEqual(lamps(d,parts),{})

    def test_replace_plate_current_only_on_the_observed_front(self):
        p=dict(kind='load',ma=None,allowance_ma=50,start_reference_ma=120,signal='Q')
        q=dict(kind='coil',ma=10,pickup_ma=70,pickup_ms=4)
        parts={'p':p,'q':q}
        def sample(now):
            r=reading(set(parts),dict(p=8,q=6),parts,{},now)
            return r['subtotal_ma'],r['on_pickup_ma'],r['picked']
        self.assertEqual(sample(8),(60,190,['p','q']))
        self.assertEqual(sample(9),(60,120,['q']))
        self.assertEqual(sample(10),(60,60,[]))
        self.assertFalse(p.get('pickup_ms'))

    def test_inactive_is_not_an_unspecified_current(self):
        src=dict(end=90,trace=[dict(t=0,delta={'W':1})],windings=[])
        item=dict(kind='load',ma=None,supply='A',invert=False,signal='W')
        result=profile(src,{'L':item},{},set(),{'A':{}})
        idle,=result['feeds']
        self.assertIsNone(idle['estimate'])
        self.assertFalse(idle['currents_complete'])
        self.assertEqual(idle['observed'],[])
