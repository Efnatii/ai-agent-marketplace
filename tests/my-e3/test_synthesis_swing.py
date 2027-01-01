from unittest import TestCase
from math import cos,sin,radians
import test_mcp
from test_synthesis_space import rack
from engine.panel_swing import sweep,axes,audit
from engine.panel_rows import choose


class Hinge(TestCase):
    def test_between_angles_obstruction_and_mirror(self):
        # A pin of diameter 0.02 located on a 37.2-degree radial.
        a=radians(37.2)
        x,z=120*cos(a),120*sin(a)
        peg=(x-.01,z-.01,x+.01,z+.01)
        bar=(119.99,-.01,120.01,.01)
        self.assertIsNone(sweep(bar,peg,37))
        hit=sweep(bar,peg,90)
        self.assertLess(hit['start'],37.2)
        self.assertGreater(hit['end'],37.2)
        self.assertLess(hit['end']-hit['start'],.1)
        self.assertIsNone(sweep(bar,(x,z+10,x+.01,z+10.01),90))

    def test_mirrored_hinge_hand_and_vertical_exclusion(self):
        for hand,sgn in [('min',1),('max',-1)]:
            s,_,part=rack()
            f=s['faces'][0]
            f.update(plane=0,axis='-z',hinge=hand,role='door',
                     opening_deg=90,pins=['lower','upper'])
            f['rect']=[min(200*sgn,0),0,max(200*sgn,0),200]
            s['obstacles']=[dict(part(label,'fixed',[-2,y,-2,2,y+12,2]),face='wall')
                            for label,y in [('lower',2),('upper',120)]]
            b=sorted([70*sgn,72*sgn])
            pin=dict(part('bar','fixed',[b[0],5,69,b[1],20,72]),face='wall')
            s['obstacles'].append(pin)
            edge=sorted([99*sgn,101*sgn])
            result=dict(placements=[part('pilot','new',[edge[0],8,-1,edge[1],21,1])],
                        summary=dict(displaced=0),added=[])
            self.assertEqual(audit(s,result)['conflicts'],1)
            pin['box'][1]=22;pin['box'][4]=30
            self.assertTrue(audit(s,result)['clear'])
            s['obstacles'][0]['box'][0]=-.5
            with self.assertRaises(ValueError):axes(s)

    def test_mixed_heights_cannot_consume_the_same_space_twice(self):
        def lane(length,height):
            return dict(bound=[0,0,length,height],face='door',center=height/2,
                        box=[0,0,0,length,height,95],length=length,height=height,start=0,
                        clear_depth=95,ducts=['a','b'],style='existing')
        rows=[lane(700,75),lane(640,96)]
        devices=[dict(width=18,height=h,depth=65) for h in [75]*22+[96]*5]
        self.assertEqual(choose(rows,devices,dict(separation=1,channel=30)),rows[1:])
