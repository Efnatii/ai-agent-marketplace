import unittest
import test_mcp
from engine.panel_service_budgets import calculate,validate


class ServiceBudget(unittest.TestCase):
    def setUp(self):
        cfg=[dict(duty='UNIT',supply='U',limit_ma=2500)]
        service=dict(id='UNIT',tag='PS',title='Supply',refs=['B'],output='MAIN',rating='24 В DC 2,5 А')
        service['class']='converter'
        self.m=dict(settings=dict(synthesis=dict(service_ratings=cfg)),duties=dict(UNIT=service),
                    inputs=dict(U=dict(kind='supply',source='MAIN',domain='DC24')))
        pair=['L','M']
        self.d=dict(supply_map={'U':dict(source='MAIN',domain='DC24',pair=pair,found=True)},network=dict(
           devices=[dict(id='POW',kind='acdc',service='UNIT',output='DC',rating=service['rating'])],
           actions=[dict(start='POW',end='DC',kind='conversion',service='UNIT',output=pair)],
           ports=[dict(kind='secondary',address='DC',conductors=pair,service='UNIT',domain='DC24')]))
        r=dict(live=True,t=2,known_ma=1200,allowance_ma=90,candidate_ma=33,subtotal_ma=1323,
               without_operating=['RADIO'])
        lower=dict(r,t=0,known_ma=0,subtotal_ma=123)
        line=dict(supply='U',records=[lower,r],pair=pair,estimate=r,missing=['RADIO'],candidate_loads=['LIGHT'],interrupted=[])
        self.cases=[dict(field=False),dict(field=True,feeds=[line],key='S',title='S')]

    def test_no_credit_for_unsized_interface_or_repeated_intervals(self):
        proof=calculate(self.m,self.d,self.cases)
        row=proof['rows'][0]
        self.assertEqual((proof['summary']['unknown'],row['limit_w']),(1,60))
        self.assertEqual(len(row['profile']),1)
        self.assertEqual((row['max_observed']['at'],row['max_observed']['remaining_ma']),(2,1177))
        self.assertFalse(row['approval'])
        self.assertFalse(row['pickup_proved'])

    def test_rating_is_a_reading_of_an_existing_service(self):
        self.m['settings']['synthesis']['service_ratings'][0]['limit_ma']=2501
        with self.assertRaises(ValueError):calculate(self.m,self.d,self.cases)
        self.m['settings']['synthesis']['service_ratings'][0]['limit_ma']=2500
        self.d['network']['ports'][0]['conductors']=['M','L']
        with self.assertRaises(ValueError):calculate(self.m,self.d,self.cases)

    def test_converter_tag_and_inrush_limiter_are_different_devices(self):
        self.m['duties']['UNIT']['reference']='Sheet 6'
        self.d['network']['devices'].append(dict(service='UNIT',kind='limiter',label='PS',id='UNIT.LIMIT'))
        row=calculate(self.m,self.d,self.cases)['rows'][0]
        self.assertEqual((row['tag'],row['limiter_tag']),('POW','PS'))
        line=self.m['settings']['synthesis']['service_ratings'][0]
        line.update(converter_tag='PWR-A',tag_reference='Sheet 6')
        labelled=calculate(self.m,self.d,self.cases)['rows'][0]
        self.assertEqual((labelled['tag'],labelled['limiter_device']),('PWR-A','UNIT.LIMIT'))
        self.assertEqual(labelled['profile'],row['profile'])
        self.assertEqual(labelled['pair'],row['pair'])
        for tag,source in (('PS','Sheet 6'),('UNIT.LIMIT','Sheet 6'),('PWR-A','Sheet 7')):
            line.update(converter_tag=tag,tag_reference=source)
            with self.assertRaises(ValueError):calculate(self.m,self.d,self.cases)

    def test_anonymous_or_repeated_source_alias_is_rejected(self):
        first=dict(duty='C',supply='Y',limit_ma=500,converter_tag='SRC')
        with self.assertRaises(ValueError):validate([first])
        first.update(tag_reference='Sheet 5')
        with self.assertRaises(ValueError):validate([first,dict(first,duty='D',supply='Z',converter_tag='src')])

    def test_shared_bus_cannot_claim_the_rating_twice(self):
        self.d['supply_map']['T']=dict(self.d['supply_map']['U'])
        with self.assertRaises(ValueError):calculate(self.m,self.d,self.cases)
        with self.assertRaises(ValueError):validate([dict(duty='S',supply='U',limit_ma=5,source='other')])
