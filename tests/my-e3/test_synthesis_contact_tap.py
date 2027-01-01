from unittest import TestCase

import test_mcp
from engine import panel_contact_tap as tap,panel_faults as damage
from engine.panel_wired import Compiled
from engine.panel_broadcast import Bound


class SeriesPickup(TestCase):
    def setUp(self):
        def contact(k,owner,x,z,kind,drive,supply,dest):
            return dict(left=x,right=z,id=k,owner=owner,kind=kind,group_no=1,
                        supply=supply,drive=drive,output=dest,pins=['a','b'])
        def end(n,s,d,src,legs):
            return dict(signal=n,source=src,request=d,supply=s,reset=None,branches={'SET':legs})
        self.a=contact('H','ok','PH','J','no','OK','AC','RED')
        self.b=contact('L','low','J','R','no','FAIL','AC','RED')
        self.p=contact('P','arm','DC+','Y','nc','OK','DC','BUZZ')
        self.f=contact('V','supervisor','DC+','Y','nc','AC','DC','BUZZ')
        self.m=dict(inputs=dict(FAIL=dict(instrument=dict(quantity='insulation',monitored='AC',health='OK'),
                                refs=['R'],threshold=15000,title='fault',kind='analog'),
                                OK=dict(title='healthy',kind='feedback',refs=['R']),
                                AC=dict(kind='supply',title='supply',refs=['R'])),
                    duties=dict(SENSE=dict(domain='AC220IT',refs=['R'],**{'class':'watch'})),
                    external={},settings=dict(separate=[]),logic=dict(RED=dict(role='alarm'),BUZZ=dict(role='alarm')))
        self.pack=dict(wire_contacts=[self.a,self.b,self.p,self.f],coils=[],
                       supply_map=dict(AC=dict(domain='AC220IT',pair=['PH','N'],found=True),
                                       DC=dict(domain='DC24',pair=['DC+','DC-'],found=True)),
                       circuits=[end('RED','AC','R','PH',['H','L']),end('BUZZ','DC','Y','DC+',['V','P'])])

    def generate(self):
        return tap.propose(self.m,self.pack,Bound(self.m,self.pack),{})

    def test_isolated_pickup_only_if_no_rail_can_change_output(self):
        p,v=self.generate()
        self.assertEqual(p['OK']['routing'],dict(DC='AC'))
        self.assertEqual(p['FAIL']['full_slot'],['11','12','14'])
        self.assertEqual(len(v),1)
        self.pack['circuits'][1]['branches']['SET'].remove('V')
        self.assertEqual(self.generate()[1],[]) # Loss of AC unmasks an extra audible alarm.

    def test_even_open_branch_blocks_tap_and_unconfirmed_auxiliary_blocks_mapping(self):
        self.pack['wire_contacts'].append(dict(self.p,left='OTHER',right='J',id='UNEXPECTED',drive='X'))
        self.assertEqual(self.generate()[1],[])
        self.pack['wire_contacts'].pop()
        self.pack['supply_map']['AC']['domain']='AC12'
        self.m['duties']['SENSE']['domain']='AC12'
        self.assertEqual(self.generate()[1],[])

    def second_supply(self):
        self.pack['supply_map']['AC'].update(domain='AC12',source='XF')
        self.pack['supply_map']['DC']['source']='BUS'
        self.m['inputs']['DC']=dict(kind='supply',domain='DC24',source='BUS')
        self.m['duties'].update(CONV=dict(output='BUS',refs=['R'],**{'class':'converter'}),
                                XF=dict(va=50,refs=['R'],**{'class':'test_light'}))
        self.m['logic']['BUZZ']['supply']='DC'
        net=self.pack['network']=dict(ports=[dict(kind='secondary',service='CONV',
                domain='DC24',conductors=['DC+','DC-'])],
                actions=[dict(kind='conversion',service='CONV',output=['DC+','DC-'],input=['A','B'])])
        return net

    def test_only_referenced_supply_with_matching_output_and_return(self):
        b=self.second_supply()
        def pick():return tap.propose(self.m,self.pack,Bound(self.m,self.pack),{},b)[1]
        self.assertEqual(pick()[0]['auxiliary']['signal'],'DC')
        b['actions'][0]['output']=['DC+','N']
        self.assertEqual(pick(),[])
        b['actions'][0]['output']=['DC+','DC-']
        self.m['duties']['CONV']['refs']=['OTHER']
        self.assertEqual(pick(),[])

    def test_alarm_supply_loss_and_winding_reserve(self):
        from engine.panel_meter_feed import report
        from engine.panel_demand import components
        b=self.second_supply()
        _,self.pack['shared_monitors']=tap.propose(self.m,self.pack,Bound(self.m,self.pack),{},b)
        comp=list(components(self.m,self.pack))
        self.assertEqual((comp[0]['ma'],comp[0]['supply']),(500,'DC'))
        self.pack['scenarios']=[dict(id='abnormal',trace=[dict(t=50,delta=dict(OK=1,DC=0))])]
        self.pack['coils']=[dict(id='RX',driver='RED',supply='AC',ma=97,start='R',back='N',invert=False)]
        # This fixture initially has only a health alarm. It misses
        # the low resistance output even while the DC supply is healthy.
        early=report(self.m,self.pack)[0]
        self.assertEqual(sum(x['blind']and x['aux'] for x in early['cases']),1)
        self.pack['wire_contacts'].append(dict(self.p,id='R1',owner='RX',drive='RED',kind='no'))
        self.pack['circuits'][1]['branches']['SET'].append('R1')
        row=report(self.m,self.pack)[0]
        self.assertEqual((row['winding']['known_va'],row['winding']['remainder_va']),(1.164,48.836))
        self.assertEqual([r['net'] for r in row['sensing']],['PH','N'])
        self.assertEqual([r['net'] for r in row['auxiliary']['points']],['DC+','DC-'])
        self.assertEqual(row['blind'],4)
        self.assertFalse(row['certified'])
        self.assertEqual(row['inconsistent_health'],[dict(case='abnormal',t=50)])
        self.assertEqual(row['loads'][0]['voltage_headroom'],2)

    def test_stuck_pole_removes_both_local_and_remote_paths_once(self):
        plan,_=self.generate()
        self.pack.update(distribution=plan,
            bodies=[dict(id=q['owner'],driver=q['drive'],candidate='CC' if q is self.p else None)
                    for q in self.pack['wire_contacts']],
            coils=[dict(id='arm',driver='OK',start='J',back='N',supply='AC',invert=False,mm=16)],
            repeaters=[dict(signal='OK',id='ok',after='J',tap='H',pins=['a','b'],origin='AC',
                            assigned=1,confirmed=False)])
        assignment=damage.accounting(self.m,self.pack)
        self.assertEqual(len(assignment['group_usage']),4)
        pole=next(r for r in assignment['group_usage'] if r['owner']=='ok')
        self.assertEqual(pole['targets'],['BUZZ','RED'])
        self.assertTrue(pole['shared_pickup'])
        c=Compiled(self.m,self.pack)
        values=dict(OK=True,FAIL=True,AC=True,DC=True)
        self.assertTrue(c.conduct('RED','SET',values))
        self.assertFalse(c.conduct('BUZZ','SET',values))
        fault=damage.Failure(self.pack,1,'H','group','inactive')
        self.assertEqual((len(fault.pins),fault.indirect),(1,['P']))
        fault(1,values,c)
        self.assertFalse(c.conduct('RED','SET',values))
        self.assertTrue(c.conduct('BUZZ','SET',values))
        self.assertEqual(c.reported_inputs,{})
