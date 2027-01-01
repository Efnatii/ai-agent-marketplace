from unittest import TestCase

import test_mcp
from engine.panel_sensing import table, _bind, signatures


class SensingBranches(TestCase):
    def test_vote_cases_are_input_patterns_not_occurrences(self):
        for kind,bad,denied,count in [('all',3,1,48),('single',7,1,16),('pair',0,1,32),('two_of_three',0,0,48)]:
            p=table(kind,3)
            self.assertTrue(p['nominal'])
            self.assertFalse(p['approved'])
            self.assertEqual((bad,denied,count),(p['false_admits'],p['unavailable'],p['tested']))
            for r in p['experiments']:
                row=p['truth'][r['row']]
                self.assertEqual(all(row['inputs']),bool(row['output']))
                self.assertEqual(r['result']=='unchanged',row['output']==r['output'])

    def test_ports_are_isolated_and_allocated_once(self):
        poles=[dict(common='11',no='14'),dict(common='21',no='24')]
        rows=[dict(kind='no',source=t,targets=['R1']) for t in ('A','B')]
        wired,error=_bind('pair',[poles,poles],rows)
        self.assertFalse(error)
        self.assertEqual([x['source']for x in wired],['A','B'])
        self.assertEqual([[e['poles'][0] for e in w['edges']]for w in wired],[['11','11'],['21','21']])
        self.assertEqual(_bind('two_of_three',[poles]*3,rows)[1],'poles')
        self.assertEqual(_bind('pair',[poles[:1]*2,poles],rows)[1],'terminal_alias')
        self.assertEqual(_bind('pair',[[dict(common='14',no='14')],poles],rows[:1])[1],'terminal_alias')
        self.assertEqual(_bind('single',[poles],[dict(rows[0],kind='nc')])[1],'polarity')
        self.assertEqual(_bind('single',[poles],[dict(rows[0],targets=[])])[1],'destination')

    def test_equal_failures_on_different_devices_share_trace_not_credit(self):
        def event(part,t=320,case='START'):
            return dict(part=part,signal=part+'_SRC',affected=['CMD','LOCK'],case=case,at_ms=200,
                        all_losses=[dict(expr='CMD',t=t,baseline_passed=True,state={'CMD':False})],
                        first={'t':225,'changes':{'CMD':[1,0]}},complete_log=True,lost=1,
                        selection=dict(before=1,after=0))
        a,b,c,d=signatures([event('P'),event('R'),event('R',321),event('Z',case='RESET')])
        self.assertEqual(a['effect'],b['effect'])
        self.assertNotEqual(a['owner'],b['owner'])
        self.assertNotEqual(a['effect'],c['effect'])
        self.assertNotEqual(a['effect'],d['effect'])
        self.assertEqual(a['losses'][0]['t'],320)
        self.assertEqual(a['first_ms'],225)
        self.assertIsNone(signatures([dict(event('P'),complete_log=False)])[0]['effect'])
