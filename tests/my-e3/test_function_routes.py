"""Trace from device or source to effect, without turning a path into a proof."""
from pathlib import Path
import sys
import unittest
import shutil
import networkx as nx
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
import test_projects
from engine import activity,api,projects,examples,build
from engine.common import pathof
from engine.panel_function_path import decorate
from engine.panel_differential_events import _role,inspect


class Passport(test_projects.LocalCase):
    def test_uid_visible_outside_first_page(self):
        projects.new('Alpha',examples.demo())
        shutil.copyfile(pathof('Alpha'),pathof('Mirror'))
        pathof('Z').write_bytes(b'Not a project')
        answer=api.call('my_e3_list',dict(details=True,limit=1))
        row=answer['entries'][0]
        self.assertEqual(row['other_files'],['Mirror.my_e3'])
        self.assertFalse(row['duplicate_in_page'])
        self.assertTrue(row['requires_disambiguation'])
        self.assertEqual(answer['unavailable'],1)
        self.assertIsNone(row['recorded'])

    def test_small_projects_keep_their_own_calculation_identity(self):
        projects.new('Small',examples.demo())
        build.compile_project('Small')
        state=activity.cursor('Small')
        self.assertEqual(state['profile'],'compact')
        self.assertTrue(state['engine_match'])
        self.assertFalse(state['verified'])
        self.assertFalse(state['recorded']['manufacturing'])


class Trace(unittest.TestCase):
    def test_multiple_sufficient_resets_not_individual_proofs(self):
        a,b=dict(A=0,B=0,V=1),dict(A=1,B=1,V=1)
        result=_role(dict(expr='V',reset='A | B'),a,b)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['sufficient'],['A','B'])
        self.assertEqual(result[0]['necessary'],[])
        result=_role(dict(expr='V',reset='A & B'),a,b)
        self.assertEqual(result[0]['sufficient'],[])
        self.assertEqual(result[0]['necessary'],['A','B'])

    def test_first_drop_and_late_coincidence(self):
        q=dict(observations=[dict(t=4,signal='Q')],changes=[dict(t=2,input='STOP',level=True)])
        model=dict(inputs=dict(STOP={}),logic=dict(Q=dict(behavior='hold',reset='STOP',expr='GO')))
        a={0:dict(GO=1,Q=1),4:dict(Q=0)}
        b={0:dict(GO=1,Q=1),2:dict(STOP=1,Q=0),3:dict(STOP=0)}
        out=inspect(q,model,(a,b))
        self.assertEqual(len(out),1)
        self.assertEqual(out[0]['t'],2)
        self.assertEqual(out[0]['roles'][0]['role'],'reset')
        self.assertEqual(out[0]['joined_at'],4)

    def test_assigned_origin_and_supply_are_not_a_wire(self):
        m=dict(inputs={'P':dict(sensing='Q',observe='closed'),'V':dict(kind='supply'),'R':{}},
               logic={'X':dict(expr='P',supply='V',reset='R'),'Y':dict(expr='X')},
               external={'EXT':dict(direction='out',expression='Y')})
        edges=[('P','X'),('V','X'),('R','X'),('X','Y')]
        graph=nx.DiGraph()
        graph.add_edges_from(edges)
        rows=[dict(signal=k,target=None,owners=['A'],contracts=[],destinations=['Y'])for k in graph]
        results=dict(joins=[dict(source=a,sink=b,task='history',demonstrated=False)for a,b in edges],
            network=dict(devices=[dict(id='Q.X',service='Q',auxiliaries=[dict(signals=['P'],roles=['open'])])]),
            supply_map=dict(V=dict(found=True,source='A')))
        summary={}
        decorate(m,results,graph,rows,summary)
        d={r['signal']:r for r in rows}
        self.assertTrue(d['P']['origin']['conflicts'])
        self.assertFalse(d['P']['origin']['mounts'])
        self.assertEqual(d['V']['origin']['kind'],'feed')
        self.assertIn('R',summary['primary_no_assignment'])
        path=next(t for t in results['effect_paths']if t['source']=='R')
        self.assertEqual(path['roles'],[['reset'],['expr']])
        self.assertEqual(path['interfaces'],['EXT'])
        self.assertFalse(path['isolated'])
        self.assertFalse(path['physical_approval'])
