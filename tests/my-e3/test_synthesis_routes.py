"""Nominal graph certificates must respect shared poles, direction and every root."""
import unittest
import test_mcp
import networkx as nx
from engine.panel_routes import ActiveRoutes


def proof(rows,origins):
    graph=nx.MultiDiGraph()
    arcs=[]
    for key,u,v,direction in rows:
        arcs.append(dict(id=key,left=u,right=v,device='switch' if key.startswith('pole') else key))
        graph.add_edge(u,v,key=key)
        if not direction:graph.add_edge(v,u,key=key)
    return ActiveRoutes(graph,origins,arcs)


class ActiveOnly(unittest.TestCase):
    def test_combined_sources_and_direction(self):
        rows=[('pole_A','a','T',False),('oneway','T','b',True),
              ('pole_B','n','N',False),('out','T','L',False)]
        p=proof(rows,['a','n','b'])
        self.assertEqual(['pole_A','out'],p.mandatory('L'))
        self.assertTrue(p.through('switch',['L','N'])['passed'])
        self.assertFalse(p.through('switch',['L','N','not_a_pin'])['passed'])
        self.assertFalse(p.through('switch',['T','L'])['passed'])
        self.assertFalse(p.through('switch',[])['passed'])
        q=proof(rows+ [('supply','b','T',True)],['a','n','b'])
        self.assertEqual(['out'],q.mandatory('L'))
        self.assertFalse(q.through('switch',['L','N'])['passed'])

    def test_distinct_parallel_arcs_are_not_a_single_pole(self):
        p=proof([('pole_1','a','b',False),('pole_2','a','b',False),
                 ('series','b','L',True)],['a'])
        self.assertEqual(['series'],p.mandatory('L'))
        self.assertFalse(p.through('switch',['L'])['passed'])
