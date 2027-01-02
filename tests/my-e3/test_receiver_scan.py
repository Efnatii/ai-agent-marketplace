"""Regression checks at an actual endpoint, including the zero state."""
from unittest import TestCase
import test_mcp
from engine.panel_service_endpoints import ReceiverScan


def recorder():
    data=dict(frame_signals=['V','S','ACK','UNUSED'],
        supply_map={'V':{'pair':['+','-']}},
        power_components=[dict(kind='load',signal='S',id='L',supply='V')],
        service_pairs={'rows':[dict(id='R',signal='ACK',source='a',end='b',isolated=True)]},
        circuits=[dict(signal='S',source='+',request='x',back='-',supply='V'),
                  dict(signal='ACK',source='a',request='b',supply='DRY'),
                  dict(signal='UNUSED',source='i',request='o',supply='DRY')])
    return ReceiverScan(data)


class ReceiverTests(TestCase):
    def test_either_state_and_unknown_address(self):
        rec=recorder()
        net={k:k for k in '+-xabio'}
        rec.observe('a',0,2,{},net,{})
        net.update(x='+',b='a')
        rec.observe('a',2,4,dict(S=1,V=1,ACK=1),net,{'+':{'+'}})
        state=rec.finish()
        self.assertEqual(state['summary']['matched'],2)
        self.assertEqual(state['summary']['both'],2)
        self.assertEqual(state['summary']['missing'],1)
        self.assertEqual(state['summary']['comparisons'],6)

    def test_supply_without_path_and_path_without_supply(self):
        rec=recorder()
        net={k:k for k in '+-xabio'}
        rec.observe('a',0,2,dict(S=1,V=1),net,{'+':{'+'}})
        net.update(x='+')
        rec.observe('a',2,4,dict(S=1),net,{})
        self.assertEqual(rec.finish()['summary']['different'],2)

    def test_foreign_and_dry_backfeed_are_not_accepted(self):
        rec=recorder()
        net={k:k for k in '+-xabio'}
        net.update(x='+',b='+')
        rec.observe('a',0,2,dict(S=1,V=1),net,{'+':{'+','other'}})
        self.assertEqual(rec.finish()['summary']['ambiguous'],2)
