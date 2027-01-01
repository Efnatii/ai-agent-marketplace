"""Counterexamples for catalogue-based duct expansion."""
import unittest
import copy
import test_mcp
from engine.panel_wireway import section,enlarge
from engine.panel_route import route
from test_synthesis_space import rack


def fixture():
    spec,u,part=rack()
    top=part('add','duct',[10,160,0,490,185,40])
    spec['obstacles']=spec['obstacles'][:1]
    p=dict(added=[top],summary=dict(displaced=0),rows=[dict(id='row',face='main',ducts=['bottom','add'])],
           placements=[dict(id=str(k),row='row',box=[k*4+10,65,1,k*4+12,135,66])for k in range(96)])
    data=dict(coils=[dict(id=t['id'],start=t['id']+'q',back='common',domain='DC24')
                      for t in p['placements']])
    return spec,p,data,part


class Wireway(unittest.TestCase):
    def test_only_unused_depth_behind_new_cover(self):
        spec,p,data,part=fixture()
        baseline=copy.deepcopy([spec,data])
        r=route(spec,p,data)
        self.assertEqual(r['overfilled'],1)
        after=enlarge(spec,p,data,r)
        self.assertEqual([spec,data],baseline)
        self.assertEqual([p['added'][0]['box'][5],after['overfilled']],[60,0])
        self.assertEqual(p['sections']['changed'][0]['catalogue_area'],1139)
        self.assertFalse(p['sections']['approved'])
        self.assertEqual(after['links'].keys(),r['links'].keys())

    def test_reject_obstruction_and_preserve_source(self):
        spec,p,data,part=fixture()
        spec['obstacles'].append(part('stop','fixed',[40,162,70,100,180,80]))
        r=enlarge(spec,p,data,route(spec,p,data))
        self.assertEqual(r['overfilled'],1)
        self.assertEqual(p['added'][0]['box'][5],40)
        self.assertEqual(p['sections']['rejected'][0]['obstacle'],'stop')
        self.assertIsNone(section(spec['faces'][0],p['added'][0],spec['assumptions'],False)[1])

    def test_spine_connects_real_edges_and_preserves_exits(self):
        from engine.panel_spines import connect
        spec,_,part=rack()
        inputs=[part('left','duct',[35,15,0,342,40,40]),
                part('centre','duct',[35,85,0,380,110,40]),
                part('right','duct',[35,159,0,380,184,40])]
        rows=dict(placements=[],added=[])
        spines=connect(spec,rows,inputs)
        self.assertEqual(len(spines),1)
        self.assertEqual(spines[0]['box'],[10,15,0,35,184,40])
        self.assertEqual(set(spines[0]['joins']),{'left','right','centre'})
        protected=dict(placements=[part('keep','service',[0,47,0,500,152,25])],added=[])
        self.assertFalse(connect(spec,protected,inputs))
        # No link from an identical 2D projection on a second panel.
        spec['faces'].append(dict(spec['faces'][0],id='side',plane=-80))
        inputs[1].update(face='side',box=[35,85,-80,380,110,-40])
        self.assertEqual(connect(spec,rows,inputs)[0]['joins'],['left','right'])

    def test_separate_ac_dc_without_changing_nets(self):
        from engine.panel_segregation import separate
        spec,_,part=rack()
        spec['faces'][0]['rect']=[0,0,500,450]
        spec['obstacles']=[part('feed'+str(i),'duct',[40,y,0,490,y+25,40])
                           for i,y in enumerate((10,160,240,390))]
        spec['obstacles'].append(part('link','duct',[15,10,0,40,415,40]))
        units=[dict(id=str(i),row=str(i//2),width=45,height=80,depth=62,face='main',article='one',
                    box=[55+i*50,50+230*(i//2),0,100+i*50,130+230*(i//2),62])for i in range(4)]
        test=dict(placements=units,added=[],rows=[dict(id=str(i),face='main',
                  ducts=['feed'+str(2*i),'feed'+str(2*i+1)])for i in range(2)])
        data=dict(coils=[dict(id=str(i),start='line'+str(i%2),back='return'+str(i%2),
                  domain=['AC24','DC24'][i%2])for i in range(4)])
        original=copy.deepcopy(data)
        before=route(spec,test,data)
        self.assertGreater(before['mixed'],0)
        after,proof=separate(spec,test,data,before)
        self.assertTrue(proof['verified'])
        self.assertEqual((after['clear'],after['mixed']),(4,0))
        self.assertEqual((data,proof['lost']),(original,[]))
        self.assertEqual(after['links'],route(spec,test,data)['links'])

    def test_maximum_span_can_be_inside_the_motion(self):
        from math import sqrt
        from engine.panel_passage import span
        v=span((1,0,0),(-1,-1,0),90)
        self.assertAlmostEqual(v['at_deg'],45)
        self.assertAlmostEqual(v['max_mm'],1+sqrt(2),places=4)
        self.assertGreater(v['max_mm'],max(v['closed_mm'],v['open_mm']))
        self.assertEqual(span((0,0,1),(0,0,20),90)['max_mm'],19)

    def test_one_net_per_surface_not_one_per_pin(self):
        from engine.panel_passage import doors
        spec=dict(faces=[dict(id='one',role='door'),dict(id='two',role='door'),dict(id='S',role='plate')])
        paths=dict(fill=[dict(id=k,face=v)for k,v in zip('abcd',['one','one','two','S'])],
                   links=dict(local=dict(ends=['a','b']),cross=dict(ends=['a','b','c']),
                              lead=dict(ends=['b','d'])))
        self.assertEqual(doors(spec,paths),{'one':2,'two':1})

    def test_cable_example_is_not_an_area_at_full_fill(self):
        spec,p,data,part=fixture()
        cfg=dict(spec['assumptions'],wire_od=3.4,fill=.6)
        cap,s=section(spec['faces'][0],p['added'][0],cfg,True)
        self.assertEqual(s['reference_count'],22)
        self.assertLess(cap,22.1*3.1416*1.7**2)
