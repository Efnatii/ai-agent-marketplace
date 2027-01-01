from unittest import TestCase

import test_mcp
from engine.panel_operator_rails import split
from engine.panel_faults import Failure


class SeparateSensing(TestCase):
    def setUp(self):
        self.model={'inputs':{'PB':{'kind':'button'}},'logic':{
            'R':dict(role='state',critical=True,behavior='hold',supply='B',reset='PB | END',required='OFF & A'),
            'Y':dict(role='permit',target='motor',critical=True),
            'J':dict(role='interlock',critical=True,behavior='latch')}}
        self.lines={'B':dict(found=True,domain='AC240',pair=['P','N'])}
        self.slots=[dict(number=j,kind='nc',pins=[str(j)+'1',str(j)+'2',None]) for j in (1,2,3)]
        self.spec=dict(slots=self.slots,kit='K',actuator='motor')
        self.used=[(dict(load=k,supply='A',branch='SET',kind='nc'),z)
                   for z,k in zip(self.slots[1:],('Y','J'))]
        self.left=[dict(load=k,supply=r,branch='RESET',kind='no')for k,r in [('R','B'),('J','A')]]
        self.gate=dict(self.slots[0],gate='nc')

    def allocation(self):
        return split(self.model,self.lines,'PB',self.spec,'A',self.used,self.left,self.gate)

    def test_move_only_auxiliary_slot_keep_trip_and_two_pickups(self):
        fixed,relayed,banks=self.allocation()
        self.assertEqual(fixed,self.used[:1])
        self.assertEqual(len(relayed),3)
        self.assertEqual(banks['B']['number'],3)
        self.assertEqual(banks['B']['loads'],['R'])
        self.assertFalse(banks['B']['approved'])
        self.assertEqual(len(self.used),2)

    def test_cannot_take_a_trip_pole_or_assume_an_extra_slot(self):
        self.left[1]['branch']='SET'
        self.assertEqual(self.allocation()[2],{})
        self.left[1]['branch']='RESET'
        self.model['logic']['J']['target']='contactor'
        self.assertEqual(self.allocation()[2],{})

    def test_common_cut_after_factoring_keeps_separate_pickups(self):
        self.used[1][0]['points']=['CUT']
        self.left.pop()
        rows={'J':dict(self_hold=True,holding_contact='H',source='P',request='R',supply='A')}
        contacts=[dict(output='J',branch='SET',id=k,drive=d,left=a,right=b,kind=t)
                 for k,d,a,b,t in [('CUT','PB','P','Q','nc'),('CALL','D','Q','R','no'),('H','J','Q','R','no')]]
        def allocate():
            return split(self.model,self.lines,'PB',self.spec,'A',self.used,self.left,self.gate,
                         circuits=rows,contacts=contacts)[2]
        self.assertEqual(allocate()['B']['loads'],['R'])
        contacts[-1]['left']='P'
        self.assertFalse(allocate())
        contacts[-1]['left']='Q'
        self.model['logic']['Y']['role']='monitor'
        self.assertFalse(allocate())

    def test_failure_domains_are_physical(self):
        net={'wire_contacts':[],'coils':[dict(id='K'+str(i),start='tap'+str(i)) for i in [1,2]],
            'repeaters':[dict(id='PB',contact_id='PB.'+str(i)+'.IN',group_no=i,signal='TRIP',
                              after='tap'+str(i)) for i in (1,2)]}
        both=Failure(net,10,'PB','device','hold')
        one=Failure(net,10,'PB.2.IN','group','hold')
        self.assertEqual([x['group_no']for x in both.pins],[1,2])
        self.assertEqual([x['group_no']for x in one.pins],[2])
