from unittest import TestCase

import test_mcp
from engine.panel_service_implications import evaluate


class Opposite(TestCase):
    def test_actual_event_not_an_independent_boolean_cube(self):
        m={'properties':{k:dict(title=k,refs=['a'],given=g,must=c)for k,g,c in [
           ('permit','P','Y'),('drop','Q','~Y & ~Z'),('other','P','~Y | Z')]}}
        ideal=[dict(t=0,delta={'P':1,'Y':1}),dict(t=3,delta={'P':0,'Q':1,'Y':0})]
        real=[dict(t=0,delta={'P':1,'Y':1}),dict(t=3,delta={'Q':1}),
              dict(t=5,delta={'Z':1}),dict(t=9,delta={'Y':0}),dict(t=12,delta={'Q':0})]
        d=dict(service_effects=dict(periods=[dict(id='p',kind='plant',duration=20)]),
               service_motion=dict(cases=[dict(id='p',field=True,trace=real)]),
               frame_signals=['Y','Z','P','Q'],scenarios=[dict(id='p',trace=ideal)])
        got=evaluate(m,d)
        self.assertFalse(got['conflicts']['reference'])
        first,last=got['conflicts']['actual']
        self.assertEqual(first['zero'],['drop'])
        self.assertEqual(first['one'],['permit'])
        self.assertEqual((first['start'],first['duration'],first['level']),(3,6,1))
        self.assertEqual((last['start'],last['duration'],last['level']),(9,3,0))
        self.assertEqual(first['trigger'],dict(P=1,Q=1))
        self.assertEqual(last['refs'],['a'])
