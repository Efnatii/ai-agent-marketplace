import unittest
from copy import deepcopy
import test_mcp
from engine.panel_timer_isolation import assign_inputs,independent,limits,interfaces
from engine.panel_service_cause import substitute
from engine.panel_service_aperture import topology,analyse_path


def timer_set():
    def leg(key,end):
        return dict(id=key,output='D',owner='K'+key,left='L',right=end,pins=['11','14'])
    return dict(circuits=[dict(signal='D',source='L',back='N',supply='V',request='A',
                     reset='Z',points=['P','R'],proof=True)],
        cell_plan=[dict(id='M.D',signal='D',pair=['L','N'],start='A',stop='Z',supply='V',output='OUT',
                    device=dict(article='H5CC-A',interface=dict(guard=True)),
                    ports=[dict(role='start',inputs=['A']),dict(role='reset_priority',inputs=['Z']),
                           dict(role='low_before_edge',inputs=['E'])])],
        supply_map={'V':dict(pair=['L','N'])},bodies=[],
        wire_contacts=[leg('P','A'),leg('R','Z')])


class TimerIsolation(unittest.TestCase):
    def test_independent_power_and_local_return(self):
        d=timer_set()
        summary=assign_inputs(d)
        self.assertEqual(summary['thresholds'],{'unknown':2})
        cell=d['cell_plan'][0]
        self.assertEqual(cell['pair'],['L','N'])
        self.assertEqual(cell['terminals'],{'1':'N','2':'L','3':'L','4':'OUT',
                        '6':'M.D.IN.6','7':'Z','8':'A'})
        self.assertIsNone(cell['ports'][-1]['hardware_pin'])
        self.assertTrue(all(p['left']=='M.D.IN.6' for p in d['wire_contacts']))
        self.assertEqual(d['circuits'][0]['source'],'M.D.IN.6')
        # A normally open backfeed is missed by an off-state sample.
        d['wire_contacts'].append(dict(left='N',right='Z',kind='no'))
        self.assertFalse(independent(d,d['timer_wiring']['rows']))

    def test_no_shared_path_even_on_same_supply(self):
        d=timer_set()
        d['wire_contacts'][0]['shared_by']=['D','OTHER']
        with self.assertRaises(ValueError):assign_inputs(d)
        d=timer_set()
        d['wire_contacts'][0].update(right='N')
        with self.assertRaises(ValueError):assign_inputs(d)

    def test_no_jump_between_minimum_and_measured(self):
        spec=interfaces()['H5CC-AS']
        card=dict(contact_min_mw=300,contact_min_v=5,contact_min_ma=5)
        self.assertEqual(limits(spec,card),'below')
        self.assertEqual(limits(spec,dict(card,contact_min_mw=60)),'nominal')
        self.assertEqual(limits(spec,{}),'unknown')

    def test_diagnostic_keeps_other_transitions_and_refuses_field(self):
        source=dict(steps=[dict(t=t,set={b:x})for t,b,x in [(1,'R',1),(3,'R',0),(4,'I',1)]],duration=70)
        frozen=deepcopy(source)
        self.assertIsNone(substitute(source,'R',4,13))
        self.assertIsNone(substitute(dict(source,field=[]),'R',6,13))
        changed=substitute(source,'R',6,13)
        self.assertEqual([q['t']for q in changed['steps']],[4,6,13])
        self.assertEqual(source,frozen)

    def test_no_window_before_self_hold(self):
        def pole(name,a,b):
            return dict(id=name,drive=name,owner=name,pins=['1','2'],left=a,right=b,kind='no',supply='S')
        p=[pole('A','L','X'),pole('B','X','Y'),pole('C','Y','Z'),dict(pole('D','L','Z'),self_hold=True)]
        c=dict(holding_contact='D',proof=True,points=list('ABCD'),supply='S',source='L',request='Z')
        spec=topology(c,p,'D','B')
        pos=[(0,5,dict(S=True,B=True),dict(A=True,C=False,D=False),{},False),
             (5,8,dict(S=True,B=True),dict(A=False,C=False,D=False),{},False),
             (8,14,dict(S=True,B=True),dict(A=False,C=True,D=False),{},False)]
        ans=analyse_path(spec,dict(A={},C={},D=dict(make=3)),('L','Z','S'),pos,('B',14))
        self.assertEqual(ans['disjoint'][0]['gap_ms'],3)
        self.assertEqual(ans['result'],'no_path')
        p.append(pole('E','X','Z'))
        c['points'].append('E')
        shape=topology(c,p,'D','B')
        self.assertIsNone(shape)  # button bypass is not a mandatory path
