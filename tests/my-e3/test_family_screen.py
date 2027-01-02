from unittest import TestCase
from unittest.mock import patch
import test_mcp
from engine.panel_authority import pin_policy
from engine.panel_family_screen import check_probe,compare_only,estimate_scope
from engine.panel_contact_facts import contact_catalog
from engine.panel_choices import capacity,reasons
from engine.panel_campaign import prepare


class SeriesComparison(TestCase):
    def test_new_group_roles_and_voltage(self):
        card,=contact_catalog(['finder7s'])
        self.assertEqual(capacity(card),(0,4,2,6))
        self.assertEqual(card['coil'],['A1','A2'])
        self.assertNotIn('voltage',reasons(card,220,(),{},None))
        self.assertIn('voltage',reasons(card,24,(),{},None))
        self.assertIn('make_ms',reasons(card,220,(),{},10))
        self.assertIn('catalog',reasons(card,240,(),{'catalog':['old']},None))
        self.assertIn('range',reasons(card,220,(),{'margin':15},None))

    def test_screen_is_never_an_owner_admission_or_setting(self):
        probe=dict(family='finder7s',source='absent')
        check_probe(probe)
        with self.assertRaises(ValueError):check_probe(dict(probe,approved=True))
        with self.assertRaises(ValueError):pin_policy({},dict(synthesis=dict(probe_series=probe)))
        with self.assertRaises(ValueError):compare_only({'settings':{}},probe)
        with self.assertRaises(ValueError):
            prepare({},dict(id='V',title='V',probe_series=probe,settings=dict(budget=4)))

    def test_preview_keeps_source_catalogue(self):
        probe=dict(family='finder7s',source='receipt')
        base={'settings':dict(relay_series=['finder55'],synthesis=dict(joint=dict(mount='SPACE'))),
              'regime_log':[{}],'catalog_studies':[dict(fingerprint='receipt',requested=['finder55'],
              experiment_only=True,approval=False,evidence='Trial only',owner='Engineer')]}
        bound=estimate_scope(base,probe)
        self.assertFalse(bound['selectable'] or bound['approved'])
        for invalid in [[],base['catalog_studies']*2,*(
                [dict(base['catalog_studies'][0],**change)] for change in (
                dict(approval=True),dict(experiment_only=False),dict(fingerprint='old'),
                dict(owner=None),dict(requested=['finder7s']),dict(evidence='')))]:
            with self.assertRaises(ValueError):
                compare_only(dict(base,catalog_studies=invalid),probe)
        with patch('engine.panel_rules.join'):
            result=compare_only(base,probe)
        self.assertEqual(base['settings']['relay_series'],result['settings']['relay_series'])
        self.assertNotIn('probe_series',base['settings']['synthesis'])
        self.assertEqual(result['settings']['synthesis']['probe_series'],probe)
