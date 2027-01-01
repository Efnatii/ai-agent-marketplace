from types import SimpleNamespace
from unittest import TestCase
import test_mcp
from engine.panel_barriers import search


class BiasedPole(TestCase):
    def test_a_repeated_permissive_protects_against_a_separate_stuck_contact(self):
        slot=('run','SET')
        f=SimpleNamespace(conditions={slot:('a','z','dc',('x','y','dc'))},
            legs={slot:[('a','b','x',None,False,True),('b','z','y',None,False,True)]},
            contact_ids={slot:['p','q']},parts={'p':dict(owner='u',group_no=1),'q':dict(owner='v',group_no=1)})
        first=search(f,slot,[('C',12,dict(dc=True,x=False,y=False))],'x',True)
        self.assertEqual(list(first['witnesses']),['extra_path'])
        self.assertEqual(first['witnesses']['extra_path']['stuck'],{'q':True})
        self.assertFalse(first['eligible_for_removal'])
        self.assertEqual(search(f,slot,[('C',12,dict(dc=False,x=False,y=False))],'x',True)['witnesses'],{})

    def test_nc_uses_the_armature_position_before_inversion(self):
        slot=('test','SET')
        f=SimpleNamespace(conditions={slot:('a','z','dc',('x','dc'))},
            legs={slot:[('a','z','x',None,False,False)]},
            contact_ids={slot:['p']},parts={'p':dict(owner='stop',group_no=1)})
        sample=search(f,slot,[('C',120,dict(dc=True,x=True))],'x',False)
        self.assertEqual(sample['witnesses']['nominal']['cofactor'],1)
        self.assertEqual(sample['witnesses']['nominal']['actual'],0)

    def test_a_control_signal_cannot_resupply_another_coil(self):
        slot=('test','SET')
        f=SimpleNamespace(conditions={slot:('a','z','dc',('x','y','dc'))},
            legs={slot:[('a','b','x',None,False,True),('b','z','y','x',False,True)]},
            contact_ids={slot:['a','b']},parts={'a':dict(owner='u',group_no=1),'b':dict(owner='v',group_no=1)})
        sample=search(f,slot,[('C',12,dict(dc=True,x=False,y=True))],'x',True)
        self.assertNotIn('nominal',sample['witnesses'])
