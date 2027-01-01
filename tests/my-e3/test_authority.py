"""One source authority, including paths other than the normal proposal tool."""
from copy import deepcopy
import unittest
import test_mcp
import test_integrated
from engine import panel_authority as auth


class Policy(unittest.TestCase):
    def test_asymmetric_bounds_preserve_direction(self):
        basis = dict(limits=dict(MAX_BODIES=15, BUSBAR_A=200, HZ=50), rail_ma={'X':800},
                     catalog=['A','B'], separate=[['L','R']], margin=15, roles={'alarm':['C','D']})
        auth.pin_policy(basis, dict(basis, limits=dict(MAX_BODIES=14, BUSBAR_A=250, HZ=50),
                                    catalog=['B'], separate=[['R','L','X']], margin=16))
        for key, value in [('limits', {}), ('roles', {}), ('catalog', []), ('margin', 14),
                           ('separate', []), ('rail_ma', {'X':801}), ('catalog', ['A','B','Z'])]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    auth.pin_policy(basis, dict(basis, **{key:value}))
        for key,value in [('HZ',49),('BUSBAR_A',180),('MAX_BODIES',16)]:
            with self.assertRaises(ValueError):
                auth.pin_policy(basis, dict(basis, limits=dict(basis['limits'], **{key:value})))

    def test_no_self_approval_no_erasure(self):
        old = dict(profile=auth.PROFILE, kind='assembly', registry=test_integrated.p0(),
                   modules=test_integrated.blocks(), settings={}, contracts=[dict(id='X',use='condition')])
        def mutations(obj):
            return (obj['registry']['criteria'][0], obj['modules'][3]['scenarios'][0]['expect'][0],
                    obj['modules'][3]['properties'][0], obj['contracts'][0])
        for i in range(4):
            candidate=deepcopy(old)
            mutations(candidate)[i].clear()
            with self.assertRaises(ValueError):
                auth.guard(old,candidate)
        for key in ('decisions','card_log','review_log','witness_log'):
            with self.assertRaises(ValueError):
                auth.guard(old,dict(old, **{key:[dict(state='accepted')]}),authority='OWNER')
        diagnostic=deepcopy(old)
        diagnostic['contracts'].append(dict(id='Y',use='observation'))
        auth.guard(old,diagnostic)
        self.assertEqual(auth.signatures(old)['requirements'],auth.signatures(diagnostic)['requirements'])


class SeparateOwner(test_mcp.LocalCase):
    def test_trial_library_is_explicit_and_never_approved(self):
        from engine import panel, panel_project as projects, panel_examples
        d=panel_examples.read('staircase')
        d['compose']['settings']['relay_series']=['finder55']
        panel.register('T',**d['register'])
        projects.compose('T',1,'Formal',panel.state('T')[-1],**d['compose'])
        _,tag,old,_,impact=panel.state('T')
        args=['T',2,impact,tag['fingerprint'],'operator','authorization','trial',['finder48','finder39']]
        with self.assertRaises(ValueError):
            auth.admit(*args)
        edited=deepcopy(old)
        edited['settings']['relay_series'].append('finder48')
        with self.assertRaises(ValueError):
            auth.guard(old,edited)
        auth.admit(*args,authority=auth.OWNER)
        status=auth.describe('T',base_revision=2)
        self.assertEqual(set(status['changed']),{'constraints','reviews'})
        self.assertTrue(status['authority']['experiment_only'])
        self.assertFalse(status['authority']['approval'])
        _,_,curr,_,impact=panel.state('T')
        with self.assertRaises(ValueError):
            auth.guard(curr,old)
        with self.assertRaises(ValueError):
            auth.freeze('T',3,impact,status['authority']['basis_digest'],'test','evidence','test',authority=auth.OWNER)

    def test_owner_anchor_is_not_device_acceptance(self):
        from engine import panel, panel_project as projects, panel_examples
        d=panel_examples.read('reverser')
        panel.register('A',**d['register'])
        projects.compose('A',1,'Formal',panel.state('A')[-1],**d['compose'])
        status=auth.describe('A')['authority']
        self.assertEqual(status['mode'],'experiment')
        args=['A',2,panel.state('A')[-1],status['basis_digest'],'test operator','test input','example']
        with self.assertRaises(ValueError):
            auth.freeze(*args)
        with self.assertRaises(ValueError):
            auth.freeze(*args[:3],'1'*64,*args[4:],authority=auth.OWNER)
        auth.freeze(*args,authority=auth.OWNER)
        status=auth.describe('A')['authority']
        self.assertEqual(status['mode'],'baseline')
        self.assertFalse(status['approval'])
        old=panel.state('A')[2]
        sample=deepcopy(old)
        sample['modules'][0]['resources'][0]['limits']['make_ms']+=1
        self.assertEqual(auth.summary(sample)['library_changed'],['equipment'])
        self.assertEqual(auth.summary(sample)['mode'],'experiment')
        sample['baseline_log'][0]['planes']=auth.basis(sample)
        with self.assertRaises(ValueError):
            auth.guard(old,sample)
        self.assertEqual(panel.state('A')[1]['revision'],3)


class Protocol(test_mcp.Protocol):
    test_mcp_guardrails_and_reoptimize=None
    test_background_finishes_without_any_more_messages=None
    test_background_search_and_timed_replay=None
    change=test_integrated.Integrated.change

    def test_same_guard_for_all_entrypoints(self):
        self.setup_check()
        self.project('panel_register',**test_integrated.p0())
        mods=test_integrated.blocks()
        rule=mods[3]['logic']['ALARM']
        mods[3]['logic']['COPY']=dict(rule,title='Повтор')
        self.change('panel_compose',modules=mods,settings=dict(separate=[['COPY','ALARM']],
                    limits=dict(MAX_WIDTH_MM=250),catalog=['A','B']))
        self.change('panel_propose',settings=dict(separate=[]),err=True)
        self.change('panel_compose',modules=[],settings=dict(limits={}),err=True)
        self.change('panel_explore',options=[dict(id='LOSE',title='Bad',settings=dict(catalog=[]))],err=True)
        self.change('panel_propose',settings=dict(limits=dict(MAX_WIDTH_MM=251)),preview=True,err=True)
        self.change('panel_propose',logic={'ALARM':dict(expr='LOW',refs=['SENSE'],required='LOW')},err=True)
        self.assertEqual(self.project('inspect')['revision'],2)
        self.change('panel_propose',settings=dict(seed=42))
        diff=self.project('panel_authority',base_revision=2)
        self.assertEqual(diff['revision'],3)
        self.assertIn('search',diff['changed'])
        self.assertTrue(set(diff['changed']) <= {'reviews','search'})
        self.assertFalse(diff['release'])
        self.assertIn('connections',diff['generated_only'])
        self.project('panel_authority',owner='actor',err=True)
