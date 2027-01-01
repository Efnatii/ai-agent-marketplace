"""Coupling may pass while a downstream pole cannot retain a contactor."""
from unittest import TestCase

import test_mcp
from engine.panel_capture import measure,summarize


class SealAfterTimer(TestCase):
    def sample(self,width,reset=False,cutoff=None):
        rows=[[0,0,1,0,0,0],[1,0,1,1,0,1]]
        ideal=[[1,1]]
        if cutoff is None or cutoff>=width+1:
            rows.append([1+width,0,1,0,int(reset),0])
            if reset:ideal.append([1+width,0])
        return measure(rows,ideal,7,9,cutoff if cutoff is not None else 40)

    def test_positive_timer_margin_may_be_too_short(self):
        lost=self.sample(1.75)
        self.assertEqual(lost['state'],'lost')
        self.assertFalse(lost['complete'])
        self.assertEqual(lost['windows'][0]['margin_ms'],-5.25)
        self.assertEqual(lost['first'],[])
        self.assertEqual(self.sample(12)['first'],[[8,1]])

    def test_separate_interruption_from_loss(self):
        self.assertEqual(self.sample(4,reset=True)['state'],'cancelled')
        self.assertEqual(self.sample(10,cutoff=5)['state'],'horizon')
        self.assertEqual(self.sample(7)['state'],'race')
        self.assertEqual(measure([],[],7,8,50)['state'],'inactive')
        self.assertEqual(measure([],[],None,8,12)['state'],'unknown')

    def test_summary_cites_the_exact_case(self):
        events=[]
        for name,value in [('A',self.sample(8)),('B',self.sample(6)),('C',self.sample(2))]:
            value.update(sink='RUN',part='K',article='DPDT',make_ms=7)
            events.append(dict(case=name,capture=[value],event=dict(matched=True)))
        summary=summarize([dict(source='PULSE',sink='DELAY',trials=[
            dict(samples=events,basis='separate_edges',reserve_ms=2)])])
        self.assertEqual(summary['failures'],2)
        self.assertEqual(summary['groups'][0]['case'],'C')
        self.assertEqual(summary['groups'][0]['coherent'],3)
        self.assertFalse(summary['approval'])
