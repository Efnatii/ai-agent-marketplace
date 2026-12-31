from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine import panel_ports as ports
from engine.panel_boundary import inspect
from engine.panel_safety import stop_result,review
from engine.panel_rules import policy
from engine.common import ensure

def source(x,direction,**kw):
    return dict(direction=direction,expression=x,owner='Instrument',title='Status',
                medium='Link',purpose='Source',confirmed=False,refs=['R1'],**kw)

def frame(t,**levels):
    return dict(t=t,delta=levels)

class PanelPorts(unittest.TestCase):
    def setUp(self):
        self.model=dict(external=dict(A=source('A','in'),B=source('B','in'),
            RUN=source('REQUEST','out'),BUS=source('QUALITY','both',receives=['VALUE'])),
            inputs={k:dict(title=k,kind=('telemetry'if k in ('QUALITY','VALUE') else 'external'))
                    for k in ('A','B','QUALITY','VALUE')},
            logic={'REQUEST':dict(role='command',target='RUN',expr='A & B & VALUE')},
            resources={},duties={},scenarios={'ARM':{}},
            arcs=[(x,'REQUEST')for x in ('A','B','VALUE')])
        self.base=dict(kind='pair_bank',bundle='MX',size=2,members=[
            dict(interface='A',slot=1),dict(interface='B',slot=2)])
        self.pair=dict(kind='reply_path',interface='RUN',signal='REQUEST',feedback='B',ack='B',
                       cases=['ARM'],limit_ms=8)
        self.data=inspect(self.model,dict(input_demand=[dict(signal='VALUE',groups=4)]))

    def invalid(self,q):
        # The validator must not rely on assertion statements being enabled.
        try:ensure(False,'sample')
        except Exception as e:kind=type(e)
        with self.assertRaises(kind):ports.validate(q,self.model)

    def test_no_contact_from_telegram(self):
        bus=next(x for x in self.data['interface_roles']if x['id']=='BUS')
        self.assertEqual(bus['contact_demand'],{})
        self.assertEqual(bus['protocol_inputs'],{'VALUE':4,'QUALITY':None})
        self.assertIn('protocol_mapping',bus['flags'])
        self.assertEqual(self.data['boundary_status']['unbound_inputs'],[])
        self.assertEqual(self.data['boundary_status']['unconfirmed_inbound'],['A','B'])

    def test_one_slot_required_per_independent_signal(self):
        q=self.base
        ports.validate(q,self.model)
        self.assertTrue(ports.bank(q)[0])
        q['members'][-1]['slot']=1
        self.assertFalse(ports.bank(q)[0])
        self.assertEqual(ports.bank(q)[1]['conflicts'],{'1':['A','B']})
        q['size']=1
        self.assertEqual(ports.bank(q)[1]['excess'],1)
        passed,report=ports.bank(q)
        d=ports.collect(self.model,self.data,[dict(kind='pair_bank',result=report,
                   id='P',ref='R1',use='diagnostic',passed=passed,retired=False)])
        self.assertEqual(d['port_counts']['shared_slots'],1)
        self.assertEqual(d['port_counts']['missing_pairs'],1)
        self.assertEqual(d['port_counts']['collisions'],0)
        self.assertEqual(d['port_counts']['affected_interfaces'],['A','B'])
        self.assertEqual([x['id']for x in d['port_profiles'] if 'pair_conflict'in x['missing']],['A','B'])
        self.assertFalse(ports.bank(q)[1]['physical_approval'])
        q['members'][-1]=dict(interface='B',same_as='A')
        self.invalid(q)

    def test_unassigned_not_alias_or_free(self):
        del self.base['members'][1]['slot']
        self.assertIsNone(ports.bank(self.base)[0])
        self.base['members'][1]['slot']=3
        self.invalid(self.base)

    def test_passive_tap_same_function(self):
        self.model['external']['A2']=source('A','in')
        self.base['members'][1]=dict(interface='A2',same_as='A')
        ports.validate(self.base,self.model)
        success,details=ports.bank(self.base)
        self.assertTrue(success)
        self.assertEqual(details['needed'],1)
        self.assertEqual(details['items'][1]['slot'],1)

    def test_protocol_requires_converter(self):
        q=dict(kind='port_profile',interface='BUS',carrier='bus',origin='transmitter',sink='display',
               address='port',watchdog_ms=10,points=[dict(signal=x,meaning='value',role=y,register=str(i),
                normal='high',on_stale='invalid',on_break='invalid',source='card',quality='QUALITY')
                  for i,(x,y) in enumerate([('QUALITY','quality'),('VALUE','status')])])
        ports.validate(q,self.model)
        ok,v=ports.measure(q,self.model,self.data)
        self.assertIsNone(ok)
        self.assertIn('conversion',v['missing'])
        self.invalid(dict(q,carrier='level'))
        self.invalid(dict(q,points=q['points'][:1]))
        self.invalid(dict(q,points=q['points']+[dict(q['points'][0],signal='PSEUDO')]))
        q['points'][1]['register']='0'
        r=ports.measure(q,self.model,self.data)[1]
        records=ports.collect(self.model,self.data,[
            dict(kind='port_profile',result=r,id='Q',ref='R1',use='diagnostic',passed=False,retired=False)])
        self.assertEqual(records['port_counts']['collisions'],1)
        self.assertEqual(records['port_counts']['comparable_registers'],2)
        self.assertTrue(all('register_conflict'in x['missing'] and not x['complete'] for x in records['port_points']))
        self.assertFalse(any('register_conflict'in x['missing'] for x in r['points']))
        self.assertEqual(records['port_conflicts'][0]['keys'],['BUS.QUALITY','BUS.VALUE'])

    def test_response_edge_after_request(self):
        ports.validate(self.pair,self.model)
        self.invalid(dict(self.pair,ack='RUN'))
        self.invalid(dict(self.pair,feedback='A'))
        def outcome(seq,command=None):
            data=dict(scenarios=[dict(id='ARM',trace=seq,duration=15)])
            return ports.replies(command or self.pair,data)
        checks=[([frame(2,REQUEST=1),frame(10,B=1)],True,'returned'),
                ([frame(2,REQUEST=1),frame(11,B=1)],False,'late'),
                ([frame(1,REQUEST=1)],False,'timeout'),
                ([frame(8,REQUEST=1)],None,'unanswered'),
                ([frame(1,REQUEST=1,B=1)],None,'simultaneous'),
                ([frame(2,B=1),frame(3,REQUEST=1)],None,'preexisting'),
                ([frame(1,REQUEST=1),frame(2,REQUEST=0)],None,'cancelled'),
                ([frame(2,B=1)],None,'not_requested')]
        for seq,passed,status in checks:
            actual,r=outcome(seq)
            self.assertIs(actual,passed)
            self.assertEqual(r['events'][0]['status'],status)
            self.assertFalse(r['physical_approval'])
        self.assertIsNone(outcome(checks[0][0],{k:v for k,v in self.pair.items() if k!='limit_ms'})[0])

    def test_two_cycles_and_return(self):
        seq=[frame(1,REQUEST=1),frame(3,B=1),frame(4,REQUEST=0),frame(5,REQUEST=1)]
        ok,r=ports.replies(self.pair,dict(scenarios=[dict(id='ARM',trace=seq,duration=18)]))
        self.assertIsNone(ok)
        self.assertEqual([x['status'] for x in r['events']],['returned','preexisting'])

    def test_safety_vs_detection(self):
        s=stop_result([dict(t=0,LOAD=True),dict(t=15,LOAD=True,STILL_LIVE=True)],3,9,'inverter','all_stuck')
        data={'bench':[dict(id='n',case='test',profile='cold',passed=True,stop_result=s)]}
        row=review(data,[])['trip_voltage'][0]
        self.assertTrue(row['test_passed'])
        self.assertTrue(row['detection_only'])
        self.assertTrue(row['still_live'])
        self.assertFalse(row['deenergized'])
        self.assertEqual(row['live_ms'],12)
        self.assertIsNone(row['first_off_ms'])

    def test_safety_boundary_and_reapplication(self):
        item=lambda t,b:dict(t=t,LOAD=b)
        evaluate=lambda items:stop_result(items,4,10,'supply','normal')
        self.assertTrue(evaluate([item(0,True),item(10,False)])['deenergized'])
        self.assertFalse(evaluate([item(0,True),item(11,False)])['deenergized'])
        self.assertIsNone(evaluate([item(0,True),item(9,False)])['deenergized'])
        self.assertIsNone(evaluate([item(0,False),item(13,False)])['deenergized'])
        r=evaluate([item(0,True),item(6,False),item(9,True),item(10,False)])
        self.assertEqual(r['returned_ms'],9)
        self.assertEqual(r['live_ms'],3)
        self.assertFalse(r['deenergized'])
        self.assertFalse(r['still_live'])

    def test_fault_budget_separate_from_search(self):
        result=policy(dict(budget=4,fault_budget=98))
        self.assertEqual(result['budget'],4)
        self.assertEqual(result['fault_budget'],98)

    def test_untested_devices_are_not_failures(self):
        d=dict(shared_owners=[dict(part=v,outputs=['X','Y'],signal='SW') for v in ['K1','K2','K3']],
               failure_cases=[dict(part='K1',signal='SW',case='FLOW',at_ms=3,all_losses=[
                   dict(t=6,expr='~Y',state={'Y':1}),dict(t=9,expr='~Y',state={'Y':1})])],
               failure_coverage={'no_witness':['K3']})
        results=review(d,[])
        self.assertEqual(results['safety_counts']['distinct_events'],2)
        self.assertEqual(results['safety_counts']['distinct_expectations'],1)
        self.assertEqual([p['reason'] for p in results['fault_gaps']],['budget','no_witness'])

    def test_gap_shows_each_missing_group_and_supply_loss(self):
        data={'wire_contacts':[dict(id='Z.SET4',drive='T',supply='A',output='Z',left='L',right='R',
            owner='SW',group_no=1,pins=[],kind='nc')], 'scenarios':[dict(id='L',
                trace=[frame(0,A=True,Z=True),frame(113,A=False,Z=False)])]}
        cases=[dict(kind='function_trace',result=dict(aspect='wiring',missing=['Z.SET4','local']),id='PX')]
        r=review(data,cases)['open_contacts']
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]['on_loss'][0]['output'],[True,False])
        self.assertFalse(r[0]['numbered'])

if __name__=='__main__':unittest.main()
