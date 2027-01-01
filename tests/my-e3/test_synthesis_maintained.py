from unittest import TestCase
import test_mcp
from engine.panel_selectors import bind,audit,declare


def pair():
    def port(n,p):
        return dict(kind='selector',state='model',domain='DRY',refs=['R'],
                    selector=dict(position=p,other=n))
    return dict(inputs=dict(LOW=port('HIGH','normal'),HIGH=port('LOW','turned')))


CONFIG=dict(synthesis=dict(technology=['integral','distribution']))


class MaintainedSwitch(TestCase):
    def test_one_head_four_factory_marks(self):
        pins,units=bind(pair(),CONFIG)
        self.assertEqual(len(units),1)
        self.assertEqual(pins['LOW'][0],pins['HIGH'][0])
        self.assertEqual(pins['LOW'][2]['kind'],'nc')
        self.assertEqual(pins['HIGH'][2]['kind'],'no')
        self.assertEqual(['1','2'],pins['LOW'][2]['pins'])
        self.assertEqual(['3','4'],pins['HIGH'][2]['pins'])

    def test_do_not_deduce_the_other_contact_or_hide_invalid_states(self):
        _,units=bind(pair(),CONFIG)
        trace=[dict(t=i,delta=dict(LOW=a,HIGH=b))for i,(a,b) in enumerate([(0,0),(1,0),(1,1),(0,1)])]
        result=audit(dict(selector_units=units,scenarios=[dict(id='case',trace=trace,passed=False)]))
        self.assertEqual(set(result[0]['states']),{'normal','turned','neither','both'})
        self.assertFalse(result[0]['connected'])
        self.assertFalse(result[0]['examples']['both']['passed'])

    def test_only_requested_group_do_not_generate_a_return_indication(self):
        for pose,contact,physical in [('normal','LOW','nc'),('turned','HIGH','no')]:
            m=pair()
            q=m['inputs'][contact]
            m['inputs']={contact:q}
            q['selector']['other']=None
            ports,units=bind(m,CONFIG)
            self.assertEqual(list(ports),[contact])
            self.assertEqual(len(units[0]['unwired']),1)
            trace=[dict(t=i,delta={contact:i}) for i in (0,1)]
            wire=dict(operator=units[0]['id'],drive=contact,kind='no',supply='P',mechanical=physical,
                      released_input=physical=='nc',pins=ports[contact][2]['pins'])
            args=dict(selector_units=units,scenarios=[dict(id='test',trace=trace,passed=True)],wire_contacts=[wire])
            result=audit(args)[0]
            self.assertTrue(result['connected'])
            self.assertEqual(result['states'],{'open':1,'closed':1})
            wire['pins']=units[0]['unwired'][0]['pins']
            self.assertFalse(audit(args)[0]['connected'])

    def test_single_group_cannot_split_existing_pair(self):
        m=pair()
        m['inputs']['LOW']['selector']['other']=None
        with self.assertRaises(ValueError):bind(m,CONFIG)

    def test_neither_pins_nor_a_verified_device_are_experiment_inputs(self):
        for key,value in [('refs',['other']),('pins',['X','Y'])]:
            cfg=dict(refs=['R'],selector=pair()['inputs']['LOW']['selector'])
            cfg[key]=value
            with self.assertRaises(ValueError):declare(dict(modules=[pair()]),'LOW',cfg)
        for k,v in [('state','verified'),('contact_resource','OLD'),('kind','external'),
                    ('selector',dict(other='HIGH',position='turned'))]:
            m=pair()
            m['inputs']['LOW'][k]=v
            with self.assertRaises(ValueError):bind(m,CONFIG)
