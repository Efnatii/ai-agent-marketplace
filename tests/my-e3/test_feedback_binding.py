from unittest import TestCase
import test_mcp
from engine.panel_group_contacts import refine
from engine.panel_service_poles import resolve,observe
from engine.panel_timer_isolation import signal_contact


class Feedback(TestCase):
    def test_complementary_branches_and_occupation(self):
        card=dict(mirror=[['21','22']],no=[['13','14']],article='aux')
        members=[dict(id='left'),dict(id='right')]
        rows=[dict(id='permit',left='isolated',right='start',rail='R',kind='no',consumers=['START']),
              dict(id='moving',left='a',right='b',rail='S',kind='nc',consumers=['LAMP'])]
        ports={r['id']:(r['left'],r['right'],r['kind'],r['rail']) for r in rows}
        plan=dict(signal='OPEN',members=members,card=card,legs=rows,wiring=refine(card,members,rows),
            evidence=[dict(key='pick',rows=[dict(t=i,positions=dict(left=a,right=b),indication=not(a or b))
                for i,(a,b) in enumerate([(False,False),(True,False),(False,True),(True,True)])])])
        occupied=set()
        edges=resolve(plan,ports,occupied)
        self.assertEqual(len(edges),4)
        self.assertTrue(all(x['passed'] for x in observe(plan,edges)))
        with self.assertRaises(ValueError):resolve(plan,ports,occupied)
        plan['wiring'][0]['wires'][1]['left']='isolated'
        with self.assertRaises(ValueError):resolve(plan,ports,set())

    def test_operator_rating_belongs_to_the_contact_not_the_head(self):
        book={'MODULE':dict(test_points_v_ma=[[5,1],[17,5]],source='test')}
        signal=dict(approx_v=14,approx_ma=12)
        op=dict(owner='S',slots=[dict(article='MODULE',pins=['13',None,'14'],number=1)])
        data=dict(operator_assemblies=[op])
        w=dict(owner='S',pins=['13','14'],group_no=1)
        body=dict(article='HEAD',category='button')
        self.assertEqual(signal_contact(data,signal,w,body,book)['status'],'reference')
        w['pins']=['13','22']
        self.assertEqual(signal_contact(data,signal,w,body,book)['status'],'unknown')
