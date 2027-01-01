from unittest import TestCase

import test_mcp
from engine.panel_implication import analyse


def measure(logic,links):
    model=dict(inputs={'ON':dict(sensing='A',observe='closed'),'OFF':dict(sensing='A',observe='open'),
                       'M':{},'READY':{},'ALLOW':{}},logic=logic,order=list(logic))
    rows=[dict(source=s,sink=t,status='history' if logic[t].get('behavior')else 'coupled',
               demonstrated=False) for s,t in links]
    out=analyse(model,rows)
    return out,rows


class Uses(TestCase):
    def test_mask_is_about_one_consumer(self):
        outcome,rows=measure(dict(GAP=dict(expr='~ON & OFF'),STOP=dict(expr='~ON | GAP'),
                                  LOCK=dict(expr='GAP & READY')),[('GAP','STOP'),('GAP','LOCK')])
        self.assertEqual(outcome['classes'],{'masked':1,'joint':1})
        self.assertEqual(rows[0]['influence']['masked'],[0])
        self.assertFalse(any(x['demonstrated'] for x in rows))
        self.assertEqual(rows[1]['influence']['unrestricted'],['sat','sat'])

    def test_position_mask_has_distinct_fault_model(self):
        _,rows=measure(dict(BAD=dict(expr='ON & OFF')),[('OFF','BAD')])
        r=rows[0]['influence']
        self.assertEqual((r['kind'],r['masked'],r['when_coherent']),('position_masked',[],[0]))

    def test_retained_cell_edge_and_clear_are_observable(self):
        _,rows=measure(dict(T=dict(expr='ON',behavior='hold',reset='M',
                                   required='~ON',supply='ALLOW')),
                           [('ON','T'),('M','T'),('ALLOW','T')])
        for r in rows:
            self.assertEqual(r['influence']['kind'],'history')
            self.assertEqual(r['influence']['controls'],['request','reset','power','front'])
