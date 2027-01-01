"""One unchanged stdio server with distinct, unprivileged formal projects."""
import test_mcp
import test_integrated
from engine.panel_examples import CASES


class Boards(test_mcp.Protocol):
    test_mcp_guardrails_and_reoptimize = None
    test_background_finishes_without_any_more_messages = None
    test_background_search_and_timed_replay = None
    change = test_integrated.Integrated.change

    def test_examples_are_regular_inputs(self):
        self.setup_check()
        for case in CASES:
            with self.subTest(case=case):
                self.name='Example '+case
                data=self.tool('example',case=case)
                self.project('panel_register',**data['register'])
                self.change('panel_compose',**data['compose'])
                early=self.project('panel_preflight',scope='all')
                self.assertFalse(early['blocked'],str(early)[-1400:])
                build=self.project('compile')
                s=build['summary']
                self.assertTrue(s['passed'])
                self.assertEqual(s['invalid_scenarios'],0)
                self.assertFalse(s['manufacturing'])
                again=self.project('verify')
                self.assertTrue(again['replay'] and again['passed'],again['stage_diff'])

    def test_failure_is_observed(self):
        self.setup_check()
        data=self.tool('example',case='reverser')
        data['compose']['modules'][1]['scenarios'][0]['expect'][1]['expr']='ON_R'
        self.project('panel_register',**data['register'])
        self.change('panel_compose',**data['compose'])
        s=self.project('compile')['summary']
        self.assertFalse(s['passed'])
        self.assertEqual(s['invalid_scenarios'],1)
