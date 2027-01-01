from copy import deepcopy
from unittest import TestCase

import test_mcp
from engine.common import digest
from engine import panel_reservation as reserve
from engine import panel_authority as auth


def item():
    return dict(kind='assembly', profile=auth.PROFILE, registry={}, settings={},
                modules=[dict(id='CONTROL',logic=dict(HOLD=dict(supply='A',domain='AC',reset='STOP',
                    behavior='hold',role='state',expr='REQ',refs=['SPEC'])))])


class ReservationOwner(TestCase):
    def test_scoped_decision_remains_provisional(self):
        before=item()
        after=deepcopy(before)
        after['modules'][0]['logic']['HOLD'].update(supply='B',admit='A')
        entry=dict(parent_digest=digest(before),signals=['HOLD'],clauses=reserve.signature(after,['HOLD']),
                   result_digest=digest(after),approval=False)
        after['reservation_log']=[entry]
        with self.assertRaises(ValueError):auth.guard(before,after)
        auth.guard(before,after,authority=auth.OWNER)
        self.assertTrue(auth.summary(after)['experiment_only'])
        self.assertFalse(auth.summary(after)['manufacture'])
        for key in ('reset','supply','admit'):
            another=deepcopy(after)
            another['modules'][0]['logic']['HOLD'][key]='OTHER'
            with self.assertRaises(ValueError):auth.guard(after,another)
        another=deepcopy(after)
        another['settings']['seed']=99
        with self.assertRaises(ValueError):auth.guard(before,another,authority=auth.OWNER)
        auth.guard(after,another)
        with self.assertRaises(ValueError):auth.guard(after,before)

    def test_declared_all_buttons_observed_in_hardware(self):
        x=dict(signal='LEFT',times=[10,11,19,20,21],cancel='STOP',id='LOSS')
        y=dict(x,cancel='GLOBAL')
        plan=dict(independent_stops=['STOP','GLOBAL'],signals=['LEFT'],interrupt=[x,y],
                  recovered=['LOSS'],cases=[dict(matches=True)])
        observe=[dict(t,passed=True,aligned=True,observed=[1,0,0,0,0])for t in (x,y)]
        proof=dict(valid=True,retained=['LOSS'],tests=observe)
        row=dict(state='computed',blocked_by=['criteria','supply_review'],retention_test=proof)
        reserve.validate_trial(plan,row)
        for key in ('lost','new','changed_test','unobserved'):
            with self.assertRaises(ValueError):reserve.validate_trial(plan,dict(row,**{key:['x']}))
        for bad in ([observe[0]],[observe[0]]*2,[observe[0],dict(observe[1],observed=[1,0,0,1,1])]):
            with self.assertRaises(ValueError):
                reserve.validate_trial(plan,dict(row,retention_test=dict(proof,tests=bad)))
        with self.assertRaises(ValueError):
            reserve.validate_trial(dict(plan,signals=['LEFT','UNTESTED']),row)

    def test_mcp_role_has_no_selection_capability(self):
        with self.assertRaises(ValueError):
            reserve.select('NO PROJECT',1,None,2,'X','0'*64,'review','evidence','test',authority='owner')
