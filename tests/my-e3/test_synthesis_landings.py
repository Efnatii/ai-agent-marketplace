from unittest import TestCase
from copy import deepcopy
import test_mcp
from engine.panel_accessory_routes import landings,candidates,missing_ports
from engine.panel_joint_routes import separated
from test_synthesis_space import rack


class FactoryMount(TestCase):
    def test_footprint_cannot_be_counted_twice(self):
        row=dict(source='drawing',minimum_mm=35,width_delta_mm=0,owners=['source.contact'],
                 footprint=dict(id='A',surface='plate',members=['A','B']))
        self.assertEqual(dict(candidates(dict(devices=[row]))),{'source.contact':row})
        other=dict(row,owners=['other'],footprint=dict(row['footprint'],members=['B','D']))
        self.assertFalse(list(candidates(dict(devices=[row,other]))))
        self.assertFalse(list(candidates(dict(devices=[dict(row,width_delta_mm=1)]))))
        self.assertFalse(list(candidates(dict(devices=[dict(row,warnings=['unknown_body'])]))))

    def test_back_plate_does_not_block_but_box_does(self):
        plate=dict(id='P',axis='+z')
        body=dict(extent=[10,40],level=[100,220],members=['cb'],back=8,front=52)
        channel=dict(id='c',face='P',box=[5,30,8,50,60,80])
        c=dict(separation=1,wire_od=2,reach=83,wall=2)
        def find(obstacles):
            return list(landings(plate,body,0,[channel],obstacles,c,[]))
        self.assertTrue(find([('base',[0,0,0,90,400,8])]))
        self.assertFalse(find([('block',[0,90,15,90,100,55])]))
        self.assertFalse(list(landings(plate,body,1,[channel],[],c,[])))
        self.assertFalse(list(landings(plate,body,0,[channel],[],dict(c,reach=54),[])))

    def test_all_terminal_positions_are_needed(self):
        self.assertEqual(missing_ports(dict(absent=['body']),{('body','1'),('body','2'),('other','3')},
                           [dict(owner='body',pin='1')]),{('body','2')})

    def test_typed_retry_may_not_displace_previous_feasible_run(self):
        spec,_,part=rack()
        duct=part('duct','duct',[50,120,0,480,145,40])
        wires=dict(coils=[dict(id=k,start=k,back='common'+k,domain=d)for k,d in
                          [('x','AC24'),('y','DC24'),('z','AC24')]])
        initial=dict(fill=[],links={k:dict(ends=[],segments=[],complete=False)for k in 'xyz'})
        trial=dict(links={k:dict(ends=['duct'],segments=[],complete=True)for k in 'xyz'})
        prior=deepcopy(initial)
        plan=separated(spec,[duct],wires,initial,trial,required={'y'})
        self.assertEqual(plan['used'],['y'])
        self.assertEqual(initial,prior)
