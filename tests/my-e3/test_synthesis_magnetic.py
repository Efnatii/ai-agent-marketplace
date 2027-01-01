from unittest import TestCase
import test_mcp
from engine.panel_mcb import choice,compare,study


def endpoint(name,sku,amps,curve,**changes):
    q=dict(id=name,label=name,candidate=sku,amps=amps,curve=curve,poles=2,domain='AC240',kind='breaker')
    return dict(q,**changes)


class MagneticSeat(TestCase):
    def test_no_automatic_substitution_of_specified_article(self):
        self.assertIsNone(choice(endpoint('L','wrong',6,'C')))
        self.assertIsNone(choice(endpoint('L','A9F85263',63,'B')))
        self.assertIsNone(choice(endpoint('L',None,6,'C',domain='DC24')))
        c=choice(endpoint('L',None,6,'C'))
        self.assertTrue(c['candidate_only'])
        self.assertEqual({v['article'] for v in c['options']},{'A9F84206','2CDS282001R0064'})

    def test_preserve_distinct_thresholds_and_possible_inversion(self):
        d=choice(endpoint('L','A9F85263',63,'D'))
        self.assertEqual(d['options'][0]['ranges']['60898-1'],[630,882])
        self.assertEqual(d['options'][0]['ranges']['60947-2'],[604.8,907.2])
        p=dict(first='H',last='L',paths=[dict(root='A',profile='single',radial=True)])
        up=dict(label='H',short_a=[500,650],instant_a=[792,968])
        a=compare(p,up,d)
        self.assertEqual(a['overlap_a'],[792,907.2])
        self.assertAlmostEqual(a['probe_a'],849.6)
        self.assertFalse(a['tested_window_a'])
        self.assertFalse(a['approval'])

    def test_solver_keeps_one_choice_for_all_adjacent_pairs_and_no_adoption(self):
        from engine.panel_cascade_search import design
        first=endpoint('SEND','A9F85263',63,'D')
        second=endpoint('OUT','A9F84240',40,'C')
        paths=[dict(profile='bypass',radial=True,root='R'),dict(profile='backup',radial=True,root='S')]
        a=dict(first='T',last='SEND',paths=paths)
        b=dict(first='SEND',last='OUT',paths=paths)
        net=dict(devices=[first,second])
        e=dict(id='T',label='main',errors=[],short_a=[504,616],instant_a=[792,968])
        evidence=study(net,[a,b],dict(plates=[e]))
        proof=design(evidence)
        self.assertEqual([x['result'] for x in proof['attempts']],['unsat','unsat','sat'])
        s=proof['solution']
        self.assertEqual([x['paths'] for x in s['pairs']],[2,2])
        self.assertEqual(s['minimum_a'],45.0)
        self.assertEqual(sorted(x['proposal']['curve']for x in s['changes']),['B','Z'])
        self.assertFalse(proof['applied'])
        self.assertEqual((first['candidate'],second['candidate']),('A9F85263','A9F84240'))
        evidence['unsupported']=[['OUT','UNLISTED']]
        self.assertEqual(design(evidence)['status'],'neighbour_unknown')
        evidence['checks'][1]['radial']=False
        self.assertEqual(design(evidence)['status'],'multi_source')

    def test_bypass_and_crossfeed_can_coincide(self):
        from engine.panel_protection import profiles
        def duty(name,role):return dict(id=name,**{'class':role})
        m=dict(duties={n:duty(n,r)for n,r in [('ONE','entry'),('TWO','entry'),('LINK','tie'),
                                                ('P','ups_in'),('Q','ups_out')]})
        net=dict(ports=[dict(kind=role,service=k,conductors=[k+'.L',k+'.N'])for k,role in
                [('ONE','entry'),('TWO','entry'),('UP','external_return')]],actions=[])
        rows={k:(c,r) for k,c,r in profiles(m,net)}
        cmd,roots=rows['bypass_from_TWO']
        self.assertEqual(roots,['TWO.L'])
        self.assertEqual((cmd['Q_SELECT'],cmd['P_SELECT']),('II','II'))
        self.assertTrue(cmd['TWO_CB'] and cmd['LINK_FAST'] and cmd['LINK_CB'])
        self.assertFalse(cmd['ONE_CB'])

    def test_pair_count_one_per_device_pair(self):
        high=endpoint('H','A9F84240',40,'C')
        load=endpoint('L','2CDS282001R0065',6,'B')
        a=dict(root='A',radial=True,profile='normal')
        p=dict(first='H',last='L',paths=[a,dict(a,root='B')])
        q=study(dict(devices=[high,load]),[p,dict(p,last='Y')],None)
        self.assertEqual(q['unsupported'],[['H','Y']])
        self.assertEqual(len(q['checks']),1)
        self.assertEqual(q['checks'][0]['tested_window_a'],[30,200])
        self.assertFalse(q['checks'][0]['provisional'])
        self.assertFalse(q['approval'])
