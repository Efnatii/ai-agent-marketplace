import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_stop_selection import cut_option,press,status
from engine.panel_motor_io import path


def fixture():
    station=dict(owner='FRONT',slots=[dict(slot=1,assignment='calculated',number=1)])
    host=dict(commands=dict(close='F',open='R'),common='P',close='A',open='B',
              duty='drive',ids=['O','X','C'],feedback={'full_gap':'GAP'})
    legs=[dict(id=k,kind=kind,drive=x,left=a,right=b)
          for k,x,a,b,kind in [('O','R','P','B','no'),('X','R','P','H','nc'),('C','F','H','A','no')]]
    return station,dict(unit=host,watch='STOP',ms=5),dict(group_usage=[],motor_contacts=legs)


class Stops(unittest.TestCase):
    def test_group_required(self):
        s,p,d=fixture()
        cfg=dict(family='3SU1',allow=['C'])
        proposal=cut_option(d,p,cfg,s)
        self.assertEqual(proposal['place'],2)
        self.assertEqual(len(proposal['truth']),8)
        self.assertTrue(any(t['missed_stop']for t in proposal['truth']))
        self.assertEqual(d['motor_contacts'][2]['right'],'A')
        self.assertFalse(proposal['installed'])
        self.assertEqual(proposal['leg'],p['unit']['close'])
        self.assertEqual(proposal['paths'][-1]['left'],proposal['paths'][-2]['right'])
        self.assertNotEqual(proposal['paths'][-1]['left'],p['unit']['close'])
        self.assertFalse(cut_option(d,p,{**cfg,'allow':['B']},s))
        d['group_usage']=[dict(owner='FRONT',group=2)]
        self.assertFalse(cut_option(d,p,cfg,s))

    def test_unchanged_input(self):
        m=dict(inputs={'PB':dict(kind='button')},scenarios={'A':dict(field=[],steps=[dict(t=4,set={'OTHER':1})])})
        a=press(m,'A','PB',4,15,20)
        self.assertEqual(a['scenarios']['A']['steps'][0]['set'],{'OTHER':1,'PB':True})
        self.assertEqual(m['scenarios']['A']['steps'][0]['set'],{'OTHER':1})
        self.assertIsNone(press(a,'A','PB',4,15,20))
        self.assertIsNone(press(m,'A','PB',4,21,20))
        self.assertIsNone(press(m,'A','PB',4.1,16,20))

    def test_later_unrelated_open_is_not_proof(self):
        s,p,d=fixture()
        result=dict(duration=40,pole_events=dict(terminal_trace=[dict(t=19,delta={'R':1})],coincident=[]),
                    trace=[dict(t=0,delta={'GAP':1})])
        rows=status(p,result,5,10)
        self.assertIn('no_open_pulse',rows['issues'])
        self.assertFalse(rows['screened'])
        result['pole_events']['terminal_trace']=[dict(t=8,delta={'R':1})]
        self.assertTrue(status(p,result,5,10)['screened'])

    def test_limit_is_not_safety_margin(self):
        s,p,d=fixture()
        trace=[dict(t=x,delta={n:v})for x,n,v in [(1,'F',1),(6,'F',0),(7,'R',1),(14,'R',0)]]
        result=dict(duration=20,pole_events=dict(terminal_trace=trace,coincident=[]),
                    trace=[dict(t=0,delta={'GAP':1})])
        report=status(p,result,6,13)
        self.assertIn('zero_margin',report['pending'])
        self.assertFalse(report['approved'])

    def test_no_override(self):
        s,p,d=fixture()
        with self.assertRaises(ValueError):path(p['unit'],d['motor_contacts'],True,False,additional={'F':False})
