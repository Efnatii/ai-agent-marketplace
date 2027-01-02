"""Regression cases for the project-level progress ledger."""
import unittest
import test_mcp
import test_integrated as fx
from engine.panel_compare import operation
from engine.panel_trial_guard import receipt, gate, stalled, parts


class History(unittest.TestCase):
    def point(self, seed, width=15):
        return dict(build=seed, **receipt(dict(modules=fx.blocks(), settings=dict(seed=seed)),
                    dict(allocation=dict(known_mm=width, repeaters=3, groups=4))))

    def test_reopen_is_not_another_attempt(self):
        r=self.point(1)
        self.assertFalse(stalled([r, dict(r, build=2, variant='RENAMED')], r['family'], 'goal.width'))
        newer=self.point(3,14)
        self.assertFalse(stalled([r,newer], r['family'], 'goal.width'))
        self.assertEqual(len(stalled([r,newer,self.point(4,14)],r['family'],'goal.width')),2)

    def test_distinguish_policy_from_changed_principle(self):
        old=[self.point(1), self.point(2)]
        t=dict(modules=fx.blocks(), settings=dict(seed=9,budget=28))
        self.assertEqual(gate(old,t,'goal.count')['reason'],'two_failures')
        t['modules']=fx.blocks(19)
        self.assertFalse(gate(old,t,'goal.count')['blocked'])
        self.assertEqual(gate(old,t,'goal.price')['reason'],'missing_target')

    def test_timed_gap_cannot_disappear_from_search(self):
        item=dict(id='PROP',given='ON',must='ACTIVE',refs=['R'],
                  reference=dict(status='met',spans=[]),
                  actual=dict(status='mismatch',spans=[
                      dict(duration=4,unmet=['ACTIVE'],period='a',from_ms=8,until=12)]))
        result=dict(results=dict(service_implications=dict(rows=[item])))
        ok,fail,pending=operation(result)
        self.assertIn('nominal.reference.PROP',ok)
        name='nominal.actual.PROP'
        self.assertEqual(fail[name]['signals'],['ACTIVE'])
        item['actual']=dict(status='absent',spans=[])
        self.assertIn(name,operation(result)[2])
        self.assertNotIn(name,operation(result)[0])
        item['actual']=dict(status='met',spans=[])
        result['results']['service_implications']['conflicts']=dict(actual=[
            dict(signal='ACTIVE',one=['PROP'],zero=['CUT'])])
        self.assertEqual(operation(result)[1][name]['category'],'conflict')

    def test_alternating_scores_do_not_reset_history(self):
        rows=[self.point(i,n) for i,n in enumerate([14,15,14],1)]
        self.assertTrue(stalled(rows,rows[0]['family'],'goal.width'))
        rows.append(self.point(4,13))
        self.assertFalse(stalled(rows,rows[0]['family'],'goal.width'))

    def test_reuse_needs_a_current_signed_result(self):
        first=self.point(1)
        trial=dict(self.point(2),variant='OLD',cached=False)
        request=dict(modules=fx.blocks(),settings=dict(seed=2))
        self.assertEqual(gate([first,trial],request,'goal.width',allow_reuse=True)['reason'],'identical')
        result=gate([first,dict(trial,cached=True)],request,'goal.width',allow_reuse=True)
        self.assertTrue(result['reuse'])
        self.assertEqual((result['existing'],result['variant']),(2,'OLD'))

    def test_other_module_does_not_reset_an_unresolved_signal(self):
        target='nominal.actual.CHECK'
        data=dict(retry_options=[dict(target=target,direct=['ALARM'])],
            service_implications=dict(rows=[dict(id='CHECK',given='LOW',must='ALARM',refs=['SENSE'],
              reference=dict(status='met',spans=[]),
              actual=dict(status='mismatch',spans=[dict(duration=4,unmet=['ALARM'])]))]))
        rows=[dict(build=i,**receipt(dict(modules=fx.blocks(),settings=dict(seed=i)),data))for i in (1,2)]
        different=dict(modules=fx.blocks()+[dict(inputs={'EXTRA':dict(kind='binary')})],settings=dict(seed=3))
        self.assertIn('logic.ALARM',parts(different)[0])
        self.assertEqual(gate(rows,different,target)['reason'],'two_failures')
        different['modules']=fx.blocks(19)
        self.assertFalse(gate(rows,different,target)['blocked'])


class Interface(test_mcp.Protocol):
    test_mcp_guardrails_and_reoptimize=None
    test_background_finishes_without_any_more_messages=None
    test_background_search_and_timed_replay=None
    change=fx.Integrated.change

    def test_three_entry_points_require_a_goal_with_failures(self):
        self.setup_check()
        self.project('panel_register',**fx.p0())
        self.change('panel_compose',modules=fx.blocks(22))
        old=self.project('compile')
        trial=dict(id='ONE',title='Sweep',settings=dict(seed=2))
        for cmd,options in (
            ('panel_explore',dict(options=[trial])),
            ('panel_propose',dict(settings=trial['settings'])),
            ('optimize',dict(settings=trial['settings']))):
            report=self.change(cmd,**options)
            self.assertTrue(report['blocked'],report)
            self.assertEqual(report['reason'],'target_required')
            self.assertIn('properties.DEADLINE',report['targets'])
        self.assertEqual(self.project('inspect')['revision'],old['revision'])
        fixed=self.change('panel_propose',target='properties.DEADLINE',
                          logic=dict(ALARM=dict(expr='LOW',refs=['SENSE'],delay_ms=20)))
        self.assertEqual(fixed['revision'],old['revision']+1)
        self.assertTrue(self.project('compile')['summary']['passed'])
