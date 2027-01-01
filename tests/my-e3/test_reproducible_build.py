from unittest import TestCase
import test_mcp
import networkx as nx
import z3
from engine.panel_control import query
from engine.panel_route import component_ids


class Reproducible(TestCase):
    def test_many_witnesses_one_projection(self):
        a,b,c,d=z3.Bools('a b c d')
        for order in ([a,b,c,d],[d,c,b,a]):
            env={str(v):v for v in order}
            for terms in ([a,b,c],[c,b,a]):
                predicate=z3.PbEq([(v,1)for v in terms],2)
                state,values=query(predicate,env)
                self.assertEqual((state,values),('sat',{'a':False,'b':True,'c':True}))

    def test_projected_counterexample_preserves_hidden_variables(self):
        a,b,h=z3.Bools('a b hidden')
        env={'x':a,'y':b}
        self.assertEqual(query(z3.And(h,a==h,z3.Xor(a,b)),env),
                         ('sat',{'x':True,'y':False}))
        self.assertEqual(query(z3.And(h,a==h,z3.Not(a)),env),('unsat',{}))

    def test_filtering_ducts_keeps_one_stable_component_order(self):
        nodes=['q','z','a','b','c','f','e','m']
        for ordering in (nodes,nodes[::-1]):
            g=nx.Graph()
            g.add_nodes_from(ordering)
            g.add_edges_from([('b','z'),('z','m'),('q','a'),('c','f')])
            view=g.subgraph({'z','q','b','a','c','f','e'})
            self.assertEqual(component_ids(view),{'a':0,'q':0,'z':1,'b':1,'c':2,'f':2,'e':3})
