from unittest import TestCase
from itertools import product

import test_mcp
from engine.panel_dual_reset import targets,synthesize,branches,certify
from engine.panel_choices import partitions
from engine.panel_control import stage,closed,traverses
from collections import Counter


class DualRelease(TestCase):
    def setUp(self):
        pin=dict(drive='IN',output='MEM',kind='nc',branch='RESET',owner='K1')
        leg=dict(id='K1',driver='IN',start='PICK',kind='interface',supply='PS',invert=False)
        self.model={'logic':{'MEM':dict(behavior='hold',critical=True,supply='PS',reset='~IN')}}
        self.trial=dict(lost=True,kind='part',fault='hold',id='K1',changed=['MEM'],at_check={'MEM':True})
        data=dict(original={'IN':False,'MEM':False},untruncated=True,baseline=True,at_ms=2,check_ms=3,
                  case='FAULT',source='IN',experiments=[self.trial])
        self.reference=dict(contract_results=[dict(id='J',kind='common_source',passed=False,result=data)],
                            wire_contacts=[pin],coils=[leg,dict(leg,id='K2')])

    def test_external_failure_is_not_an_internal_repair(self):
        self.trial['id']='FIELD'
        self.assertEqual(targets(self.model,self.reference),[])

    def test_equivalent_contact_paths_and_distinct_moving_parts(self):
        proof=targets(self.model,self.reference)
        self.assertEqual(len(proof),1)
        tree=synthesize('MEM',('&',('no','VALID'),('nc','IN')),proof)
        legs=[]
        stage(Counter(),'MEM','PS','clear',tree,legs,'RESET')
        for p in legs:p.update(supply='PS')
        branches(self.model,proof,legs)
        for a,b in product([False,True],repeat=2):
            self.assertEqual(traverses(closed(legs,{'IN':a,'VALID':b}),'PS','clear'),b and not a)
        for i,p in enumerate(legs[1:],1):
            p.update(owner='K'+str(i),mechanical='nc',group_no=i,pins=['a','b'])
        obj=dict(self.reference,wire_contacts=legs[1:],diverse_release=proof,repeaters=[
            dict(id='FIELD',after='PICK',signal='IN')])
        certify(obj)
        self.assertFalse(proof[0]['field_independent'])
        self.assertEqual(proof[0]['sensing'],['FIELD'])
        legs[2]['owner']='K1'
        with self.assertRaises(ValueError):certify(obj)

    def test_secondary_preserves_original_exclusion(self):
        original=dict(pack='a',load='MEM')
        independent=dict(pack='b',load='MEM',independent_of='a')
        other=dict(pack='c',load='B')
        parts=partitions([original,independent,other],[['MEM','B']])
        self.assertEqual([len(x)for x in parts],[1,1,1])
