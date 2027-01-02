from unittest import TestCase
import test_mcp
from engine.panel_physical import guard_trunk

class GuardTrunk(TestCase):
    def test_common_and_private(self):
        cfg=dict(passes=['prefix'])
        item=dict(signal='A',supply='feed',branch='SET',origin='L',
                  expected=('&','UP','DN'),parts=[('no','UP'),('nc','DN')])
        rule=dict(role='interlock',supply='feed',refs=['X','Y'])
        feed=dict(found=True,pair=['L','N'])
        key=guard_trunk(cfg,rule,item,feed)
        self.assertTrue(key)
        self.assertEqual(key,guard_trunk(cfg,dict(rule,refs=['Y','X']),dict(item,signal='B'),feed))
        self.assertNotEqual(key,guard_trunk(cfg,rule,item,dict(feed,pair=['L','N2'])))
        self.assertNotEqual(key,guard_trunk(cfg,dict(rule,refs=['X']),item,feed))
        for change in ({'critical':True},{'role':'command'},{'supply':'feed2'},
                       {'target':'x'},{'behavior':'hold'},{'reset':'X'}):
            self.assertIsNone(guard_trunk(cfg,dict(rule,**change),item,feed))
        for signal in ['A','UP']:
            self.assertIsNone(guard_trunk(dict(cfg,separate=[[signal,'B']]),rule,item,feed))
        self.assertIsNone(guard_trunk(cfg,rule,dict(item,parts=[('no','UP')]),feed))
