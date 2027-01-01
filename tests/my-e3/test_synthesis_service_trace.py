from unittest import TestCase
import test_mcp
from engine.panel_service_trace import analyse,transitions


class RegularUse(TestCase):
    def test_output_off_is_a_value_not_a_global_reset(self):
        rule={'OUT':dict(expr='~RUN',role='monitor')}
        orig=dict(modules=[dict(logic=rule)])
        m=dict(logic=rule)
        result=dict(frame_signals=['OUT','RUN'],
            frames=[dict(seq=1,flags='0100',faults=[]),dict(seq=2,flags='0001',faults=[])],
            scenarios=[dict(id='A',duration=50,equivalents=True,observed=True,passed=True,
                trace=[dict(t=0,delta=dict(OUT=1)),dict(t=10,delta=dict(OUT=0,RUN=1))])])
        facts=analyse(orig,m,result)
        self.assertTrue(facts['summary']['trace_complete'])
        self.assertEqual(0,facts['summary']['declared_mentions'])
        self.assertEqual(10,facts['functions'][0]['records'][0]['on_ms'])
        self.assertEqual('10',facts['functions'][0]['records'][0]['bits'])
        result['frames'].pop()
        self.assertFalse(analyse(orig,m,result)['summary']['trace_complete'])

    def test_physical_target_is_not_proof_of_automatic_command(self):
        case=dict(id='example',plant_events=[
            dict(event='environment',t=10,close_manual=['feed']),
            dict(event='command',t=10,role='permit',duty='feed',due=60,to=True),
            dict(event='switch',t=60,role='permit',duty='feed',duration=50,position=True),
            dict(event='command',t=60,role='normal',duty='aux',due=100,to=False)],
            events=[dict(t=60,signal='allow',target='aux',role='normal')])
        manual,auto=transitions(case)
        self.assertEqual((manual['source'],manual['signal'],manual['ms']),('manual',None,50))
        self.assertIs(manual['passed'],True)
        self.assertIs(auto['passed'],None)
        self.assertFalse(auto['hardware_verified'])
