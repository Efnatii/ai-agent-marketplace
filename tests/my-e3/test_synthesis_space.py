"""Dimensional proof on a wholly synthetic enclosure."""
import unittest
import test_mcp

from engine.panel_grid import plan,box,overlaps
from engine.panel_route import adjacency,route
from engine.panel_space import valid


def rack():
    face=dict(id='main',axis='+z',rect=[0,0,500,200],plane=0,role='plate',title='board',source='reference')
    part=lambda k,role,box:dict(id=k,face='main',kind=role,title=k,box=box)
    opts=dict(edge=5,headroom=15,exit=8,rail=8,wire_od=2,fill=.4,wall=2,separation=1,channel=25,
              reach=80,door_margin=15,over_gap=20)
    s=dict(faces=[face],obstacles=[
        part('bottom','duct',[10,10,0,490,40,50]),part('top','duct',[10,160,0,490,190,50]),
        part('rail','rail',[45,83,0,420,117,7.5])],
        contract='studied',source='test',sha256='a'*64,unit='mm',assumptions=opts)
    units=[dict(id=str(n),domain='DC24',article='driver',supply='low',name='x',
          width=30,height=96,depth=65) for n in range(10)]
    return s,units,part


class Space(unittest.TestCase):
    def test_project_attachment_cannot_be_a_netlist(self):
        spec,_,_=rack()
        contracts=[dict(kind='mount_span',id='studied',rails_source='a'*64)]
        valid(spec,contracts)
        for key in ('placed','commands','approval'):
            with self.assertRaises(ValueError):valid(dict(spec,**{key:True}),contracts)
        with self.assertRaises(ValueError):valid(dict(spec,sha256='b'*64),contracts)
        with self.assertRaises(ValueError):valid(dict(spec,unit='inch'),contracts)

    def test_measure_the_actual_rows_separately_from_total_capacity(self):
        from engine.panel_space_review import occupied
        spec,units,_=rack()
        result=plan(spec,units,exchange=False,extend=False)
        s=occupied(spec,result)['summary']
        self.assertEqual((s['articles_mm'],s['spacing_mm'],s['span_mm'],s['extent_mm']),
                         (300.,9.,309.,319.))
        self.assertLess(s['extent_mm'],s['planned_mm'])
        result['placements'][1]['box'][0]-=1
        with self.assertRaises(ValueError):occupied(spec,result)

    def test_plate_move_includes_keep_out_and_unassigned_parts(self):
        from engine.panel_space_review import verification
        spec,_,_=rack()
        spec['obstacles']=[dict(id='X',kind='service',box=[5,5,5,10,10,10])]
        access=dict(devices=[dict(device='CB',minimum_mm=25,article='N',warnings=['wider'])])
        option=dict(plate=dict(device='CB',box=[11,0,0,36,20,30],keepout=[1,0,0,46,22,30],article='N'),
                    positions=[],withdraw=[])
        a=verification(spec,dict(placements=[],added=[]),access,option)
        self.assertFalse(a['outline_clear'])
        self.assertEqual(a['collisions'],[['CB','X']])
        self.assertEqual(a['covered'],['CB'])
        self.assertFalse(a['applied'] or a['approval'])

    def test_depth_and_duct_access_are_mandatory(self):
        s,units,part=rack()
        q=plan(s,units,exchange=False,extend=False)
        self.assertEqual(q['summary']['placed'],10)
        self.assertFalse(q['collisions'])
        for obstruction in (part('door','fixed',[0,0,43,500,200,76]),
                            part('extra','duct',[0,57,0,500,143,45])):
            t=dict(s,obstacles=s['obstacles']+[obstruction])
            self.assertEqual(plan(t,units,exchange=True,extend=False)['summary']['placed'],0)
        s['assumptions']['exit']=15
        self.assertEqual(plan(s,units,exchange=True,extend=False)['summary']['placed'],0)

    def test_overhead_requires_evidence_and_clearance(self):
        s,units,part=rack()
        f=s['faces'][0]
        f.update(role='over',plane=180)
        for o in s['obstacles']:
            o['box'][2]+=180;o['box'][5]+=180
        u=part('under','nonservice',[0,0,0,500,200,150])
        s['obstacles'].append(u)
        self.assertEqual(plan(s,units,exchange=True,extend=False)['summary']['placed'],0)
        u['access_basis']='Test plate with sealed core'
        self.assertEqual(plan(s,units,exchange=True,extend=False)['summary']['placed'],10)
        u['box'][5]=162
        self.assertEqual(plan(s,units,exchange=True,extend=False)['summary']['placed'],0)

    def test_one_xyz_frame_for_door_and_side(self):
        a=box(dict(axis='-z',plane=360),260,100,310,180,90)
        b=box(dict(axis='-x',plane=370),240,100,345,180,70)
        self.assertTrue(overlaps(a,b))
        self.assertFalse(overlaps(a,box(dict(axis='+x',plane=0),240,100,345,180,70)))

    def test_hinges_are_not_duct_bridges(self):
        s,units,part=rack()
        f=s['faces'][0]
        adj=[part('lower','duct',[0,0,0,120,25,40]),
             part('side','duct',[120,0,0,145,180,40])]
        graph=adjacency({'main':f},adj)
        self.assertTrue(graph.has_edge('lower','side'))
        adj[1]['face']='other'
        graph=adjacency({'main':f,'other':dict(f,role='door',axis='-z')},adj)
        self.assertFalse(graph.has_edge('lower','side'))
        q=plan(s,units,exchange=False,extend=False)
        d=dict(coils=[dict(id=u['id'],start='live',back='back',domain='DC24') for u in units])
        r=route(s,q,d)
        self.assertEqual(r['routed'],2)
        d['coils'][0]['id']='not-placed'
        self.assertEqual(route(s,q,d)['routed'],0)

    def test_shared_channel_is_a_single_physical_volume(self):
        spec,units,part=rack()
        spec['faces'][0]['rect']=[0,0,190,309]
        spec['obstacles']=[part('away','fixed',[500,0,0,520,50,5])]
        layout=plan(spec,units,exchange=True,extend=True)
        self.assertEqual(len(layout['placements']),10)
        self.assertFalse(layout['collisions'])
        self.assertEqual(layout['summary']['shared_ducts'],1)
        self.assertEqual(len(layout['added']),3)
        rows=sorted((r for r in layout['rows']if r['count']),key=lambda r:r['center'])
        self.assertEqual(rows[0]['ducts'][1],rows[1]['ducts'][0])
        spec['obstacles'].append(part('edge','fixed',[0,0,40,190,309,42]))
        self.assertFalse(plan(spec,units,exchange=True,extend=True)['placements'])

    def test_add_only_a_missing_side_of_an_existing_channel(self):
        spec,units,part=rack()
        spec['faces'][0]['rect']=[0,0,500,174]
        spec['obstacles']=[part('bottom','duct',[10,6,0,490,31,40])]
        layout=plan(spec,units,exchange=True,extend=True)
        self.assertEqual(sum(bool(d['serves']) for d in layout['added']),1)
        self.assertEqual([d.get('joins') for d in layout['added'] if d.get('joins')],
                         [['bottom',layout['rows'][0]['ducts'][1]]])
        self.assertEqual(layout['rows'][0]['ducts'][0],'bottom')
        self.assertEqual(layout['summary']['placed'],10)
        spec['assumptions']['reach']=11
        self.assertEqual(plan(spec,units,exchange=True,extend=True)['summary']['placed'],0)

    def test_no_channel_through_a_closed_gap_or_a_corner(self):
        from engine.panel_trunks import join
        spec,units,part=rack()
        main=spec['faces'][0]
        rows=[part('A','duct',[25,5,0,390,30,40]),part('B','duct',[25,160,0,390,185,40])]
        simple=dict(placements=[],added=[])
        links=join(spec,simple,rows)
        self.assertEqual(len(links),1)
        self.assertEqual(links[0]['width'],25)
        self.assertEqual(len(join(spec,simple,rows+[part('fuse','service',[0,42,0,450,125,51])])),0)
        rows[1]['box']=[390,30,0,445,185,40]
        self.assertFalse(adjacency({'main':main},rows).has_edge('A','B'))
        rows[1]['box']=[35,15,40,445,185,80]
        self.assertFalse(adjacency({'main':main},rows).has_edge('A','B'))

    def test_equal_bodies_can_exchange_seats_without_changing_copper(self):
        from engine.panel_locality import optimise
        import copy
        spec,units,part=rack()
        q=plan(spec,units[:4],exchange=False,extend=False)
        q['rows'].append(dict(q['rows'][0],id='B',ducts=['bottom2','top2']))
        for u in q['placements'][2:]:u.update(row='B',face='door')
        spec['faces'].append(dict(spec['faces'][0],id='door',plane=400))
        for d in spec['obstacles'][:2]:
            spec['obstacles'].append(dict(d,face='door',id=d['id']+'2',box=[x+(400 if i in (2,5)else 0)for i,x in enumerate(d['box'])]))
        data=dict(coils=[dict(id=str(n),domain='DC24',start='p'+str(n%2),back='return'+str(n%2))for n in range(4)])
        original=copy.deepcopy(data)
        initial=route(spec,q,data)
        final,trace=optimise(spec,q,data,initial)
        self.assertEqual((initial['routed'],final['routed']),(0,4))
        self.assertTrue(trace['used'])
        self.assertEqual(data,original)
