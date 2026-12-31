from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
import hashlib

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_ratings import record, attach, supplied, fields_for
from engine.panel_qualification import design
from engine.panel_outcome import evaluate_limits


class RatingChecks(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict('os.environ',{'MY_E3_SOURCES':tmp.name})
        env.start()
        self.addCleanup(env.stop)
        raw=b'Sample card for tests only.\n10 V'
        (Path(tmp.name)/'sample.txt').write_bytes(raw)
        self.sha=hashlib.sha256(raw).hexdigest()
        self.q=dict(id='S',article='sample',source='mock',limits=dict(volts=10,amps=1),require=dict(volts=9))
        self.rec=record(self.q,'limits.volts',7,'observed','reader','line 2','sample.txt',self.sha,'mock review')

    def check_fields(self,q,*receipts):
        parts=fields_for(q,{('S','limits.volts'):receipts})
        return {r['field']:r['review'] for r in parts}

    def test_one_field_does_not_confirm_the_whole_item(self):
        data={'source_ledger':[dict(id='S')],'apparatus_counts':{}}
        r=attach({'card_log':[self.rec]},dict(resources={'S':self.q}),data)
        self.assertEqual(r,dict(observed=1,unreviewed=2))
        self.assertFalse(data['source_ledger'][0]['physical_approval'])
        self.assertEqual(design(dict(card_log=[self.rec])),design({}))

    def test_same_sku_but_new_configuration_and_tampered_receipt(self):
        for q in (dict(self.q,article='alt'),dict(self.q,limits=dict(volts=10,amps=2))):
            self.assertEqual(self.check_fields(q,self.rec)['limits.volts'],'outdated')
        self.assertEqual(self.check_fields(self.q,dict(self.rec,locator='unknown'))['limits.volts'],'outdated')

    def test_card_on_a_project_without_assigned_coils(self):
        from engine.panel_contact_ledger import inspect
        q=dict(self.q,refs=['R'],category='meter')
        m=dict(resources=dict(S=q))
        data=inspect(m,{})
        self.assertEqual(attach({},m,data)['unreviewed'],3)
        self.assertEqual(data['apparatus_counts']['distinct'],0)
        self.assertEqual(inspect({},{}) ,{})

    def test_conflicting_reports_and_wrong_file(self):
        other=record(self.q,'limits.volts',7,'disproved','reader','line 3','sample.txt',self.sha,'conflict')
        self.assertEqual(self.check_fields(self.q,self.rec,other)['limits.volts'],'conflict')
        with self.assertRaises(ValueError):
            record(self.q,'limits.volts',7,'observed','reader','line 2','sample.txt','0'*64,'invalid')

    def test_supplied_flag_cannot_approve_an_article(self):
        supplied({'resources':[self.q]})
        with self.assertRaises(ValueError):supplied({'resources':[dict(self.q,verified=True)]})

    def test_drop_inputs_from_limits_and_read_pickup_from_selected_card(self):
        model=dict(measures={},settings=dict(limits=dict(MAX_BODIES=1,MAX_WIDTH_MM=15,MAX_MAKE_MS=8)))
        data=dict(network=dict(arcs=[],devices=[]),coils=[dict(id='K')],allocation=dict(bodies=2),
                  bodies=[dict(id='K',mm=15,make=9),dict(id='sensor')])
        checks={t['id']:t for t in evaluate_limits(model,data)}
        self.assertTrue(checks['MAX_BODIES']['passed'])
        self.assertTrue(checks['MAX_WIDTH_MM']['passed'])
        self.assertFalse(checks['MAX_MAKE_MS']['passed'])
        data['bodies'][0]['mm']=None
        self.assertIsNone(next(t for t in evaluate_limits(model,data) if t['id']=='MAX_WIDTH_MM')['passed'])
