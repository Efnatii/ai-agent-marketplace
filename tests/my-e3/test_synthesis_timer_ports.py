from unittest import TestCase

import test_mcp
from engine.panel_integrated_timer import propose, evaluate, bind
from engine.panel_contact_window import relations


class TimedContact(TestCase):
    def setUp(self):
        self.model={'settings':{},'logic':{'WAIT':{},'VALVE':{}}}
        chosen=dict(eligible=True,chosen=True,article='84.02.0.230.0000',device='TON',
                    interface=dict(function='AC',mismatch=False))
        self.pack=dict(cell_plan=[dict(id='M.WAIT',signal='WAIT',supply='RAIL',kind='ton',
            device=chosen,output='MEM.WAIT')],group_usage=[dict(drive='WAIT',kind='no',
            source='RAIL',contacts=['C'],targets=['VALVE'])],circuits=[
            dict(signal='VALVE',supply='RAIL',request='R',self_hold=True)],
            coils=[dict(id='K',driver='VALVE',start='R',supply='RAIL',ma=6)],
            bodies=[dict(id='K',allocation_key='V')],supply_map={'RAIL':dict(domain='AC220IT')})

    def test_one_real_group_for_a_seal(self):
        port=propose(self.model,self.pack)['WAIT']
        legs=[dict(points=['C'],pack='C',kind='no',supply='RAIL',load='VALVE')]
        bindings=[];b=[];w={'C':[{}]}
        bind(port,legs,w,dict(title='time',refs=['R']),b,lambda *a:bindings.append(a))
        self.assertEqual(bindings,[('M.WAIT',legs[0],1,['15','16','18'])])
        self.assertEqual(b[0]['capacity'],1)
        self.assertTrue(w['C'][0]['timed_contact'])
        self.assertFalse(b[0]['verified'])
        self.pack.update(integrated_timers={'WAIT':port},contact_margins=[dict(owner='M.WAIT',
                        current_ma=4.3,loads=['K'])])
        self.assertFalse(evaluate(self.pack)[0][0]['meets_nominal'])
        self.pack['contact_margins'][0]['current_ma']=5
        self.assertTrue(evaluate(self.pack)[0][0]['meets_nominal'])

    def test_contradictory_or_unqualified_loads_not_bound(self):
        for row,k,v in [(self.pack['circuits'][0],'self_hold',False),
                        (self.pack['coils'][0],'supply','OTHER'),(self.model['logic']['VALVE'],'target','M'),
                        (self.pack['group_usage'][0],'kind','nc'),
                        (self.pack['cell_plan'][0],'kind','tp'),
                        (self.pack['cell_plan'][0]['device']['interface'],'mismatch',True)]:
            old=dict(row)
            row[k]=v
            self.assertFalse(propose(self.model,self.pack))
            row.clear()
            row.update(old)
        self.pack['group_usage']*=2
        self.assertFalse(propose(self.model,self.pack))

    def test_even_an_interposing_coil_needs_the_minimum(self):
        self.pack['coils'].append(dict(id='R',driver='WAIT',start='MEM.WAIT',supply='RAIL',ma=4.3))
        self.pack['bodies'].append(dict(id='R',allocation_key='W'))
        tests,rules=evaluate(self.pack)
        self.assertFalse(tests[0]['meets_nominal'])
        self.assertEqual(tests[0]['mode'],'repeaters')
        columns=[dict(bank='W',amp=430000),dict(bank='W',amp=530000)]
        self.assertEqual(list(relations(dict(current_bounds=rules),columns,{})),
                         [([(0,430000),(1,530000)],500000,())])
        self.assertEqual(list(relations(dict(current_bounds=rules),columns[1:],{})),[])
