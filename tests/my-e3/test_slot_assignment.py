from unittest import TestCase

import test_mcp
from engine.panel_portfolio import optimize
from engine.panel_slot_assignment import bind,loads


def fixture():
    def part(n,ma,mm):
        return dict(article=str(n),mm=mm,ma=12,contact_min_v=5,contact_min_ma=ma,
                    contact_min_mw=60,groups=[(str(i)+'1',str(i)+'2',str(i)+'4') for i in range(1,n+1)])
    stock={'A':part(1,5,8),'B':part(3,18,10)}
    group=dict(key='K',number=4,required=dict(co=1,no=3),supply='S',assortment=['B','A'],consumers=['D','T'],
               options=[],considered=[dict(code=k,denied=[]) for k in stock],
               requests=[dict(kind='co',points=['x','t'])]+[dict(kind='no',points=[s]) for s in 'abc'])
    data=dict(coils=[],bodies=[],switches=[group],supply_map={'S':dict(domain='DC24')},
              timer_wiring=dict(rows=[dict(signal='T',approx_ma=12,approx_v=14,branches=['t'])]))
    return dict(goal='count',timer_input_load=True,plan={},caps={},rails={}),stock,data


class Sockets(TestCase):
    def test_assignment_handles_second_throw_and_avoids_oversizing(self):
        spec,stock,data=fixture()
        self.assertEqual(optimize(spec,stock,data)[1]['count'],4)
        spec['timer_assignment']=True
        choice,result=optimize(spec,stock,data)
        self.assertEqual(result['count'],2)
        self.assertEqual(set(choice['K']),{'A','B'})
        self.assertFalse(result['pole_limits']['physical_approval'])
        parts=['B','A']
        slots=[(i,j,'co',p) for i,k in enumerate(parts) for j,p in enumerate(stock[k]['groups'],1)]
        picked=bind(data['switches'][0]['requests'],loads(data),parts,stock,slots)
        self.assertEqual([s[0] for s in picked],[1,0,0,0])
        self.assertEqual(len({s[:2] for s in picked}),4)

    def test_duties_cannot_reserve_the_same_slot_or_take_an_unknown_contact(self):
        spec,stock,data=fixture()
        spec.update(timer_assignment=True,caps={'max_coils':2})
        data['timer_wiring']['rows'][0]['branches'].append('a')
        self.assertFalse(optimize(spec,stock,data)[1]['optimal'])
        stock['B'].pop('contact_min_ma')
        self.assertFalse(optimize(spec,stock,data)[1]['optimal'])
        stock['A']['groups'][0]=('11',None,'14')
        # A NO cannot perform a changeover, even with extra devices.
        spec['caps']={}
        self.assertFalse(optimize(spec,stock,data)[1]['optimal'])

    def test_dimensions_follow_the_exact_socket_and_polarity(self):
        from engine.panel_contact_facts import enrich
        from engine.panel_timerbuffer import attach,select
        base=dict(voltage=12,article='55.34.8.012.0000',mm=20.7,groups=[
            [str(10*i+j) for j in (1,2,4)] for i in range(1,5)])
        stock={'A':base,'B':dict(base,socket='different')}
        enrich(stock,dict(relay_series=['finder55']))
        self.assertEqual((stock['A']['mm'],stock['B']['mm']),(27,20.7))
        stage=select(dict(article='H5CC-AS',limits=dict(model='E',min_ms=1,open_ms=3,tolerance=.00005)),
                     {'DC':dict(source='CONTROL',found=True,domain='DC24',pair=['P','N'])},'hold')
        pack=dict(bodies=[],coils=[],allocation=dict(bodies=0,catalogue=0,repeaters=0),coil_power=[])
        cell=dict(signal='A',id='T1',device=dict(buffer=stage),ports=[],pair=['L','RL'],output='Y',refs=[])
        attach(pack,[cell])
        self.assertEqual(pack['bodies'][0]['mm'],15.5)
        self.assertEqual(cell['buffer']['pins'],{'A1':'P','A2':'SINK.A','11':'L','14':'Y'})
        self.assertEqual(cell['buffer']['free'],['12'])
        self.assertEqual(cell['buffer']['coil_pins'],{'A1':'5','A2':'1'})
