from unittest import TestCase
import test_mcp
from engine.panel_storage_window import bound,calculate,traces


class StoredEnergy(TestCase):
    def test_two_cycles_at_the_bound_and_one_millisecond_above(self):
        r=bound(3600,2400,90,10,20,0,0)
        self.assertEqual((90,30),(r['first_s'],r['each_s']))
        self.assertTrue(all(x['met'] for x in r['simulation']))
        self.assertFalse(r['plus_ms'][-1]['met'])

    def test_unknown_charge_does_not_create_energy(self):
        c=dict(id='T',bank='S',duration_s=120,recovery_s=60,initial=.5,available_j=3000,bus_intact=True)
        a=calculate(c,10,15)
        self.assertEqual('needs_recovery',a['constraint'])
        self.assertIsNone(a['lower']['each_s'])
        self.assertEqual(60,a['upper']['each_s'])
        self.assertEqual(15,a['hold_min_recovery_w'])
        self.assertEqual('energy_low',calculate(dict(c,bus_intact=False),10,15)['constraint'])
        self.assertEqual('energy_low',calculate(dict(c,initial=0),10,15)['constraint'])
        self.assertTrue(bound(300,300,30,10,10,30,100)['always'])

    def test_command_does_not_infer_completion(self):
        m=dict(duties={'F':{'id':'F','pair_resource':'K'}},
               logic={n:dict(strategy=mode,target='F') for n,mode in zip('XY',['main','reserve'])})
        data=dict(frame_signals=['X','Y'],frames=[dict(seq=1,flags='0101'),dict(seq=2,flags='0100')],
            backup_traces=[dict(id='case',lost=True,sufficient=False,kj=.4,
              samples=[dict(t=0,end=1000,rate=100,seq=1),dict(t=1000,end=4000,rate=100,seq=2)])])
        q=traces(data,m,.8,40,16)[0]
        self.assertEqual((250,325,400),(q['hold_j'],q['pull_j'],q['input_j']))
        self.assertFalse(q['complete'])
        self.assertTrue(q['interrupted'])
        data['backup_traces'][0]['kj']=.39
        with self.assertRaises(ValueError):traces(data,m,.8,40,16)
