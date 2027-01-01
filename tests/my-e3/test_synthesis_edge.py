from unittest import TestCase
from itertools import product
import test_mcp
from test_synthesis_search import subject
from engine.panel_rules import join
from engine.panel_power import power
from engine.panel_physical import lower
from engine.panel_control import closed,traverses


def sample(*,critical=False,extra=5):
    doc=subject()
    section=doc['modules'][1]
    logic=section['logic']
    logic['ACTION']=dict(logic['UNLIKE'],title='Press once',expr='LOW',role='command',
                         behavior='hold',admit='HIGH',reset='~AUX_DC',critical=critical)
    for i in range(extra):
        logic['LIT'+str(i)]=dict(logic['UNLIKE'],title='Presence',expr='LOW')
    doc['settings']['passes']=['direct','prefix']
    doc['settings']['controls']=dict(LOW=dict(family='3SU1',action='pressed_high',refs=['TASK'],
                                               service='ordinary',color='green'))
    m=join(doc)
    out=lower(m,power(m,banks=[]),None)
    return next(t for t in out['circuits'] if t['signal']=='ACTION'),out


class Projection(TestCase):
    def test_upstream_edge_does_not_follow_the_permissive(self):
        row,pack=sample()
        common=row['branches']['TRIGGER'][0]
        self.assertIn(common,row['branches']['SET'])
        self.assertNotIn(common,row['branches']['RESET'])
        self.assertEqual(len(row['points']),len(set(row['points'])))
        self.assertTrue(all(c['passed'] for c in pack['wire_proof']))
        contacts=[c for c in pack['wire_contacts'] if c['id']in row['points']]
        self.assertEqual(sum(c['drive']=='LOW'for c in contacts),1)
        for key,gate,on in product((False,True),repeat=3):
            current=dict(LOW=key,HIGH=gate,AUX_DC=on)
            links=closed(contacts,current)
            self.assertEqual(traverses(links,row['source'],row['trigger']),key)
            self.assertEqual(traverses(links,row['source'],row['request']),key and gate and on)

    def test_keep_separate_if_required_or_capacity_suffices(self):
        self.assertNotIn('edge_tap',sample(critical=True)[0])
        self.assertNotIn('edge_tap',sample(extra=0)[0])
