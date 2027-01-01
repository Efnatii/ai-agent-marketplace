"""Non-contact outputs, quality and missing bus addresses."""
from types import SimpleNamespace
import unittest
import test_mcp
from engine.panel_channels import outputs, quality, observe


def model():
    m=dict(logic={'EXPORT':dict(title='run',role='data',expr='~STALLED & RUN',supply='POWER')},
           external={'X':dict(id='X',direction='out',expression='EXPORT',medium='Modbus RTU')},
           inputs={},settings={},arcs=[('STALLED','EXPORT'),('RUN','EXPORT')],duties={})
    return m,dict(POWER=dict(found=True,source='dc'))


class Channel(unittest.TestCase):
    def test_quality_zero_and_omissions(self):
        opts=dict(powered=True,registered=True,online=True,value=False)
        self.assertEqual(quality(**opts),('good',False))
        for k,r in [('powered','no_supply'),('registered','register_missing'),('online','no_reply')]:
            self.assertEqual(quality(**dict(opts,**{k:False})),(r,None))
        self.assertEqual(quality(**dict(opts,value=None)),('invalid_payload',None))

    def test_only_a_sole_protocol_consumer(self):
        for delta in [lambda m:m['arcs'].append(('EXPORT','another')),
                      lambda m:m['logic']['EXPORT'].update(critical=True),
                      lambda m:m['external']['X'].update(medium='dry contact'),
                      lambda m:m['external']['X'].update(direction='both'),
                      lambda m:m['logic']['EXPORT'].update(role='trip')]:
            m,feed=model()
            delta(m)
            self.assertFalse(outputs(m,feed))
        m,feed=model()
        self.assertFalse(outputs(m,{}))
        m['logic']['EXPORT']['intent']='STALLED | RUN'
        with self.assertRaises(ValueError):outputs(m,feed)

    def test_message_and_supply_evaluated_independently(self):
        m,feed=model()
        pack=outputs(m,feed)
        self.assertEqual(list(pack),['EXPORT'])
        self.assertFalse(pack['EXPORT']['transmission_verified'])
        self.assertIsNone(pack['EXPORT']['ports'][0]['register'])
        watch=SimpleNamespace(keys=['STALLED','RUN','POWER','EXPORT'],
             reports=[[0,1,1,1],[1,1,1,0],[0,1,0,0]])
        row=observe(pack,watch)[0]
        self.assertTrue(row['passed'])
        self.assertEqual((row['without_supply'],row['with_supply_true'],row['with_supply_false']),(1,1,1))
        watch.reports[0][3]=0
        self.assertFalse(observe(pack,watch)[0]['passed'])
