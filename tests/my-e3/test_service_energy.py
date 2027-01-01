"""A logical indication may precede the change of its physical repeater."""
from pathlib import Path
import unittest,sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_pole_replay import PoleBank
from engine.panel_wired import Compiled
from engine.panel_service_energy import collect


def fixture():
    contacts=[dict(id='P',owner='FIRST',drive='ENABLE',left='L',right='IN',kind='no')]
    circuits=[dict(signal='READY',predicate=True,request='IN',source='L',supply='AUX',
        reset=None,branches={'SET':['P']})]
    return dict(wire_contacts=contacts,circuits=circuits,supply_map={'AUX':dict(pair=['L','N'])},
        coils=[dict(id='FIRST',driver='ENABLE',supply='AUX',start='OUT',back='N',invert=False),
               dict(id='SECOND',driver='READY',supply='AUX',start='IN',back='N',invert=False)],
        repeaters=[dict(signal='ENABLE',supply='L',after='OUT',gate='no')],
        cell_plan=[],motor_interfaces=[],bodies=[])


def record():
    d=fixture()
    stock={'FIRST':dict(signal='ENABLE',supply='AUX',pins=['P'],make=7,release=4,invert=False),
           'SECOND':dict(signal='READY',supply='AUX',pins=[],make=3,release=2,invert=False)}
    bank=PoleBank(stock,Compiled({},d),[])
    bank.winding_log=[]
    levels={'ENABLE':True,'AUX':True,'READY':True}
    trace=[dict(t=0,delta=levels.copy())]
    for t in (0,7,10,20,24,26):
        update=levels if not t else {}
        if t==20:
            update=dict(ENABLE=False,READY=False)
            levels.update(update)
            trace.append(dict(t=t,delta=update))
        bank.advance(t)
        bank.update(t,levels,update,set())
    d['service_motion']=dict(cases=[dict(id='RUN',field=True,trace=trace,end=26,
        winding_trace=bank.winding_log,armatures=dict(events=bank.travel_log,ties=bank.ties,tracked=list(stock)))])
    bank.close()
    return d


class Excitation(unittest.TestCase):
    def test_contact_window_requires_a_change_of_continuity(self):
        from engine.panel_service_timing import explain
        d=record()
        d['bodies']=[dict(id='FIRST',make=7,release=4)]
        case=d['service_motion']['cases'][0]
        case['trace'][0]['delta']['READY']=False
        case['trace'].insert(1,dict(t=7,delta={'READY':True}))
        d['service_energy']=collect(d)
        window=dict(period='RUN',levels={'READY':0},start=0,until=7,end='met')
        spans=[window.copy()]
        self.assertEqual(explain(d,spans)['traced'],1)
        edge,=spans[0]['switches']
        self.assertEqual((edge['owner'],edge['before_ms'],edge['travel_ms'],edge['agrees']),('FIRST',0,7,True))
        # A parallel conducting branch masks this pole. A simultaneous
        # change alone must not be taken as proof of this feeding path.
        d['wire_contacts'].append(dict(id='ALT',owner='ACTIVE',drive='AUX',left='L',right='IN',kind='no'))
        self.assertEqual(explain(d,[window.copy()])['traced'],0)

    def test_series_contact(self):
        d=record()
        result=collect(d)
        self.assertEqual(result['summary']['disagree'],0)
        self.assertEqual(result['summary']['moves_only'],4)
        second=next(r for r in result['coils'] if r['id']=='SECOND')
        self.assertEqual([7,10,24,26],[x['t'] for x in second['events']])
        self.assertEqual([(p['start'],p['end'])for p in second['periods']],[(7,24)])
        self.assertFalse(result['hardware_approval'])
        edge,=second['periods'][0]['feed']
        self.assertEqual(('L','IN','P'),(edge['left'],edge['right'],edge['contact']))
        self.assertEqual(second['periods'][0]['back'],[])
        self.assertEqual(result['summary']['pickups'],2)
        self.assertEqual(result['summary']['without_pins'],2)

    def test_correct_orientation_at_pickup(self):
        d=record()
        d['wire_contacts'][0].update(left='IN',right='L',pins=['2','1'])
        result=collect(d)
        leg=result['coils'][1]['periods'][0]['feed'][0]
        self.assertEqual(['1','2'],leg['pins'])
        self.assertTrue(leg['reverse'])
        self.assertEqual(result['summary']['without_pins'],1)

    def test_independent_of_logged_enable(self):
        d=record()
        run=d['service_motion']['cases'][0]
        run['winding_trace'][0]['delta']['SECOND']=1
        result=collect(d)
        self.assertEqual([(q['id'],q['start'],q['end']) for q in result['windows']],[('SECOND',0,7)])
        self.assertFalse(result['windows'][0]['state']['source'])
        self.assertTrue(result['windows'][0]['state']['returned'])

    def test_excluded_input_record(self):
        d=record()
        d['service_motion']['cases'][0]['field']=False
        self.assertIsNone(collect(d))
