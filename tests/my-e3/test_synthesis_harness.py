from unittest import TestCase
import test_mcp
import networkx as nx
from engine.panel_harness import connection


class Door(TestCase):
    def setUp(self):
        self.grid=nx.Graph()
        self.parts={}
        self.mount={}
        for i in range(4):
            x,y='a'+str(i),'b'+str(i)
            self.grid.add_edge(x,y,distance=12)
            self.parts[x]=self.parts[y]=i
            if i in (1,2):
                self.mount[i]={k:dict(id=x+str(k),moving=x,fixed='b'+str(k),max_mm=15+k)
                               for k in (0,3)}

    def try_path(self,terminals):
        return connection(terminals,self.parts,{1,2},self.mount,self.grid,{})

    def test_one_flexible_connection_per_door_component(self):
        p,e=self.try_path(['b1','b2','a1','a0'])
        self.assertIsNone(e)
        self.assertEqual(p['flex'],['a10','a20'])
        self.assertEqual(p['length_bound'],30)
        self.assertEqual(self.try_path(['b1','b2'])[0]['hub'],0)
        self.assertEqual(self.try_path(['b1','b2','a3'])[0]['hub'],3)

    def test_doors_never_substitute_for_fixed_routes(self):
        self.assertEqual(self.try_path(['a0','a1','a3'])[1],'no_fixed_tree')
        del self.mount[2][0]
        self.assertEqual(self.try_path(['a0','b2'])[1],'no_anchor')
        p,e=self.try_path(['a0','b0'])
        self.assertEqual(p['flex'],[])
        self.assertIsNone(e)
