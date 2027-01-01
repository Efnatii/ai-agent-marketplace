"""Counterexamples for combining studies across different mounting surfaces."""
import unittest
import copy
import test_mcp

from engine.panel_joint_routes import passages,port,separated
from engine.panel_route import adjacency
from test_synthesis_space import rack


class Passage(unittest.TestCase):
    def test_supported_aligned_opening(self):
        spec,_,part=rack()
        plate=spec['faces'][0]
        upper=dict(plate,id='upper',rect=[0,204,500,410])
        faces={'main':plate,'upper':upper}
        low=part('lower','duct',[30,140,0,400,165,40])
        high=dict(part('higher','duct',[60,230,0,445,255,40]),face='upper')
        case=spec['assumptions']
        result=list(passages(plate,upper,low,high,case,[low,high]))
        self.assertEqual(len(result),1)
        joint=dict(result[0],id='new')
        self.assertEqual(joint['gap_mm'],4)
        self.assertTrue(port(faces,joint,high))
        graph=adjacency(faces,[low,high,joint])
        self.assertEqual(set(graph.neighbors('new')),{'lower','higher'})
        # A nominal ID cannot join a moving fixture or a real gap.
        self.assertFalse(port(dict(faces,upper=dict(upper,role='door')),joint,high))
        high['box'][1]+=.1
        self.assertFalse(port(faces,joint,high))
        brace=part('stop','fixed',[55,190,0,500,200,100])
        self.assertFalse(list(passages(plate,upper,low,high,case,[low,high,brace])))

    def test_turn_onto_a_side_surface(self):
        spec,_,part=rack()
        wall=dict(spec['faces'][0],id='west',axis='+x',role='side')
        main=spec['faces'][0]
        a=dict(part('side','duct',[0,80,90,40,105,160]),face='west')
        b=part('board','duct',[7,10,0,45,170,40])
        z=list(passages(wall,main,a,b,spec['assumptions'],[a,b]))
        self.assertEqual(z[0]['box'],[0,80,40,40,105,90])
        self.assertEqual(z[0]['angle'],90)
        self.assertFalse(list(passages(dict(wall,role='door'),main,a,b,spec['assumptions'],[a,b])))

    def test_two_domains_cannot_share_a_new_unoccupied_transition(self):
        spec,_,part=rack()
        duct=part('duct','duct',[50,120,0,480,145,40])
        wires=dict(coils=[dict(id=k,start=k,back='common'+k,domain=d)for k,d in
                          [('x','AC24'),('y','DC24'),('z','AC24')]])
        initial=dict(fill=[],links={k:dict(ends=[],segments=[],complete=False)for k in 'xyz'})
        trial=dict(links={k:dict(ends=['duct'],segments=[],complete=True)for k in 'xyz'})
        previous=copy.deepcopy(initial)
        plan=separated(spec,[duct],wires,initial,trial)
        self.assertEqual(plan['used'],['x','z'])
        self.assertEqual(plan['skipped'],{'joint_limit':1})
        self.assertEqual(initial,previous)
        self.assertFalse(plan['approval'])
