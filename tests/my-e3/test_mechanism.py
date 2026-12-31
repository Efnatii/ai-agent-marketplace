from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_principle import inventory, change, collect
from engine.panel_resilience import startup
from engine.panel_economy import constraints


def profiles():
    check=dict(controlled=['CTRL'],support=['BACKUP'],keyed='start',locked='blocked',
               absent='loss',operating=['healthy'],device='INPUT')
    states=[dict(id=k,grid=['B'],mode='off',stored=False,state=dict(CTRL=k in ('start','healthy'),BACKUP=True),
                 commands={'START_AUTHORIZE':k=='start','REMOTE':False})for k in ('start','blocked','loss','healthy')]
    pairs=[dict(profile=k,first='BACKUP',second='CTRL',common=['INPUT'] if k=='start' else [],
                tested=5,survive=k!='start')for k in ('start','healthy')]
    return check,dict(source_states=states,source_pairs=pairs)


class Policies(unittest.TestCase):
    def test_feasible_setting_does_not_confirm_current(self):
        from engine.panel_timefit import limit_settings
        card={'limits':dict(ms=10,tolerance=.1,open_ms=0)}
        proposed=limit_settings(card,50,0,50,[100,200],configured=180)
        self.assertEqual(proposed['configured_robust'],'sat')
        outside=limit_settings(card,50,0,50,[100,200],configured=190)
        self.assertEqual(outside['including_spread'],'sat')
        self.assertEqual(outside['configured_robust'],'unsat')
        row=constraints(dict(time_fit=[dict(source='COIL',sink='POS',current=outside,nominal=190)]))
        self.assertFalse(row['timing'][0]['confirmed'])

    def test_key_only_profiles_do_not_certify_separation(self):
        chk,data=profiles()
        ok,res=startup(chk,data)
        self.assertIsNone(ok)
        index=constraints(dict(contract_results=[dict(id='AUTH',ref='ORG',result=res,kind='startup_scope')]))
        opts={q['method']:q for q in index['source_policies']}
        self.assertTrue(opts['key']['matches'])
        self.assertEqual(opts['key']['start_shared'],['INPUT'])
        self.assertFalse(opts['key']['operating_shared'])
        self.assertEqual(opts['never']['conflict'],['start'])
        self.assertEqual(opts['always']['conflict'],['blocked'])
        self.assertFalse(opts['always']['implemented'])

    def test_arbitrary_signal_cannot_act_as_a_manual_permission(self):
        chk,data=profiles()
        chk['require_start_independence']=False
        for state in data['source_states']:
            state['commands']={'OK':state['commands']['START_AUTHORIZE']}
        self.assertIsNone(startup(chk,data)[0])
        self.assertTrue(startup(dict(chk,permissions=['OK']),data)[0])
        self.assertIsNone(startup(dict(chk,permissions=['OK','MISSING']),data)[0])

    def test_spurious_parallel_changes_disallow_a_counterfactual(self):
        chk,data=profiles()
        data['source_states'][1]['commands']['REMOTE']=True
        ok,res=startup(chk,data)
        self.assertIsNone(ok)
        self.assertFalse(res['network_matches'])
        self.assertTrue(all(v['matches'] is None for v in res['policies']))
        self.assertEqual(constraints({'contract_results':[{'kind':'startup_scope','retired':True}]})['source_policies'],[])

    def test_failed_input_pickup_reaches_repeaters_but_not_neighbours(self):
        from engine.panel_retries import plans
        item=dict(kind='assembly',registry=dict(records=[dict(id='R')],criteria=[]),settings={},
           modules=[dict(id='P',title='P',applies=['R'],inputs=dict(A=dict(refs=['R'])),
             logic={k:dict(expr='A',refs=['R']) for k in ('O','N')})],
           contracts=[dict(kind='loss',drive='A',output='O',id='L',ref='R')])
        data=dict(logic={'O':{},'N':{}},
           wire_contacts=[dict(owner='KO',drive='A',output='O',id='B1'),dict(owner='KN',drive='A',output='N',id='B2')],
           group_usage=[dict(owner='PICK',drive='A',feeds=['KO'])],
           contract_results=[dict(id='L',result=dict(experiments=[dict(owner='PICK',passed=False)]))])
        r=plans(item,data,{'contract_results.L':dict(refs=['R'],signals=[])})[0]
        self.assertEqual(r['inspection'],['O'])
        self.assertEqual(r['connections'][0]['pickup'],'PICK')

    def test_compare_scoped_structure_separately_from_test_success(self):
        home=inventory(dict(wire_contacts=[dict(output='Y',drive='G',id='A')]))
        opts={'direct':['Y']}
        def examine(out,drive,**changes):
            new=inventory(dict(wire_contacts=[dict(output=out,drive=drive,id='B')]))
            delta=change(home,new,opts,['logic.Y'])
            sample=dict(id='NEW',state='computed',mechanism=delta,eligible=False,wiring_changed=True,**changes)
            ix=dict(target='FAIL',guidance=opts,choices=[sample])
            study=collect(ix)
            return sample['principle'],study
        same,_=examine('Y','G')
        self.assertFalse(same['attempted'])
        again,summary=examine('Y','H',recovered=['FAIL'],new=['ELSEWHERE'])
        self.assertTrue(again['attempted'] and again['recovered'])
        self.assertFalse(again['can_review'])
        self.assertEqual(summary['blocked'],['NEW'])
        self.assertFalse(examine('Y','H',changed_test=['FAIL'])[0]['attempted'])

    def test_unrelated_family_and_timer_setting_are_not_a_new_principle(self):
        old=inventory(dict(cell_plan=[dict(signal='T',ms=12,kind='hold')]))
        new=inventory(dict(cell_plan=[dict(signal='T',ms=18,kind='hold'),dict(signal='Z',ms=40,kind='edge')]))
        item=change(old,new,dict(inspection=['T']),[])
        self.assertEqual(item['affected'],{'time':['T']})
        row=dict(id='DELAY',state='computed',mechanism=item,wiring_changed=True)
        s=collect(dict(target='FAIL',choices=[row],guidance=dict(inspection=['T'])))
        self.assertEqual(s['attempts'],[])
