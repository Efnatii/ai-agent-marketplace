"""A dimension is not a seat assignment or an operating-system approval."""
import copy
import unittest
import test_mcp
from engine.panel_access import compare


def fixture():
    body=dict(kind='breaker',poles=2,label='Q1',id='breaker.one',candidate='2CDS282001R0065',
              auxiliaries=[dict(mount='A',article='2CDS200912R0001',signals=['aux1','aux2']),
                           dict(mount='B',article='2CDS200912R0001',signals=['aux3'])])
    inputs=[dict(owner='block.1',signal=s,extension=dict(article='2CDS200936R0001',owner='block.2'))
            for s in ['aux1','aux2']]
    old=[dict(id='i1',kind='service',face='f',title='Q1',box=[15,0,0,50,88,69]),
         dict(id='i2',kind='service',face='f',title='Q1.ext',box=[5,0,0,15,88,69]),
         dict(id='i3',kind='service',face='f',title='Q10.extra',box=[50,0,0,82,88,69])]
    return dict(obstacles=old),dict(input_mechanisms=inputs,network=dict(devices=[body]))


class Seat(unittest.TestCase):
    def test_case_and_attached_bodies(self):
        spec,data=fixture()
        orig=copy.deepcopy([spec,data])
        r=compare(spec,data)['devices'][0]
        self.assertEqual(r['minimum_mm'],61.4)
        self.assertEqual(r['width_delta_mm'],16.4)
        self.assertEqual(r['footprint']['members'],['i1','i2'])
        self.assertEqual((r['fits'],r['approved']),(None,False))
        self.assertEqual([spec,data],orig)

    def test_repeated_prototype_and_incorrect_poles(self):
        spec,data=fixture()
        spec['obstacles'].append(dict(spec['obstacles'][0],id='i4'))
        data['network']['devices'][0]['poles']=4
        r=compare(spec,data)['devices'][0]
        self.assertIsNone(r['footprint'])
        self.assertIsNone(r['width_delta_mm'])
        self.assertEqual(r['warnings'],['ambiguous','poles'])

    def test_internal_accessories_and_mapped_actuator(self):
        spec,data=fixture()
        body=data['network']['devices'][0]
        body.update(poles=4,candidate='356363',service='scope1',
            auxiliaries=[dict(article='357153',mount='L_CS'),dict(article='357149',mount='R_FTS')])
        data['network']['actions']=[dict(service='scope1',kind='mechanical',end=body['id'])]
        data['motor_demands']=[dict(article='357177',duty='scope1',mapped=True)]
        spec['faces']=[dict(id='f',axis='+z',role='plate')]
        spec['obstacles']=[dict(id='a',title='Q1',kind='service',box=[10,0,20,150,165,138],face='f'),
                           dict(id='b',title='screen',kind='fixed',box=[0,0,172,200,200,175])]
        ans=compare(spec,data)
        self.assertEqual(ans['devices'][0]['minimum_mm'],140)
        self.assertEqual(ans['aperture_risks'],1)
        self.assertFalse(ans['motors'][0]['approval'])
        data['network']['actions'][0]['kind']='electrical'
        body['auxiliaries'][1]['mount']='left'
        ans=compare(spec,data)
        self.assertIn('accessory',ans['devices'][0]['warnings'])
        self.assertEqual(ans['motors'][0]['reason'],'link')

    def test_keep_support_and_observe_blocked_end(self):
        from engine.panel_seats import rail_spans,distribute
        track=dict(id='r',face='f',box=[0,110,0,200,145,7.5])
        stop=dict(id='fix',box=[10,100,2,21,155,10])
        clip=dict(id='clip',box=[190,120,2,198,150,30])
        cfg=dict(edge=5,separation=1)
        spans=list(rail_spans(track,[track,clip,stop],set(),cfg))
        self.assertEqual([b['span']for b in spans],[[5,9],[22,189]])
        one=dict(rail='r',device='d',position='b',article='x',
                 footprint=dict(extent=[47,102]),minimum_mm=68.)
        two=dict(one,device='y',position='y',minimum_mm=98.)
        good=distribute(spans,[one],[two],1)
        self.assertEqual(good['spare'],0)
        self.assertEqual(len(good['positions']),2)
        self.assertEqual(distribute(spans,[one],[two],1,limit=1)['state'],'budget')
        two['minimum_mm']+=.2
        self.assertEqual(distribute(spans,[one],[two],1)['state'],'capacity')
