from pathlib import Path
import unittest,sys,copy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_event_alignment import witness,comparison
from engine.panel_observer import observe
from engine.panel_pole_replay import settling


def transfer():
    schema=dict(SENSE=dict(role='monitor'),CLOSED=dict(role='monitor'),
            TRIP=dict(role='trip',target='T',strategy='release'),
            DRIVE=dict(role='command',target='T',strategy='fast'))
    chain=[
        dict(title='Соединение',when=dict(event='parallel',active=True),expr='CLOSED & SENSE & TRIP & ~DRIVE'),
        dict(title='Разрыв',when=dict(event='command',duty='T',role='fast',to=False),expr='SENSE & TRIP & ~DRIVE',hold=True),
        dict(title='Разомкнуто',when=dict(event='parallel',active=False),expr='~CLOSED')]
    rule=dict(previous=dict(expr=chain[0]['expr'],t=11),chain=chain,from_ms=1,until_ms=38)
    events=[dict(q['when'],t=t)for t,q in zip((10,13,34),chain)]
    signals=[dict(t=10,delta=dict(CLOSED=1,SENSE=1,DRIVE=1)),dict(t=13,delta=dict(TRIP=1,DRIVE=0)),
             dict(t=34,delta=dict(CLOSED=0,SENSE=0))]
    return schema,rule,events,signals


def replay(schema,rule,events,trace):
    report,_=observe(rule,events,trace,schema,{})
    run=dict(event_observation=report,plant_events=events,trace=trace)
    return witness(schema,rule,run,{}),settling(run)


class Transfer(unittest.TestCase):
    def test_phases_do_not_replace_legacy(self):
        a,b,c,d=transfer()
        before=copy.deepcopy(b)
        view,gaps=replay(a,b,c,d)
        self.assertFalse(view['original'])
        self.assertTrue(view['projected'])
        self.assertFalse(view['changed_criterion'])
        self.assertEqual((view['delay_ms'],view['work_ms'],view['parallel_ms']),(3,21,24))
        self.assertEqual(gaps[0]['ms'],3)
        self.assertEqual(b,before)
        d.insert(1,dict(t=12,delta=dict(SENSE=0)))
        d[2]['delta']['SENSE']=1
        self.assertFalse(replay(a,b,c,d)[0]['projected'])

    def test_absent_or_delayed_command(self):
        a,b,c,d=transfer()
        d[1]['t']=14
        view,gaps=replay(a,b,c,d)
        self.assertFalse(view['projected'])
        self.assertIsNone(gaps[0]['ms'])
        self.assertFalse(replay(a,b,[c[0],c[2]],d)[0]['projected'])

    def test_prohibits_moving_unrelated_predicate(self):
        a,b,_,_=transfer()
        a['TRIP']['target']='ANOTHER'
        self.assertIsNone(comparison(a,b))
        a,b,_,_=transfer()
        b['chain'][1]['expr']='~DRIVE'
        self.assertIsNone(comparison(a,b))
