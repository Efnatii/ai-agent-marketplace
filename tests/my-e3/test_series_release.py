from unittest import TestCase
import test_mcp
from engine.panel_series_release import prepare,candidates,prove


def data():
    return dict(inputs={'P':dict(kind='supply',domain='DC24'),
        'X':dict(kind='external',contact_form=dict(counts=dict(nc=1),sense='released')),
        'Y':dict(kind='button',contact_form=dict(counts=dict(nc=2),sense='released'))},
        logic={'STOP':dict(title='Останов',role='trip',domain='DC24',critical=True,
                           expr='~P | ~Y | ~X',refs=['R']),
               'A':dict(expr='STOP'),'B':dict(expr='~STOP')})


class SeriesRelease(TestCase):
    def test_loss_is_trip_and_receivers_keep_polarity(self):
        m=data()
        owner={'logic.STOP':['S']}
        modules={'S':{'functions':['STOP']}}
        rows=prepare(m,modules,owner,dict(separate=[['A','B']]))
        self.assertEqual(len(rows),1)
        item=rows[0]
        key=item['permission']
        self.assertEqual(item['proof']['levels'],8)
        self.assertTrue(item['proof']['equal'])
        self.assertFalse(item['proof']['time_proven'])
        self.assertEqual(item['source'],'P')
        self.assertEqual(item['rule']['expr'],'X & Y')
        self.assertEqual(m['logic']['STOP']['expr'],'~'+key)
        self.assertEqual(m['logic']['A']['expr'],'STOP')
        self.assertEqual(m['logic']['B']['expr'],'~STOP')
        self.assertIn(key,modules['S']['functions'])
        self.assertTrue(m['logic'][key]['critical'])

    def test_no_partial_or_separate_rewrite(self):
        self.assertFalse(list(candidates(data(),dict(separate=[['X','Y']]))))
        for ex in ('~X | ~Y','~X | Y | ~P','~P & (~X | ~Y)'):
            m=data()
            m['logic']['STOP']['expr']=ex
            self.assertFalse(list(candidates(m,{})))
        m=data()
        m['logic']['B']['expr']='X | STOP'
        self.assertFalse(list(candidates(m,{})))
        m=data()
        m['inputs']['X']['contact_form']['sense']='actuated'
        self.assertFalse(list(candidates(m,{})))
        m=data()
        m['inputs']['X']['contact_policy']='closed_repeater'
        self.assertFalse(list(candidates(m,{})))
        self.assertFalse(prove('STOP',m['logic']['STOP'],'P',['X'])['equal'])

    def test_independent_original_and_removed_contact(self):
        from engine.panel_control import body,parse,exhaustive,optimize
        m=data()
        m['logic']['STOP']['intent']='~(P & Y & X)'
        owner={'logic.STOP':['S']}
        mod={'S':{'functions':['STOP']}}
        q=prepare(m,mod,owner,{})[0]
        self.assertEqual(q['after']['intent'],q['before']['intent'])
        key=q['permission']
        relation=(key,body(key,q['rule']))
        original=parse(q['before']['intent'])
        cfg=dict(passes=['factor'],budget=3,objectives=['count'],seed=2)
        bad=(key,parse('P & Y'))
        self.assertTrue(optimize('STOP',q['after'],cfg,relation)[2])
        self.assertFalse(optimize('STOP',q['after'],cfg,bad)[2])
        arm=[dict(left='L',right='Z',drive=key,kind='nc')]
        self.assertEqual(exhaustive('STOP','set',arm,'L','Z',original,relation)['failed'],0)
        self.assertEqual(exhaustive('STOP','set',arm,'L','Z',original,bad)['failed'],1)
        m=data()
        m['logic']['STOP']['intent']='~P & (~X | ~Y)'
        self.assertFalse(list(candidates(m,{})))
