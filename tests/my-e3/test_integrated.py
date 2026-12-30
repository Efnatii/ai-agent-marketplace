"""Small reproducible panel fixture. Independent input, expected delay and source row."""
from pathlib import Path
from hashlib import sha256
import test_mcp
import test_panel


def p0():
    data=test_panel.source()
    text='Ниже 50 Ом после 20 мс выдать сигнал. При возврате до 55 Ом снять.'
    data['criteria']=[dict(id='SENSE',text=text,source='Design §2',
                           sha256=sha256(text.encode()).hexdigest())]
    data.pop('name')
    return data


def blocks(delay=20):
    basis=['SENSE']
    sensor=dict(title='Низкое сопротивление',kind='analog',refs=basis,unit='Ом',
                direction='below',threshold=50,hysteresis=5,on_invalid=True)
    act=dict(title='Сигнал',expr='LOW',behavior='ton',delay_ms=delay,domain='DC24',role='alarm',refs=basis)
    rule=dict(id='DEADLINE',title='Время до сигнала',refs=basis,given='LOW',must='ALARM',
              mode='transition',within_ms=20,response='rise')
    run=dict(id='VAL',title='Рабочая точка',refs=basis,
             steps=[dict(t=t,set=dict(LOW=dict(unit='Ом',value=v))) for t,v in ((0,56),(1,49),(21,54),(41,55))],
             expect=[dict(t=20,expr='~ALARM'),dict(t=21,expr='ALARM'),dict(t=41,expr='~ALARM')])
    return [test_panel.function('A_IN','A'),test_panel.function('B_IN','B'),
            test_panel.function('TIE','A',True),
            dict(id='ALERT',title='Выдача сигнала',applies=basis,logic={'ALARM':act},properties=[rule],scenarios=[run]),
            dict(id='MONITOR',title='Сравнение',applies=basis,inputs={'LOW':sensor},
                 properties=[dict(id='RECOVER',title='Снятие',refs=basis,given='~LOW',must='~ALARM')])]


def pair_example():
    text='Compare the example table limit with the prospective maximum.'
    doc=p0()
    doc['criteria'][0].update(text=text,sha256=sha256(text.encode()).hexdigest())
    def measurement(k,category,values):
        return dict(id=k,title=k,refs=[k],source='Fixture '+k,category=category,values=values)
    common=dict(UP='MAINS',DOWN='PUMP',CONTEXT='Local AC L-N',U_V=240,HZ=50)
    table=measurement('TABLE','pair_limit',dict(common,UP_MODEL='UP-X',UP_SETUP='A50',UP_IN_A=63,
        UP_IR_A=50,UP_POLES=2,DOWN_MODEL='OUT-X',DOWN_SETUP='C16',DOWN_IN_A=16,DOWN_IR_A=16,
        DOWN_POLES=2,LIMIT_A=2000))
    case=measurement('FAULT','fault_level',dict(common,MAX_A=1600,PROFILE='normal',ROOT='GRID.A.L'))
    for value in (table,case):
        citation=value['source']+' · '+str(value['values'])
        doc['criteria'].append(dict(id=value['id'],text=citation,source=value['source'],
                                    sha256=sha256(citation.encode()).hexdigest()))
    incoming=test_panel.function('MAINS','A')
    incoming['duties'][0].update(domain='AC240',phase='L',poles=2,breaker_model='UP-X',breaker_setup='A50')
    pump=dict(id='PUMP',title='Pump',refs=['SENSE'],domain='AC240',zone='A',phase='L',poles=2,
              breaker_model='OUT-X',breaker_setup='C16',amps=16,curve='C')
    pump['class']='feeder'
    module=dict(id='MOTION',title='Pump',applies=['SENSE','TABLE','FAULT'],
                duties=[pump],measures=[table,case])
    check=dict(id='MARGIN',kind='protection_pair',ref='SENSE',quote=text,title='Strict margin',
               upstream='MAINS',service='PUMP',aspect='table',use='condition')
    return doc,[incoming,module],check


class WorkerBudget(test_mcp.LocalCase):
    def test_retry_requires_an_observed_contradiction_for_every_profile(self):
        from engine.panel_timer_screen import retry_screen
        spec=dict(id='HIGH',kind='timer_input',output='STARTER',aspect='high')
        observed=dict(failed=[dict(case='SHORT',ms=2,minimum=4)])
        def row(name,selected,excluded,passed):
            return dict(signal='STARTER',device=name,chosen=selected,excluded=excluded,
                        permitted=selected,checks={'HIGH':dict(passed=passed)})
        data=dict(timer_screen=[row('PULSE',True,[],False),row('AC',False,['voltage'],None),
                                row('LEVEL',False,[],False)])
        reason=retry_screen(spec,observed,data)
        self.assertTrue(reason['locked'])
        self.assertEqual(reason['excluded'],['AC'])
        self.assertEqual(reason['conflict'],['PULSE','LEVEL'])
        from engine.panel_timer_screen import shared_refusal
        data['timer_inputs']=[dict(signal='STARTER',case='SHORT',article='PULSE',status='violation',
            picked_up=True,begin=3,ms=2,low='first',high='too_short')]
        observed['failed'][0].update(at=3,article='PULSE')
        alias=shared_refusal('timer_trigger',{'HIGH':spec},{'HIGH':observed},data)
        self.assertEqual(alias['causes'],['contract_results.HIGH'])
        data['timer_inputs'][0]['begin']=4
        self.assertIsNone(shared_refusal('timer_trigger',{'HIGH':spec},{'HIGH':observed},data))
        self.assertIsNone(retry_screen(spec,dict(failed=[]),data))
        for passed in (None,True):
            data['timer_screen'][-1]=row('LEVEL',False,[],passed)
            reason=retry_screen(spec,observed,data)
            self.assertFalse(reason['locked'])
            self.assertEqual(reason['review'],['LEVEL'])

    def test_explicit_charge_initial_state(self):
        from engine.panel_dispatch import preparation
        from types import SimpleNamespace
        p=SimpleNamespace(SENSOR='READY',BLOCK='LEFT',BLOCK2='RIGHT',HEALTH='ALIVE',STOP_OK='SAFE')
        a=[dict(t=0,set={'SAFE':True,'READY':False}),dict(t=10,set={'READY':True})]
        d=dict(inputs=dict.fromkeys(['READY','LEFT','RIGHT','ALIVE','SAFE']),
               scenarios=dict(CHG_LEFT=dict(steps=a),CHG_RIGHT=dict(steps=a[1:])))
        with self.assertRaisesRegex(ValueError,'START_SCENARIO'):preparation(d,p)
        p.START_SCENARIO='CHG_LEFT'
        sequence,detail=preparation(d,p)
        self.assertEqual(sequence,a)
        self.assertEqual(detail['stop_ok'],'SAFE')

    def test_request_valid_but_line_overloaded(self):
        from engine.panel_dispatch import link_requests
        point=dict(family='A',mode='WINTER',area='ONE',profile='P',unit=0,passed=False,
                   line='Tie',pole='L2',delta=-3,allowed=True)
        rows=[dict(family='A',mode='WINTER',grid='ONE',profile='P',request=request,passed=True)
              for request in ([0,0],[0,0],[1,0],[1,1])]
        data=dict(loading=[dict(family='A',base=True)],electrical=[point,dict(point,unit=1,passed=True,delta=3)])
        status=link_requests(data,rows)
        self.assertEqual([row['combined_ok']for row in rows],[False,False,None,True])
        self.assertEqual((status['failed_commands'],status['failed_points'],status['missing']),(2,1,1))
        self.assertTrue(rows[0]['command_ok'])
        self.assertFalse(rows[0]['power_ok'])
        self.assertIsNone(rows[2]['point'])

    def test_distinct_samples_and_shared_operating_point(self):
        from engine.panel_outcome import electrical
        from engine.panel_operating_points import electrical_observations
        from engine.panel_retries import witness
        sample=dict(family='A',mode='WINTER',area='ONE',profile='P',unit=0,passed=False,
                    line='Tie',pole='L2',current_a=23,limit_a=20,delta=-3,allowed=True)
        d=dict(sized_electrical=[sample,dict(sample,unit=1),dict(sample,spare=True)],
               sized_summary=[dict(family='A',base=True)],
               sized_limits=[dict(family='A',mode='WINTER',grid='ONE',load='P',total=None)])
        targets=[dict(id=k,level='counterexample',count=1)for k in ('audit.LOAD_BANK','load.A.regulated','load.A.no_charge')]
        def check():
            d['operating_limits']=electrical({},d)
            pts=electrical_observations(d,targets)
            return pts,[witness(t,'findings')[1]for t in targets]
        p,before=check()
        self.assertEqual([(x['index'],len(x['checks']))for x in p],[(0,3),(1,1)])
        d['sized_electrical'].reverse()
        self.assertEqual(before,check()[1])
        d['sized_electrical'][1].update(current_a=24,delta=-4)
        after=check()[1]
        self.assertNotEqual(before[0],after[0])
        self.assertEqual(before[1:],after[1:])

    def test_pair_scope_is_exact(self):
        from engine.panel_pair import compare
        _,modules,_=pair_example()
        table,case=modules[1]['measures']
        duties={d['id']:d for m in modules for d in m['duties']}
        path=dict(profile='normal',root='GRID.A.L',radial=True)
        row=dict(source='MAINS',receiver='PUMP',first='MAINS.CB',last='PUMP.CB',refs=['SENSE'])
        def calc(obs=case,route=path):return compare(row,route,table,obs,duties)
        self.assertEqual(calc()['margin_a'],400)
        self.assertFalse(calc(dict(case,values=dict(case['values'],MAX_A=2000)))['passed'])
        self.assertIsNone(calc(dict(case,source=table['source']))['passed'])
        self.assertIsNone(calc(dict(case,refs=table['refs']))['passed'])
        self.assertIsNone(calc(route=dict(path,radial=False))['passed'])
        duties['PUMP']['breaker_setup']='B16'
        self.assertIsNone(calc()['passed'])

    def test_unknown_feed_and_observed_backfeed_are_different(self):
        from engine.panel_audit import conductor_status
        obs=dict(tests=20,unpowered=['L'],paths_consistent=True,passed=False)
        self.assertIsNone(conductor_status(obs)['passed'])
        self.assertEqual(conductor_status(obs)['unknown'],1)
        self.assertEqual(conductor_status(obs)['wrong'],0)
        mixed=conductor_status(dict(obs,mixed={'A + B':2}))
        self.assertIs(mixed['passed'],False)
        self.assertEqual(mixed['mixed'],2)
        self.assertTrue(conductor_status(dict(obs,unpowered=[],passed=True))['passed'])

    def test_history_compares_output_and_coil_at_each_occurrence(self):
        from types import SimpleNamespace
        from engine.panel_memory import check
        model={'logic':{'L':{'behavior':'ton'}}}
        cells={'L':dict(kind='ton',ms=20,edge=False,supply='DC',pair=['P','N'],start='IN',output='L')}
        coils={'C':dict(driver='L')}
        samples=[(0,b'a',0),(5,b'b',0),(25,b'c',0),(40,b'a',0)]
        watch=SimpleNamespace(episodes=[('scenario','COIL',samples)])
        def audit(observed,active):
            frames={b'a':(1,{'L':(True,False,False,False,False,[])}),
                    b'b':(2,{'L':(True,True,False,False,False,[])}),
                    b'c':(3,{'L':(True,True,False,False,observed,active)})}
            return check(model,cells,coils,watch,frames)
        good=audit(True,['C'])
        self.assertEqual(good['memory_scope']['errors'],0)
        self.assertEqual([r[:2]for r in good['memory_episodes'][0]['changes']],[[0,1],[5,2],[25,3],[40,1]])
        # Matching failed signal and coil must not masquerade as valid history.
        for recorded,energized in ((False,[]),(True,[])):
            bad=audit(recorded,energized)['memory_scope']
            self.assertEqual(bad['errors'],1)
            self.assertEqual(bad['first'][0]['t'],25)
            self.assertTrue(bad['first'][0]['expected'])

    def test_monitor_cannot_feed_an_indicator_or_hide_an_implicit_wire(self):
        from engine.panel_physical import source_for
        from engine.panel_inline import witness
        from engine.panel_control import parse
        feeds={'CONTROL':dict(domain='DC24')}
        lamp=dict(role='indicator',domain='DC24')
        self.assertEqual(source_for(dict(lamp,expr='CONTROL'),feeds),'CONTROL')
        for expr in ('FREQ','CONTROL & FREQ','~CONTROL'):
            self.assertIsNone(source_for(dict(lamp,expr=expr),feeds))
        self.assertIsNone(source_for(dict(lamp,expr='CONTROL',domain='AC240'),feeds))
        inputs=['MAIN','FREQ','OK']
        # This condition cannot be varied at fixed outer inputs. A later
        # consumer can still make real use of the same embedded predicate.
        pred=parse('MAIN & FREQ')
        state,trial=witness(pred,parse('READY & ~MAIN'),'READY',set(),inputs)
        self.assertEqual((state,trial),('unsat',None))
        state,trial=witness(pred,parse('READY & OK'),'READY',{'MAIN'},inputs)
        self.assertEqual((state,trial[2]),('sat',[0,1]))
        self.assertEqual([k for k in inputs if trial[0][k]!=trial[1][k]],['FREQ'])

    def test_contact_closure_is_not_a_feed(self):
        from engine.panel_wired import conductor_check,Compiled
        from engine.panel_replay import Watch
        m=dict(logic={},inputs={'IN':{}})
        watch=Watch(m);watch.save(0,{'IN':True})
        def load(key,missing):
            return dict(signal=key,source=key+'.in',request=key+'.out',supply_unassigned=missing,
                        supply='DRY',reset=None,branches={'SET':[key]})
        feeds=[load('LAMP',True),load('PORT',False)]
        pins=[dict(id=q['signal'],left=q['source'],right=q['request'],drive='IN',kind='no',owner='B')for q in feeds]
        pack=dict(supply_map={},coils=[],wire_contacts=pins,circuits=feeds,repeaters=[])
        values=conductor_check(m,pack,watch,Compiled(m,pack))
        counts={q['signal']:q for q in values['conduct_counts']}
        self.assertIsNone(counts['LAMP']['reached'])
        self.assertEqual(counts['LAMP']['conditional_closures'],1)
        self.assertEqual(counts['PORT']['reached'],1)
        self.assertTrue(values['global_contacts']['paths_consistent'])
        self.assertFalse(values['global_contacts']['passed'])
        # An unintended external injection remains observable at the open load.
        pins.append(dict(id='SHORT',left='PORT.out',right='LAMP.out',drive='IN',kind='no',owner='B'))
        result=conductor_check(m,pack,watch,Compiled(m,pack))['global_contacts']
        self.assertFalse(result['paths_consistent'])
        self.assertEqual(result['errors'][0]['other'],['PORT.in'])

    def test_simultaneous_signals_do_not_prove_isolated_effect(self):
        from engine.panel_links import solver_model
        from engine.panel_joint import explain
        cols={'U':0,'Y':1,'A':2,'B':3}
        def run(expr,status):
            model={'inputs':{'A':{},'B':{}},'logic':{'U':{'expr':expr},'Y':{'expr':'U | (A & B)'}},'order':['U','Y']}
            if status=='candidate':
                model['inputs']['U']=model['logic'].pop('U')
                model['order']=['Y']
            return explain(solver_model(model),'U','Y',['A','B'],status,[bytes([0,0,0,0]),bytes([1,1,1,0])],cols,[{'seq':4},{'seq':8}])
        same=run('A','coupled')
        self.assertEqual(same['must_change'],['A'])
        group=run('A | B','coupled')
        self.assertEqual(group['reason'],'one_of')
        self.assertEqual(group['must_change'],['A','B'])
        self.assertEqual(group['observed']['changed'],['A'])
        plan=run(None,'candidate')
        self.assertEqual(plan['observed']['frames'],[4,8])
        self.assertEqual(plan['target']['A'],[0,0])
        self.assertEqual(plan['target']['Y'],[0,1])
        self.assertEqual(plan['reason'],'static_only')

    def test_sampled_window_is_not_the_duration(self):
        from engine.panel_bounds import bounds
        model=dict(inputs={'SW':{}},logic={'OUT':{},'SKIP':{}},arcs=[('SW','OUT')],scenarios={'C':{'refs':['TIMING']}})
        trace=[dict(t=t,delta=dict(OUT=i,SW=i))for t,i in [(0,0),(5,1),(6,0),(7,1)]]
        forced=[dict(case='C',t=t,forced=dict(OUT=o,SKIP=s))for t,o,s in [(4,0,0),(5,1,0),(8,1,1)]]
        data=dict(preflight=dict(history_points=forced),scenarios=[dict(id='C',trace=trace,duration=8,passed=True)])
        r=bounds(model,data)
        items=r['sample_intervals']
        self.assertEqual((items[0]['low'],items[0]['high'],items[0]['instant'],items[0]['late_ms']),(5,5,5,0))
        self.assertEqual(items[1]['status'],'intermediate')
        self.assertEqual(items[1]['changes'],[[6,0],[7,1]])
        self.assertEqual([x['t'] for x in items[1]['inputs']],[6,7])
        self.assertEqual(items[-1]['status'],'miss')
        self.assertIsNone(items[-1]['instant'])
        self.assertEqual(r['interval_scope']['violations'],1)

    def test_supply_needs_an_independent_witness(self):
        from engine.panel_feeds import diagnose
        model=dict(inputs={n:dict(title=n,domain='DC24',kind='supply',default=False)for n in ('X','Y','Z')},
                   logic={'OUT':dict(refs=['R'],domain='DC24')},
                   scenarios={'DAY':dict(steps=[dict(t=0,set={'X':False,'Y':True})])})
        data=dict(circuits=[dict(signal='OUT',supply_unassigned=True)],
                  preflight=dict(history_points=[dict(case='DAY',t=5,forced={'OUT':True})]),
                  supply_map={k:dict(found=True)for k in ('X','Y','Z')},
                  frames=[dict(scenario='DAY',t=5,seq=1,flags='00010000')],frame_signals=['X','Y','Z','OUT'])
        result={r['rail']:r for r in diagnose(model,data)['feed_options']}
        # Even if the missed command never appears in a frame, X is refuted.
        self.assertEqual([result[k]['status']for k in ('X','Y','Z')],['off','no_command','unconfirmed'])
        self.assertEqual(result['X']['absent'],1)

    def test_preserve_width_and_report_an_unfinished_pulse(self):
        from engine.panel_lineage import command_shape
        def wave(*t):
            return dict(events=[dict(ms=i,signal='GO',target='M',command=1-i%2,t=x)for i,x in enumerate(t)])
        normal=wave(30,120)
        read=lambda *t:command_shape(normal,wave(*t),'GO','M',30)
        self.assertEqual(read(31,121)['offset'],1)
        self.assertEqual(read(31,120)['status'],'shorter')
        self.assertEqual(read()['status'],'absent')
        self.assertTrue(read(31)['trial']['unfinished'])
        self.assertEqual(read(31)['trial']['spans'],[])

    def test_shared_cause_and_two_claims(self):
        from engine.panel_lineage import response
        from engine.panel_compare import measured
        def wave(t):
            return dict(trace=[dict(t=t,delta=dict(INPUT=1,LEFT=1,RIGHT=1,OUT=1))],
                        events=[dict(t=t,signal='OUT',target='Drive',command=1)])
        shape=dict(order=['LEFT','RIGHT','OUT'],inputs=['INPUT','OTHER'],logic={'OUT':dict(target='Drive')})
        incoming={'LEFT':['INPUT'],'RIGHT':['INPUT'],'OUT':['LEFT','RIGHT']}
        shifted=wave(11)
        saved=response(wave(10),shifted,'INPUT',10,incoming,shape)
        self.assertTrue(saved['valid'])
        endpoint=saved['steps'][-1]
        self.assertEqual(endpoint['parents'],['LEFT','RIGHT'])
        self.assertTrue(endpoint['event'] and endpoint['linked'])
        self.assertFalse(endpoint['single'])
        self.assertEqual(len(saved['commands']),2)
        shifted['trace'][0]['delta']['OTHER']=1
        self.assertFalse(response(wave(10),shifted,'INPUT',10,incoming,shape)['valid'])
        probe=dict(kind='contact',passed=False,experiment='shared')
        counts=measured(dict(results=dict(contract_results=[dict(probe,id='FIRST'),
            dict(probe,id='SECOND'),dict(kind='function_trace',result={'aspect':'complete'},passed=False)])))
        self.assertEqual([counts[k] for k in ('records','derived','distinct','failed')],[3,1,1,1])

    def test_cold_result_arrays_and_typed_changes(self):
        from collections import UserDict
        from engine.panel import confirm_cold_read,PROFILE
        from engine.common import digest
        raw={'sample':[('A','B',1)]}
        db=dict(results=UserDict({'sample':[['A','B',1]]}),proof={},summary={},
                deps={'sample':[digest([PROFILE,'sample',raw['sample']]),False]})
        confirm_cold_read(db,{}, {},raw)
        db['results']['sample'][0][2]=True
        with self.assertRaises(ValueError):confirm_cold_read(db,{}, {},raw)

    def test_open_branch_keeps_unswitched_neutral_but_detects_a_bypass(self):
        from engine.panel_isolation import output_cuts,protective
        # Detector fixture only. No project and no call that accepts an authored network.
        duties={'IN':dict(id='IN',zone='A',phase='L',title='Entry',refs=[],**{'class':'entry'}),
                'END':dict(id='END',zone='A',phase='L',poles=1,title='Light',refs=[],**{'class':'feeder'})}
        def arc(n,node,last,kind='breaker',gate=None):
            return dict(id=n,service='END'if n!='EARTH'else'IN',left=node,right=last,
                        device='END.CB',kind=kind,gate=gate,when=True)
        inlet=dict(id='IN',kind='entry',conductors=['GRID.A.L','GRID.A.N'])
        port=dict(id='END',zone='A',phase='L',kind='load',conductors=['lamp','neutral'])
        def example(additional):
            return dict(ports=[inlet,port],actions=[],default={'END_CB':True},
                devices=[dict(id='END.CB',service='END',kind='breaker',poles=1)],
                arcs=[arc('POLE','GRID.A.L','lamp',gate='END_CB'),arc('EARTH','GRID.A.PE','PE','protective'),
                      arc('RETURN','GRID.A.N','neutral','solid'),*additional])
        m=dict(duties=duties)
        a=output_cuts(m,example([]))[0]
        self.assertTrue(a['passed'])
        self.assertEqual(a['poles'][1]['after'],['GRID.A.N'])
        failed=output_cuts(m,example([arc('EXTRA','GRID.A.L','lamp','solid')]))[0]
        self.assertFalse(failed['passed'])
        self.assertEqual(failed['poles'][0]['remaining'][0]['path'],['EXTRA'])
        self.assertFalse(protective(m,example([arc('CROSS','PE','GRID.A.N','solid')]))[0]['passed'])

    def test_delayed_failure_and_extra_edge_inside_required_interval(self):
        from engine.panel_faults import opportunities, reference_checks
        case=dict(passed=True,trace=[dict(t=0,delta={'START':1}),dict(t=12,delta={'POWER':1}),
                   dict(t=87,delta={'RUN':1})],checks=[dict(t=87,state={'RUN':True},expr='RUN',passed=True)])
        model=dict(shared_owners=[dict(part='R',signal='START',outputs=['RUN','LAMP'])],
                   coils=[dict(id='R',supply='POWER',invert=False)],scenarios=[case])
        _,_,time,event=opportunities(model)['R']
        self.assertEqual((time,event['reason'],event['first_target_ms']),(12,'delayed',87))
        case['trace'][0]['delta'].clear()
        self.assertFalse(opportunities(model))
        failures=[dict(t=52,expr='~RUN'),dict(t=52,expr='READY')]
        reference_checks(case,dict(expect=[dict(t=0,expr='~RUN',until=80),dict(t=20,expr='READY')]),failures)
        self.assertIs(failures[0]['baseline_passed'],True)
        self.assertIsNone(failures[1]['baseline_passed'])

    def test_permutation_never_merges_poles(self):
        from engine.panel_jobs import behaviour_contacts
        q=dict(owner='A',id='1',group_no=1,kind='no',pins=['13','14'])
        k=dict(q,id='2',group_no=2,pins=['23','24'])
        key=lambda *items:behaviour_contacts(dict(wire_contacts=list(items)))
        before=key(q,k)
        self.assertEqual(before,key(dict(q,group_no=6,pins=['63','64']),k))
        self.assertNotEqual(before,key(q,dict(k,group_no=1)))
        self.assertNotEqual(before,key(q,dict(k,mechanical='nc')))

    def test_scope_is_the_output_not_a_shared_reference(self):
        from engine.panel_cells import pulse_spec
        from engine.panel_timefit import outputs
        act=dict(behavior='hold',release_ms=25,role='command',strategy='close',target='COUPLER',refs=['R'])
        req=dict(behavior='hold',release_ms=15,role='command',refs=['R'])
        rule=dict(id='SAFETY_PULSE',values=dict(LIMIT=20),refs=['R'])
        m=dict(logic={'DRIVE':act,'REQUEST':req},duties={'COUPLER':{}},measures={rule['id']:rule})
        self.assertIsNone(pulse_spec(m,req))
        self.assertEqual(pulse_spec(m,act),rule)
        m['logic']['OTHER']=dict(act)
        self.assertIsNone(pulse_spec(m,act))
        self.assertEqual(pulse_spec(m,dict(act,pulse_ref=rule['id'])),rule)
        d=dict(scenarios=[dict(id='AUTO',equivalents=True)],pulse_boundary=[{'passed':True}],
          cell_plan=[dict(signal='DRIVE',pulse_ref=rule['id'],strict_min_ms=20,pulse_basis='declared')])
        self.assertIsNone(outputs(d)[0]['passed'])
        d['command_windows']=[dict(signal='DRIVE',case='AUTO',kind='width',begin=21,end=41,ms=20,status='inside')]
        self.assertFalse(outputs(d)[0]['passed'])

    def test_lost_worker_keeps_finished_observations(self):
        from engine import panel_jobs as jobs
        from unittest.mock import patch
        log=[]
        records=[(str(i),{'i':i},i) for i in range(3)]
        def interrupted(run,limit,m,ctrl,kind,missing,plant,plan,save):
            save(missing[0],dict(result='received',timers=[]))
            raise MemoryError()
        ctx={'_basis':'checked'}
        job=jobs.Run('example','engine',1,None)
        with patch.object(jobs,'parallel',interrupted),patch.object(jobs,'available_mb',return_value=6500),\
             patch.object(jobs,'worker_limit',return_value=2),patch.object(job,'lookup',side_effect=lambda k,x:(str(x),None)):
            result=jobs.evaluate_batch(job,'scenario',{},ctx,records,lambda i:log.append(i)or i)
        self.assertEqual(result,['received',1,2])
        self.assertEqual(log,[1,2])
        self.assertTrue(job.serial_only)
        self.assertEqual(job.parallel['scenario']['remaining'],2)
        self.assertEqual(job.parallel['scenario']['fallback'],'MemoryError')


class Integrated(test_mcp.Protocol):
    def test_contact_table_large_gate(self):
        from engine import panel_control as pc, formula as fm
        from engine.panel_links import local_influence
        from collections import Counter
        tree=fm.parse(' & '.join(['X%02d'%i for i in range(14)]+['~INHIBIT']))
        rows=[]
        pc.stage(Counter(),'COMMAND','SUPPLY','OUT',fm.normalize(tree),rows,'SET')
        good=pc.exhaustive('COMMAND','set',rows[::-1],'SUPPLY','OUT',tree)
        self.assertEqual((good['rows'],good['active'],good['failed']),(32768,1,0))
        self.assertEqual(bytes.fromhex(good['bitmap']).index(1),16383)
        self.assertTrue(local_influence(good,'INHIBIT'))
        # A normally-open bypass in parallel with the whole chain defeats the inhibit.
        rows.append(dict(left='OUT',right='SUPPLY',kind='no',drive='INHIBIT'))
        bad=pc.exhaustive('COMMAND','set',rows,'SUPPLY','OUT',tree)
        self.assertEqual(bad['failed'],16384)
        self.assertEqual(bad['counterexample']['inputs']['INHIBIT'],True)
        self.assertFalse(bad['counterexample']['expected'])
        self.assertTrue(bad['counterexample']['actual'])

    test_mcp_guardrails_and_reoptimize=None
    test_background_finishes_without_any_more_messages=None
    test_background_search_and_timed_replay=None

    def change(self,cmd,**args):
        state=self.project('inspect',section='impact')
        return self.project(cmd,parent=state['revision'],impact=state['impact'],note='Новая редакция',**args)

    def test_logic_success_cannot_erase_supply_failure(self):
        self.setup_check()
        data=self.tool('example',case='panel')
        self.project('panel_register',**data['register'])
        right=next(t for t in data['compose']['modules'][0]['modes']if t['id']=='RIGHT')
        right['values']['source_b']=8
        self.change('panel_compose',**data['compose'])
        result=self.project('compile')['summary']
        self.assertEqual(result['invalid_scenarios'],0)
        self.assertFalse(result['ac']['passed'])
        self.assertFalse(result['passed'])
        self.assertEqual(result['release']['decision'],'failed')

    def test_shipped_panel_example(self):
        self.setup_check()
        data=self.tool('example',case='panel')
        self.assertIn('timer_input',self.tool('catalog')['interfaces']['panel']['observations'])
        self.project('panel_register',**data['register'])
        for command in ('compose','bind','explore'):
            self.change('panel_'+command,**data[command])
        self.assertFalse(self.project('panel_preflight')['blocked'])
        summary=self.project('compile')['summary']
        self.assertTrue(summary['passed'],str(summary)[:700])
        self.assertEqual(summary['bank_paths'],2)
        self.assertEqual(summary['ac']['tried'],6)
        self.assertTrue(summary['ac']['consistent'])
        self.assertEqual(summary['ac']['invalid_paths'],0)
        self.assertEqual(summary['disconnect']['feeder_cuts']['views'],9)
        cuts=self.project('system',mode='isolate')['items']
        mains=self.project('system',mode='inlets')['items']
        self.assertEqual(len(mains),4)
        self.assertTrue(all(q['passed'] and len(q['poles'])==4 for q in mains))
        self.assertEqual({x['from_section'] for x in mains if x['role']=='tie'},{'A','B'})
        self.assertTrue(all(x['passed']for x in cuts))
        self.assertEqual({x['service']for x in cuts},{'LIGHT','HEAT1','HEAT2'})
        currents=self.project('system',mode='ac',limit=200)['items']
        line={x['pole']:x['amps']for x in currents if x['service']=='IN_A' and x['case']=='LEFT'}
        # Three balanced 10 A resistive branches plus two 0.25 A control sources on L1.
        self.assertEqual(line,{'L1':10.5,'L2':10.,'L3':10.,'N':.5})
        paths=self.project('system',mode='ac_paths')['items']
        self.assertEqual({x['phase']for x in paths if x['branch']=='HEAT2'},{'L3'})
        self.assertTrue(all(any('LINK.FAST'in k for k in p['edges'])
                            for r in paths if r['tie'] for p in r['poles']))
        root=self.project('progress',section='criteria')
        self.assertEqual(root['counts']['outcomes'],{'right':2})
        for variant in ('T10','T30'):
            view=self.project('evidence',req_id='TEMP',variant=variant)
            self.assertEqual(view['assessment']['failed'],['HEATING'])
            self.assertFalse(view['assessment']['accepted'])
        self.assertEqual(len(list(Path(self.dir.name).glob('*.my_e3'))),1)

    def start_fixture(self):
        self.setup_check()
        self.project('panel_register',**p0())
        mods=blocks()
        preview=self.change('panel_compose',modules=mods[:-1],draft=True)
        self.assertIn('LOW',preview['pending']['logic.ALARM'])
        self.project('compile',err=True)
        self.change('panel_compose',modules=mods[-1:])
        self.assertEqual(len(list(Path(self.dir.name).glob('*.my_e3'))),1)

    def test_original_before_register(self):
        from openpyxl import Workbook
        self.setup_check()
        folder=Path(self.dir.name)/'sources'
        folder.mkdir()
        book=Workbook()
        page=book.active
        page.title='Design'
        args=p0()
        src=args['source']
        criterion=args['criteria'][0]
        criterion['source']='owner.md'
        (folder/'owner.md').write_bytes(criterion['text'].encode())
        src['file']='owner.xlsx'
        page.append(['ID','Text'])
        page.append(['=HYPERLINK("#Design!B2","R01")',args['records'][0]['text']])
        page.append(['R02','outside'])
        file=folder/src['file']
        book.save(file)
        src['sha256']=sha256(file.read_bytes()).hexdigest()
        args['layout']=dict(header=1,columns=dict(id=1,text=2),titles=dict(id='ID',text='Text'),
                            criteria='verbatim')
        exact=args['records'][0]['text']
        args['records'][0]['text']+=' extra'
        self.assertIn('поле text',self.project('panel_register',err=True,**args))
        self.assertFalse(list(Path(self.dir.name).glob('*.my_e3')))
        args['records'][0]['text']=exact
        self.assertEqual(self.project('panel_register',**args)['source']['outside'],1)
        self.assertTrue(self.project('panel_source')['pinned'])
        (folder/'owner.md').write_bytes(b'changed')
        self.assertIn('SHA-256',self.project('panel_source',err=True))

    def test_feed_and_policy_scope(self):
        self.setup_check()
        spec=p0()
        spec['records'][0]['text']='Потребитель после ввода A. Резерв после ввода B. Только резерв допускается без местной защиты.'
        self.project('panel_register',**spec)
        items=blocks()[:3]
        items.append(dict(id='FEED',title='Питание',applies=['R01'],duties=[
            {'id':k,'class':'feeder','domain':'AC240','phase':'L1','zone':'A','refs':['R01'],
             'poles':2,'amps':6,'curve':'C','rcd':'NONE','title':k,'tag':k} for k in ('MAIN','RESERVE')]))
        self.change('panel_compose',modules=items)
        constraints=[
            dict(id='WORK',kind='feed_origin',service='MAIN',expected='A',quote='Потребитель после ввода A.'),
            dict(id='ALTERNATE',kind='feed_origin',service='RESERVE',expected='B',quote='Резерв после ввода B.'),
            dict(id='GUARD',kind='local_residual',exceptions=['RESERVE'],quote='Только резерв допускается без местной защиты.')]
        self.change('panel_bind',contracts=[dict(c,ref='R01',title=c['id'],use='condition')for c in constraints])
        result=self.project('compile')
        self.assertEqual(result['summary']['contracts']['blocking'],['ALTERNATE','GUARD'])
        record=self.project('panel_read',section='contract_results')['items'][0]
        self.assertEqual(len(record['result']['paths']),2)
        self.assertTrue(all(v['dead']for v in record['result']['cuts']))
        issue='contract_results.ALTERNATE'
        status=self.project('progress',section='retries',output=issue)['items'][0]
        self.assertFalse(status['policy_can_affect'])
        before=self.project('inspect')['revision']
        retry=self.change('optimize',settings=dict(seed=9),target=issue)
        self.assertEqual(retry['reason'],'fixed_inputs')
        self.assertEqual(self.project('inspect')['revision'],before)

    def test_deadline(self):
        self.start_fixture()
        self.assertTrue(self.project('compile')['summary']['passed'])
        one=self.project('evidence',req_id='SENSE')
        self.assertEqual(one['record']['id'],'SENSE')
        self.assertEqual(self.project('panel_read',section='responses')['items'][0]['margin_ms'],0)
        self.project('evidence',req_id='UNKNOWN',err=True)
        self.change('panel_propose',logic={'ALARM':dict(expr='LOW',refs=['SENSE'],delay_ms=21)})
        bad=self.project('compile')
        self.assertFalse(bad['summary']['passed'])
        check=self.project('panel_read',section='responses')['items'][0]
        self.assertEqual((check['result'],check['deadline']),('late_or_missing',21))
        self.assertEqual(self.project('evidence',req_id='SENSE',build_id=one['build'])['identity'],one['identity'])
        self.assertTrue(self.project('inspect',section='reviews')['total'])

    def test_explore_same_assembly(self):
        self.start_fixture()
        def option(delay):
            return dict(id='T'+str(delay),title=str(delay)+' мс',
                        logic={'ALARM':dict(expr='LOW',refs=['SENSE'],delay_ms=delay)})
        self.change('panel_propose',logic=option(21)['logic'])
        before=self.project('compile')
        self.assertFalse(before['summary']['passed'])
        spec=dict(options=[option(20),option(22),dict(option(20),id='COPY'),option(21)],
                  grid={'seed':[7]},target='properties.DEADLINE')
        self.change('panel_explore',options=[dict(option(20),pins=[])],err=True)
        self.change('panel_explore',options=[dict(option(20),settings=dict(limits={}))],err=True)
        self.assertEqual(self.change('panel_explore',preview=True,**spec)['distinct'],3)
        self.assertEqual(self.change('panel_explore',**spec)['revision'],before['revision']+1)
        built=self.project('compile')
        self.assertFalse(built['summary']['passed'])
        rows={q['id']:q for q in self.project('progress',section='variants')['items']}
        self.assertEqual([rows[k]['state']for k in ('COPY','T21','G001')],['duplicate','duplicate','unrelated'])
        self.assertIn('properties.DEADLINE',rows['T20']['recovered'])
        self.assertEqual(self.project('panel_read',variant='T20',section='responses')['items'][0]['margin_ms'],0)
        self.assertEqual(self.project('panel_read',section='responses')['items'][0]['result'],'late_or_missing')
        self.project('panel_read',section='trial.1',err=True)
        profiles={i:self.project('progress',variant=i)for i in ('T20','T22')}
        self.assertTrue(profiles['T20']['summary']['passed'])
        self.assertFalse(profiles['T22']['summary']['passed'])
        self.assertEqual(self.project('evidence',req_id='SENSE',variant='T20')['identity'],profiles['T20']['identity'])
        delta=self.project('compare',left=built['build'],right=built['build'],first='T22',second='T20')
        self.assertIn('properties.DEADLINE',delta['issues']['recovered'])
        self.assertTrue(self.project('verify')['replay'])
        self.change('panel_adopt',variant='T20',build_id=built['build'],identity=profiles['T22']['identity'],err=True)
        self.change('panel_adopt',variant='T22',build_id=built['build'],identity=profiles['T22']['identity'],err=True)
        chosen=self.change('panel_adopt',variant='T20',build_id=built['build'],identity=profiles['T20']['identity'])
        self.assertTrue(chosen['requires_build'])
        self.assertTrue(self.project('compile')['summary']['passed'])
        self.assertEqual(len(list(Path(self.dir.name).glob('*.my_e3'))),1)

    def test_project_study_retains_exact_inputs_only(self):
        self.start_fixture()
        def option(label,delay):
            return dict(id=label,title=label,
                        logic={'ALARM':dict(expr='LOW',refs=['SENSE'],delay_ms=delay)})
        self.change('panel_explore',options=[option('OLD',18),option('ME',21),option('REMOVE',22)])
        original=self.project('compile')
        self.change('panel_explore',options=[option('ME',23),option('SAME',18)])
        fresh=self.project('compile')
        self.assertNotEqual(original['identity'],fresh['identity'])
        self.assertEqual(fresh['reuse']['avoided']['model'],1)
        self.assertEqual(fresh['reuse']['avoided']['study_model'],1)
        self.assertEqual(self.project('panel_read',section='responses',variant='ME')['items'][0]['result'],'late_or_missing')
        self.project('panel_read',section='responses',variant='REMOVE',err=True)
        self.assertTrue(self.project('verify')['replay'])

    def test_saved_states_revalidate_an_unaffected_path_only(self):
        self.setup_check()
        self.project('panel_register',**p0())
        ref=['SENSE']
        def case(key,l):
            return dict(id=key,title=key,refs=ref,steps=[
                dict(t=0,set=dict(DC=True,L=False,R=False)),
                dict(t=1,set=dict(L=l)),dict(t=2,set=dict(L=False))],
                expect=[dict(t=2,expr='~GO')])
        block=dict(id='C',title='Управление',applies=ref,
            inputs={k:dict(title=k,kind='supply' if k=='DC' else 'button',domain='DC24',refs=ref)
                    for k in ('DC','L','R')},
            logic={'GO':dict(title='Ход',domain='DC24',role='command',expr='L & ~R',supply='DC',refs=ref)},
            scenarios=[case('IDLE',False),case('PULSE',True)])
        self.change('panel_compose',modules=[block])
        self.change('panel_explore',options=[dict(id='BOTH',title='Одновременный пуск',
                    logic={'GO':dict(expr='L & R',refs=ref)})])
        result=self.project('compile')
        evidence=result['reuse']['series']['BOTH']['scenario']
        # Both end in the same state. Only the second trajectory changes on the way.
        self.assertEqual((evidence['computed'],evidence['revalidated'],evidence['divergent']),(1,1,1))
        self.assertEqual(evidence['changed_paths'],['GO'])
        self.assertTrue(self.project('verify')['replay'])

    def test_history_before_synthesis(self):
        self.start_fixture()
        gate=self.project('panel_preflight')
        self.assertTrue('ALARM' in gate['requires_history'])
        self.assertFalse(gate['blocked'])
        conflict=dict(id='REQUIRED',title='Второй документ',applies=['SENSE'],
            scenarios=[dict(id='SECOND',title='Тот же вход, лишний отсчёт',refs=['SENSE'],
                steps=[dict(t=0,set=dict(LOW=False)),dict(t=1,set=dict(LOW=True)),dict(t=2,set=dict(LOW=True))],
                expect=[dict(t=21,expr='~ALARM')])])
        self.change('panel_compose',modules=[conflict])
        r=self.project('panel_preflight')
        self.assertTrue(r['blocked'])
        self.assertEqual(r['conflicts'][0]['kind'],'same_history')
        self.assertEqual(r['conflicts'][0]['t'],21)
        self.project('compile',err=True)

    def test_delay_counterfactual(self):
        self.setup_check()
        self.project('panel_register',**p0())
        mods=blocks()
        # The controller sees a real transition. There is no extra feed.
        mods[-2]['scenarios'][0]['steps']=[dict(t=t,set=dict(LOW=value)) for t,value in
                                          ((0,False),(1,True),(41,False))]
        self.change('panel_compose',modules=mods)
        a=self.project('compile')
        q=self.project('progress',section='links',output='ALARM')['items'][0]
        self.assertEqual(q['status'],'temporal')
        i=q['intervention']
        self.assertEqual((i['at_ms'],i['shifted_ms'],i['observed_at']),(1,2,21))
        self.assertEqual(i['state']['ALARM'],[1,0])
        self.assertEqual(a['summary']['interfaces_tested']['controlled'],1)
        self.assertTrue(a['summary']['passed'])

    def test_proposal(self):
        self.start_fixture()
        q=dict(id='D1',level=2,action='replace',target='SENSE',scope='whole',
               text='Дополнительная запись',reason='Уточнение',source='Design',edition='v2',locator='§3')
        self.change('panel_decide',changes=[q],err=True)
        self.change('panel_decide',changes=[dict(q,level=1,state='accepted')],err=True)
        self.change('panel_decide',changes=[dict(q,level=1)])
        self.assertEqual(self.project('inspect',section='decisions')['items'][0]['state'],'pending')
        self.assertEqual(self.project('inspect',section='requirements')['items'][-1],p0()['criteria'][0])
        self.change('panel_propose',logic={'ALARM':dict(expr='LOW',refs=['SENSE'],intent='LOW')},err=True)

    def test_bound_sensor_and_impact(self):
        self.setup_check()
        self.project('panel_register',**p0())
        mods=blocks()
        # Both field measurements avoid equality. Only the independent probe
        # checks the exact trip and return boundaries.
        mods[-2]['scenarios'][0]['steps'][-1]['set']['LOW']['value']=56
        self.change('panel_compose',modules=mods)
        pts=[dict(value=v,expected=expect) for v,expect in
             ((51,False),(50,False),(49,True),(54,True),(55,False))]
        pts.append(dict(valid=False,expected=True))
        crit=dict(id='SCALE',kind='sensor',ref='SENSE',quote='Ниже 50 Ом',title='Шкала',
                  input='LOW',use='condition',unit='Ом',samples=pts)
        self.change('panel_bind',contracts=[crit])
        a=self.project('compile')
        self.assertEqual(a['summary']['contracts']['matched'],1)
        self.assertEqual(self.project('system',mode='sensors')['items'][0]['samples'],4)
        self.change('panel_propose',sensors={'LOW':dict(refs=['SENSE'],state='verified')},err=True)
        u=self.change('panel_propose',sensors={'LOW':dict(refs=['SENSE'],inclusive=True)})
        self.assertIn('contracts.SCALE',u['affected']['dependent'])
        self.assertIn('logic.ALARM',u['affected']['dependent'])
        b=self.project('compile')['summary']
        self.assertEqual(b['contracts']['blocking'],['SCALE'])
        self.assertFalse(b['passed'])
        self.assertEqual(b['invalid_scenarios'],0)

    def test_scaled_signal_and_impossible_command(self):
        self.setup_check()
        self.project('panel_register',**p0())
        r=['SENSE']
        scale=dict(input_unit='mA',source='Table T',points=[dict(raw=4,value=0),dict(raw=20,value=100)])
        sensor=dict(title='Measurement',kind='analog',refs=r,unit='kPa',direction='outside',
                    lower=30,upper=70,hysteresis=5,calibration=scale,on_invalid=True)
        logic={'WARNING':dict(title='Discrepancy',role='alarm',behavior='threshold',expr='INLET',domain='DRY',refs=r),
               'OPEN':dict(title='Pulse',role='command',behavior='hold',release_ms=40,
                           pulse_ref='MINIMUM',expr='WARNING',reset='CANCEL',domain='DC24',refs=r)}
        measure=dict(id='MINIMUM',title='Minimum',refs=r,category='constraint',values=dict(LIMIT=40))
        events=[dict(t=i,set={'INLET':dict(value=v,unit='mA')})for i,v in enumerate([12,16,15,14,2])]
        events[0]['set']['CANCEL']=False
        scenario=dict(id='CHANGE',title='Off scale',refs=r,steps=events,
                      expect=[dict(t=i,expr=(''if v else '~')+'WARNING')for i,v in enumerate([0,1,1,0,1])])
        module=dict(id='PRESS',title='Pressure',applies=r,inputs={'INLET':sensor,'CANCEL':dict(
                    title='Cancel',kind='button',refs=r)},logic=logic,scenarios=[scenario],measures=[measure])
        self.change('panel_compose',modules=[module])
        a=self.project('panel_preflight')
        self.assertTrue(a['blocked'])
        self.assertEqual(a['conflicts'][0]['reserve'],0)
        self.change('panel_propose',logic={'OPEN':dict(refs=r,expr='WARNING',release_ms=41)})
        self.assertEqual(self.project('compile')['summary']['invalid_scenarios'],0)
        row=self.project('system',mode='sensors')['items'][0]
        self.assertEqual((row['samples'],row['invalid'],row['unit']),(4,1,'kPa'))
        values=self.project('panel_read',section='measurements')['items']
        self.assertEqual([x['value']for x in values],[50,75,68.75,62.5,None])
        self.change('panel_propose',sensors={'INLET':dict(refs=r,tolerance=25)})
        b=self.project('compile')
        self.assertGreater(b['summary']['analog_uncertain'],0)
        self.assertFalse(b['summary']['passed'])

    def test_control_power_continuity(self):
        self.setup_check()
        self.project('panel_register',**p0())
        r=['R01']
        dc=dict(id='CONTROL_SOURCE',title='Оперативное питание',refs=r,domain='DC24',phase='DC',
                zone='CONTROL',continuity=dict(states=['A','B'],steady_ma=300,peak_ma=1200,
                      peak_ms=50,low_v=22,high_v=26,ready_ms=40))
        dc['class']='dc_bank'
        common=dict(refs=r,require={},source='Illustrative input')
        unit=dict(common,id='PS',title='Блок',category='dc_source',
                  limits=dict(rated=24,input_v=240,current=1,peak_a=2,peak_ms=50,
                              low_v=23.7,high_v=24.5,make_ms=25))
        package=dict(id='BANK',title='Блоки питания',applies=r,resources=[unit],duties=[dc],
                      inputs={'ALIVE':dict(kind='supply',source='CONTROL',domain='DC24',title='Питание',refs=r)},
                      logic={'LED':dict(title='Работа',expr='ALIVE',supply='ALIVE',role='indicator',
                                        domain='DC24',refs=r)})
        first=test_panel.function('PRIMARY','A')
        first['duties'][0].update(domain='AC240',phase='L',poles=2)
        self.change('panel_compose',modules=[first,test_panel.function('SECONDARY','B'),package])
        bad=self.project('panel_preflight')
        self.assertTrue(bad['blocked'])
        self.assertIn('Нет развязки выходов',bad['conflicts'][0]['reasons'])
        self.project('compile',err=True)
        defs=[dict(common,id=name,category='dc_block',title='Развязка',
                limits=dict(rated=24,current=1,peak_a=1.5,peak_ms=t,loss_v=.4,blocking=True))
              for name,t in [('SHORT',49),('FITTING',50)]]
        self.change('panel_compose',modules=[dict(id='CARDS',title='Параметры',applies=r,resources=defs)])
        d=self.project('panel_preflight')['banks'][0]['selected']
        self.assertEqual((d['feeds'],d['block'],d['low_v']),('AB','FITTING',23.3))
        empty=self.project('compile')['summary']
        self.assertFalse(empty['passed'])
        self.assertEqual(empty['wiring']['tests'],0)
        findings={x['id'] for x in self.project('system',mode='diagnosis')['items']}
        self.assertIn('path_unobserved',findings)
        self.assertNotIn('logic_only',findings)
        test=dict(id='DARK',title='Пропадание и восстановление питания',refs=r,
                  steps=[dict(t=t,set={'ALIVE':v})for t,v in [(0,True),(45,False),(90,True)]],
                  expect=[dict(t=0,expr='LED'),dict(t=45,expr='~LED'),dict(t=90,expr='LED')])
        self.change('panel_compose',modules=[dict(id='BANK_TEST',title='Проверка лампы',applies=r,scenarios=[test])])
        ready=self.project('compile')['summary']
        self.assertGreaterEqual(ready['wiring']['tests'],2)
        self.assertEqual(ready['bank_paths'],2)
        self.assertTrue(ready['passed'],str(ready)[:600])
        state={x['id']:x['state']['ALIVE']for x in self.project('system',mode='supply')['items']}
        self.assertEqual(state,dict(normal=True,only_A=True,only_B=True,dark=False))
        outages=self.project('system',mode='outage')
        self.assertEqual(outages['total'],8)
        self.assertFalse([x for x in outages['items']if x['profile']=='normal' or x['unexpected']])
        for zone,entry in [('A','PRIMARY'),('B','SECONDARY')]:
            failures=[x for x in outages['items']if x['profile']=='only_'+zone]
            self.assertEqual({x['device']for x in failures},
                             {entry+'.CB',*('CONTROL_SOURCE.'+kind+'_'+zone for kind in ('IN','OR','PS'))})
            self.assertTrue(all(x['lost']==['ALIVE']for x in failures))
        self.assertEqual(len(self.project('panel_read',section='bank_paths')['items']),2)

    def test_select_timer_by_receiver_and_measure_its_trigger(self):
        self.setup_check()
        origin=p0()
        r=['SENSE']
        text='По фронту создать импульс 20 мс. Подтверждение через 16 мс.'
        origin['criteria'][0].update(text=text,sha256=sha256(text.encode()).hexdigest())
        self.project('panel_register',**origin)
        def device(k,mode,minimum,spread):
            spec=dict(model='TEST',dc=True,low_v=20,high_v=28,min_ms=minimum,release_ms=8,
                      ms=1,tolerance=0,open_ms=spread)
            return dict(id=k,article=k,category='time_unit',title=k,source='Synthetic counterexample',
                        behaviors=[mode],limits=spec,require={},refs=r)
        cards=[device('PULSE','hold',4,0),device('SLOW','ton',25,0),device('FIT','ton',3,1)]
        b=dict(title='Timing',supply='DC',domain='DC24',role='alarm',refs=r)
        f=dict(CALL=dict(b,expr='START',behavior='hold',release_ms=20,reset='CLEAR'),
               SEEN=dict(b,expr='CALL',behavior='ton',delay_ms=16))
        ins={k:dict(title=k,kind='supply' if k=='DC' else 'button',refs=r,domain='DC24')
             for k in ('DC','START','CLEAR')}
        case=dict(id='ONCE',title='Front',refs=r,steps=[
           dict(t=0,set=dict(DC=True,START=False,CLEAR=False)),dict(t=10,set=dict(START=True)),
           dict(t=12,set=dict(START=False))],expect=[dict(t=25,expr='CALL & ~SEEN'),
           dict(t=26,expr='CALL & SEEN'),dict(t=30,expr='~CALL & ~SEEN')])
        doc=dict(id='TIMERS',title='Coupled response',applies=r,inputs=ins,logic=f,resources=cards,scenarios=[case])
        self.change('panel_compose',modules=[doc])
        result=self.project('compile')['summary']
        self.assertEqual(result['invalid_scenarios'],0)
        pair=self.project('panel_read',section='timer_sets')['items'][0]
        self.assertTrue(pair['compatible'])
        self.assertEqual(pair['changed'],[dict(signal='SEEN',old='SLOW',new='FIT')])
        row=next(q for q in self.project('panel_read',section='timer_limits')['items'] if q['signal']=='CALL')
        self.assertEqual((row['shortest'],row['required'],row['failed']),(2,4,1))
        comparison=self.project('timing',mode='candidates',output='CALL')
        self.assertTrue(comparison['available'])
        selected,=[q for q in comparison['items'] if q['chosen']]
        self.assertEqual((selected['device'],selected['limits']['high_ms'],selected['status']),
                         ('PULSE',2,'conflict'))
        self.assertFalse(selected['physical_approval'])
        def find_in_tree(scope):
            branches=self.project('tree',output='CALL',scope=scope)['items']
            return [q for group in branches if group['stage']=='time'
                    for q in group['branches'] if q['name']=='PULSE']
        choice,=find_in_tree('selected')
        self.assertEqual(choice['input_check'],'conflict')
        self.assertEqual(find_in_tree('fail'),[choice])
        self.assertFalse(find_in_tree('pass'))
        self.assertNotEqual(result['release']['decision'],'model_only')

    def test_powered_timer_roles(self):
        self.setup_check()
        self.project('panel_register',**p0())
        r=['SENSE']
        base=dict(title='Исполнитель',refs=r,expr='START',reset='RESET',supply='DC',domain='DC24',role='alarm')
        logic={k:dict(base,behavior=v,delay_ms=5) for k,v in
               [('TAIL','tof'),('DEAD','watchdog'),('STABLE','qualify')]}
        logic['FRONT']=dict(base,behavior='edge')
        port=dict(id='CONSUMER',title='Смежный канал',refs=r,direction='through',owner='B',
                  medium='V',purpose='Только транзит',confirmed=False)
        logic['TAIL']['target']=port['id']
        steps=[dict(t=t,set=s)for t,s in ((0,{'START':False,'RESET':False,'DC':True}),
               (1,{'START':True}),(3,{'START':False}),(5,{'START':True}),(11,{'START':False}),
               (17,{'START':True}),(18,{'DC':False}),(19,{'DC':True}),(24,{'RESET':True}))]
        expect=[dict(t=t,expr=x)for t,x in ((1,'FRONT & TAIL & ~STABLE'),(2,'~FRONT'),
                (8,'TAIL & ~DEAD'),(10,'DEAD & STABLE'),(15,'TAIL & ~STABLE'),(16,'~TAIL'),
                (18,'~TAIL & ~FRONT'),(19,'~FRONT & TAIL'),(24,'~TAIL & ~DEAD & ~STABLE'))]
        doc=dict(id='TIMERS',applies=r,title='Выдержки',external=[port],logic=logic,
                 inputs={k:dict(title=k,kind='supply' if k=='DC' else 'button',refs=r,domain='DC24')
                         for k in ('DC','START','RESET')},
                 scenarios=[dict(id='CHECK',refs=r,title='Сброс',steps=steps,expect=expect)])
        self.change('panel_compose',modules=[doc],err=True)
        port.update(direction='out',expression='TAIL')
        self.change('panel_compose',modules=[doc])
        s=self.project('compile')['summary']
        self.assertEqual(s['invalid_scenarios'],0)
        self.assertEqual(s['cells']['cells'],4)
        self.assertEqual(s['cells']['selected'],0)
        self.assertTrue(s['cells']['passed'])
        self.assertFalse(self.project('panel_function',output='TAIL')['cells'][0]['backed'])

    def test_declared_limit_covers_one_exact_pair(self):
        self.setup_check()
        doc,mods,check=pair_example()
        self.project('panel_register',**doc)
        self.change('panel_compose',modules=mods)
        self.change('panel_bind',contracts=[check])
        result=self.project('compile')
        self.assertEqual(result['summary']['protection']['table_compared'],1)
        row=self.project('system',mode='pair_limits')['items'][0]
        self.assertEqual(row['margin_a'],400)
        self.assertTrue(row['passed'])
        self.assertFalse(row['physical_approval'])
        pair=self.project('system',mode='adjacent')['items'][0]
        self.assertTrue(pair['table_ok'])
        self.assertIsNone(pair['accepted'])
        self.assertTrue(self.project('system',mode='probes')['items'][0]['passed'])

    def test_grading_and_burden(self):
        self.setup_check()
        doc=p0()
        text='Compare the delay independently of trip order. Respect CT loop VA.'
        doc['criteria'][0].update(text=text,sha256=sha256(text.encode()).hexdigest())
        self.project('panel_register',**doc)
        r=['SENSE']
        incoming=test_panel.function('MAINS','A')
        incoming['duties'][0].update(domain='AC240',phase='L',poles=2,current_ratio='100/5 A')
        outgoing=dict(id='PUMP',title='Pump',refs=r,domain='AC240',zone='A',phase='L',poles=2,amps=16,curve='C')
        outgoing['class']='feeder'
        def measure(key,role,**kw):
            return dict(id=key,category=role,title=key,refs=r,values=kw,source='Fixture')
        def band(device,amps,trip,values):
            b=measure(device+'_BAND','time_band',DEVICE=device,IN_A=amps,IR_A=trip,MODEL='Artificial '+device)
            b['band']=[dict(a=a,min_ms=t,max_ms=t)for a,t in zip([100,1000],values)]
            return b
        up=band('MAINS',63,50,[100,1])
        down=band('PUMP',16,16,[60,6])
        case=measure('CHECK','grading_case',UP='MAINS',DOWN='PUMP',MIN_A=100,MAX_A=1000,GAP_MS=0)
        shorter=measure('SHORT','grading_case',UP='MAINS',DOWN='PUMP',MIN_A=100,MAX_A=120,GAP_MS=5)
        outside=measure('LONG','grading_case',UP='MAINS',DOWN='PUMP',MIN_A=100,MAX_A=1100,GAP_MS=0)
        loop=measure('READ','ct_loop',SERVICE='MAINS',CHANNEL=1,PHASE='L',PRIMARY_A=100,SECONDARY_A=5,
                     RATED_VA=3,METER_VA=1,LOOP_OHM=0.081)
        module=dict(id='MOTION',title='Pump',applies=r,duties=[outgoing],measures=[up,down,case,shorter,outside,loop])
        up['values']['IR_A']=49
        self.change('panel_compose',modules=[incoming,module],err=True)
        up['values']['IR_A']=50
        self.change('panel_compose',modules=[incoming,module])
        b=self.project('compile')
        self.assertFalse(b['summary']['passed'])
        rows={x['id']:x for x in self.project('system',mode='bands')['items']}
        self.assertIsNone(rows['LONG']['passed'])
        self.assertTrue(rows['SHORT']['passed'])
        self.assertTrue(rows['CHECK']['worst']['inside'])
        self.assertEqual(rows['CHECK']['worst']['margin_ms'],-9)
        ct=self.project('system',mode='ct')['items'][0]
        self.assertFalse(ct['passed'])
        self.assertEqual((ct['limit_ohm'],ct['reserve_va']),(0.08,-0.025))

    def test_closed_loop(self):
        self.setup_check()
        doc=p0()
        text='Trip overrides a pending make. Do not interpret open feedback as isolation.'
        doc['criteria'][0].update(text=text,sha256=sha256(text.encode()).hexdigest())
        self.project('panel_register',**doc)
        r=['SENSE']
        incoming=test_panel.function('MAINS','A')
        incoming['duties'][0].update(domain='AC240',phase='L',poles=2)
        outgoing=dict(id='PUMP',title='Pump',refs=r,domain='AC240',zone='A',phase='L',
                      poles=2,amps=16,curve='C',drive_resource='ACT')
        outgoing['class']='feeder'
        actuator=dict(id='ACT',title='Motor drive',refs=r,category='motor_drive',source='Bench',
                      require=dict(kind='pulse'),limits=dict(make_ms=10,open_ms=3,min_ms=5,coil_v=240,dc=False))
        inputs={n:dict(kind='button',title=n,refs=r)for n in ('GO','HALT')}
        inputs['POWER']=dict(kind='supply',source='A',domain='AC240',title='Power',refs=r)
        for k,role in [('READY','closed'),('IS_OPEN','open'),('GAP','full_gap'),('ENERGY','terminal_voltage')]:
            inputs[k]=dict(title=k,refs=r,sensing='PUMP',observe=role,kind='monitor' if k=='ENERGY' else 'feedback')
        logic={s:dict(title=s,refs=r,expr=expr,supply='POWER',role='command',strategy=op,
                      target='PUMP',domain='AC240')for s,op,expr in [('M_ON','close','GO'),('M_OFF','open','HALT')]}
        full=dict(id='FULL',title='Mechanical trip',refs=r,
                  steps=[dict(t=0,set=dict(GO=True,HALT=False)),dict(t=6,set=dict(GO=False)),dict(t=13,set=dict(HALT=True))],
                  field=[dict(t=0,live=['MAINS'],start_open=['PUMP']),dict(t=13,live=['MAINS'],welded=['PUMP'])],
                  expect=[dict(t=0,until=9,expr='GAP & ~ENERGY'),dict(t=10,expr='READY & ENERGY'),
                          dict(t=16,expr='IS_OPEN & ~GAP & ENERGY')])
        same=dict(id='SAME',title='Stop at deadline',refs=r,
                  steps=[dict(t=0,set=dict(GO=True,HALT=False)),dict(t=10,set=dict(HALT=True)),
                         dict(t=11,set=dict(HALT=False))],
                  field=[dict(t=0,live=['MAINS'],start_open=['PUMP'])],
                  expect=[dict(t=0,until=30,expr='IS_OPEN & ~ENERGY')])
        mod=dict(id='PLANT',title='Plant',applies=r,inputs=inputs,duties=[outgoing],
                 resources=[actuator],logic=logic,scenarios=[full,same])
        full['steps'][0]['set']['GAP']=True
        self.change('panel_compose',modules=[incoming,mod],err=True)
        del full['steps'][0]['set']['GAP']
        self.change('panel_compose',modules=[incoming,mod])
        b=self.project('compile')
        self.assertEqual(b['summary']['coupled_cases'],2)
        self.assertEqual(b['summary']['invalid_scenarios'],0)
        events=self.project('system',mode='motion',limit=50)['items']
        self.assertEqual([(x['t'],x['close'])for x in events if x['event']=='motion'],[(10,True),(16,False)])
        self.assertTrue(any(x.get('reason')=='priority'and x['t']==10 for x in events))

    def test_one_actuator_and_followers(self):
        self.setup_check()
        self.project('panel_register',**p0())
        r=['SENSE']
        primary=test_panel.function('GRID','A')
        primary['duties'][0].update(domain='AC240',phase='L',poles=2)
        card=dict(id='IP',title='Button',category='button',source='Fixture table',refs=r,
                  require=dict(groups=2),contact_sets=[dict(common='13',no='14'),dict(common='21',nc='14')])
        sensor=dict(title='Request',refs=r,kind='button',contact_resource='IP',
                    domain='DRY',contact_policy='closed_repeater')
        line=dict(title='Feed',refs=r,kind='supply',domain='AC240',source='A')
        logic={k:dict(title=k,role='alarm',supply='RAIL',expr='PUSH',refs=r,domain='AC240',critical=True)
               for k in ('OUT_A','OUT_B','OUT_C')}
        case=dict(id='PRESS',title='Contact and follower',refs=r,
                  steps=[dict(t=0,set=dict(PUSH=False,RAIL=True)),dict(t=20,set=dict(PUSH=True)),
                         dict(t=28,set=dict(RAIL=False))],
                  expect=[dict(t=0,expr='~OUT_A'),dict(t=20,expr='OUT_A & OUT_B & OUT_C'),
                          dict(t=28,expr='~OUT_A & ~OUT_B & ~OUT_C')])
        doc=dict(id='LOCAL',title='Local input',applies=r,resources=[card],logic=logic,
                 inputs=dict(PUSH=sensor,RAIL=line),scenarios=[case])
        self.change('panel_compose',modules=[primary,doc],err=True)
        card['contact_sets'][1]['nc']='22'
        self.change('panel_compose',modules=[primary,doc])
        b=self.project('compile')
        self.assertEqual(b['summary']['invalid_scenarios'],0)
        api=self.project('panel_read',section='input_demand')
        d=next(c for c in api['items'] if c['signal']=='PUSH')
        self.assertEqual(d['demand'],dict(nc=1,no=1))
        self.assertTrue(d['fits'])
        self.assertFalse(d['verified'])
        self.assertEqual(sorted(x['pins'][0]for x in d['uses']),[['13','14'],['21','22']])
        change=self.project('panel_fault',scope='input',part='PUSH',case='PRESS',at_ms=20)
        self.assertEqual(change['changed'],sorted(logic))
        self.assertEqual(change['changed_expectations'],1)
        self.assertEqual(len(change['follower_contacts']),2)
        self.assertFalse(change['items'][-1]['changes'])

    def test_one_head_with_independent_contact_blocks(self):
        self.setup_check()
        self.project('panel_register',**p0())
        r=['SENSE']
        primary=test_panel.function('GRID','A')
        primary['duties'][0].update(domain='AC240',phase='L',poles=2)
        key=dict(title='Request',refs=r,kind='button',domain='DRY',contact_capacity=dict(no=1,nc=3),
                 source='Fixture input schedule, line 1')
        line=dict(title='Feed',refs=r,kind='supply',domain='AC240',source='A')
        logic={k:dict(title=k,role='alarm',supply='RAIL',expr=e,refs=r,domain='AC240',critical=True)
               for k,e in [('CALL','PUSH'),('L1A','~PUSH'),('L2A','~PUSH'),('L3A','~PUSH')]}
        case=dict(id='PRESS',title='Four isolated contacts',refs=r,
                  steps=[dict(t=0,set=dict(PUSH=False,RAIL=True)),dict(t=20,set=dict(PUSH=True))],
                  expect=[dict(t=0,expr='~CALL & L1A & L2A & L3A'),
                          dict(t=20,expr='CALL & ~L1A & ~L2A & ~L3A')])
        doc=dict(id='LOCAL',title='Local input',applies=r,logic=logic,
                 inputs=dict(PUSH=key,RAIL=line),scenarios=[case])
        cfg=dict(family='3SU1',service='ordinary',refs=r,action='pressed_high',color='black')
        self.change('panel_compose',modules=[primary,doc],settings=dict(controls=dict(PUSH=dict(cfg,service='emergency'))),err=True)
        self.change('panel_compose',modules=[primary,doc],settings=dict(controls=dict(PUSH=cfg)))
        b=self.project('compile')
        self.assertEqual(b['summary']['invalid_scenarios'],0)
        row=self.project('panel_read',section='operator_assemblies')['items'][0]
        self.assertTrue(row['matched'] and row['terminals'])
        self.assertFalse(row['verified'] or row['physical_approval'])
        self.assertEqual(row['available'],dict(no=1,nc=3))
        self.assertEqual(len(set(row['assigned'])),4)
        self.assertEqual(len({v for slot in row['slots'] for v in slot['pins'] if v}),8)
        self.assertEqual(row['selection']['considered'],164)
        self.assertEqual(sum(p['quantity']for p in self.project('panel_read',section='operator_parts')['items']),5)

    def test_simultaneous_inputs_can_hide_an_earlier_start(self):
        self.setup_check()
        ledger=p0()
        text='Две заявки одновременно исключают пуск.'
        ledger['criteria']=[dict(id='MUTEX',text=text,source='Example',sha256=sha256(text.encode()).hexdigest())]
        self.project('panel_register',**ledger)
        ref=['MUTEX']
        block=dict(id='REQUEST',title='Сдвоенное управление',applies=ref,
            inputs={s:dict(title=s,kind='button',refs=ref)for s in ('LEFT','RIGHT','RESET')},
            logic={'RUN':dict(title='Пуск',domain='DC24',role='command',expr='LEFT & ~RIGHT',
                              behavior='hold',reset='RESET',release_ms=50,refs=ref)},
            scenarios=[dict(id='PAIR',title='Два фронта',refs=ref,
                steps=[dict(t=0,set=dict(LEFT=False,RIGHT=False)),dict(t=10,set=dict(LEFT=True,RIGHT=True))],
                expect=[dict(t=10,until=20,expr='~RUN')])])
        self.change('panel_compose',modules=[block])
        q=dict(kind='event_order',case='PAIR',input='LEFT',second='RIGHT',at_ms=10,until_ms=20,
               shift_ms=1,must='~RUN',id='SKEW',ref='MUTEX',quote=text,title='Опережение',use='condition')
        self.change('panel_bind',contracts=[dict(q,second='RESET')],err=True)
        self.change('panel_bind',contracts=[q])
        report=self.project('compile')['summary']
        self.assertEqual(report['invalid_scenarios'],0)
        self.assertFalse(report['passed'])
        row=self.project('system',mode='probes')['items'][0]['result']
        self.assertTrue(row['sensitive'])
        self.assertEqual(row['model'],'logic')
        self.assertTrue(row['orders'][1]['contrast']['same_inputs'])
        self.assertEqual([p['passed'] for p in row['orders']],[True,False,True])
        self.assertEqual(row['orders'][1]['reading']['t'],10)

    def test_same_past_and_formal_delay_have_distinct_evidence(self):
        self.setup_check()
        ledger=p0()
        text='Пускать сразу. Конкурирующая заявка запрещает пуск.'
        ledger['criteria']=[dict(id='ORDER',text=text,source='Training',sha256=sha256(text.encode()).hexdigest())]
        self.project('panel_register',**ledger)
        ref=['ORDER']
        block=dict(id='C',title='Выбор',applies=ref,
            inputs={k:dict(title=k,kind='supply' if k=='DC' else 'button',domain='DC24',refs=ref)for k in ('DC','L','R')},
            logic={'GO':dict(title='Ход',domain='DC24',role='command',expr='L & ~R',supply='DC',refs=ref)},
            scenarios=[dict(id='LEFT',title='Одиночное нажатие',refs=ref,
                steps=[dict(t=0,set=dict(DC=True,L=False,R=False)),dict(t=10,set=dict(L=True))],
                expect=[dict(t=0,expr='~GO'),dict(t=10,until=40,expr='GO')])])
        self.change('panel_compose',modules=[block])
        common=dict(case='LEFT',ref='ORDER',quote=text,output='GO')
        pair=dict(common,id='TWIN',kind='future_conflict',title='Два продолжения',
                  input='L',second='R',at_ms=10,shift_ms=2,min_exclusive_ms=5)
        span=dict(common,id='SPAN',kind='function_trace',title='Срок',origin='ORDER',
                  aspect='deadline',input='L',at_ms=10)
        self.change('panel_bind',contracts=[dict(span,origin_stamp='approved')],err=True)
        self.change('panel_bind',contracts=[pair,dict(pair,id='LATE',shift_ms=6),span])
        gate=dict(id='WAIT',title='Подтвердить',logic={'GO':dict(expr='ARMED',refs=ref,stages={'ARMED':
            dict(title='Запрос удержан',expr='L & ~R',behavior='ton',delay_ms=3)})})
        from copy import deepcopy
        illegal=deepcopy(gate)
        illegal['logic']['GO']['stages']['ARMED']['target']='DIRECT'
        self.change('panel_explore',options=[illegal],preview=True,err=True)
        self.change('panel_explore',options=[gate])
        self.project('compile')
        rows={r['id']:r for r in self.project('system',mode='probes')['items']}
        self.assertEqual(rows['TWIN']['result']['fit'],'unsat')
        reason=self.project('progress',section='retries',output='contract_results.TWIN')['items'][0]
        self.assertEqual(reason['category'],'conflict')
        self.assertEqual(reason['targets'],['GO'])
        self.assertEqual((reason['bounds']['latest'],reason['bounds']['earliest_tick']),(12,16))
        from engine.panel_campaign import unsuitable
        self.assertTrue(unsuitable(reason,gate,{'changed':['logic.GO'],'dependent':[]}))
        self.assertEqual(rows['LATE']['result']['fit'],'sat')
        self.assertTrue(rows['LATE']['passed'])
        self.assertIsNone(rows['SPAN']['passed'])
        self.assertEqual(rows['SPAN']['result']['available_ms'],0)
        trial=next(x for x in self.project('progress',section='variants')['items']if x['id']=='WAIT')
        self.assertEqual(trial['state'],'formal_conflict')
        self.assertEqual(trial['screen']['examples'][0]['t'],10)

    def test_high_at_start_is_not_a_new_edge(self):
        self.setup_check()
        self.project('panel_register',**p0())
        ref=['SENSE']
        msg=dict(id='SOURCE',title='Привод',applies=ref,
                 inputs={s:dict(title=s,kind='button',refs=ref)for s in ('GO','HALT')},
                 logic={'RUN':dict(title='Пуск',domain='DC24',role='command',expr='GO',behavior='hold',
                                   reset='HALT',release_ms=100,refs=ref)},
                 properties=[dict(id='WRONG',given='GO & ~HALT',must='RUN',title='Уровень достаточен',refs=ref)],
                 scenarios=[dict(id='POWER',title='Удержанная кнопка',refs=ref,
                                 steps=[dict(t=0,set={'GO':True}),dict(t=2,set={'GO':False}),dict(t=3,set={'GO':True})],
                                 expect=[dict(t=1,expr='~RUN'),dict(t=4,expr='RUN | ~RUN')])])
        self.change('panel_compose',modules=[msg])
        res=self.project('compile')
        self.assertFalse(res['summary']['passed'])
        self.assertEqual(res['summary']['invalid'],1)
        self.assertEqual(res['summary']['invalid_scenarios'],0)
        row=self.project('panel_read',section='functions')['items'][0]
        self.assertEqual(row['mentions'],2)
        self.assertEqual(list(row['checks']),['0'])

    def test_pulse_does_not_join_broken_segments(self):
        self.setup_check()
        self.project('panel_register',**p0())
        ref=['SENSE']
        def check(key,steps,until):
            return dict(id=key,title=key,refs=ref,steps=[dict(t=t,set={'GO':bool(v),'HALT':bool(h)})for t,v,h in steps],
                        expect=[dict(t=0,expr='~RUN'),dict(t=until,expr='~RUN')])
        module=dict(id='SOURCE',title='Импульс',applies=ref,
            inputs={n:dict(title=n,kind='button',refs=ref)for n in ('GO','HALT')},
            logic={'RUN':dict(title='Пуск',domain='DC24',role='command',expr='GO',behavior='hold',reset='HALT',release_ms=20,refs=ref)},
            scenarios=[check('QUIET',[(0,0,0)],30),check('FULL',[(0,0,0),(1,1,0)],25),
                       check('HALVES',[(0,0,0),(1,1,0),(11,0,1),(12,0,0),(13,1,0),(23,0,1)],31)])
        self.change('panel_compose',modules=[module])
        def pulse(key,case,lo):
            return dict(id=key,title=key,kind='pulse',output='RUN',cases=[case],min_exclusive_ms=lo,
                        quote='выдать сигнал',ref='SENSE')
        self.change('panel_bind',contracts=[pulse('BREAK','HALVES',15),pulse('GOOD','FULL',15),pulse('EDGE','FULL',20),
                                      dict(pulse('STOP','HALVES',15),unless='HALT')])
        self.change('panel_explore',options=[dict(id='D21',title='21 мс',
                    logic=dict(RUN=dict(expr='GO',release_ms=21,refs=ref)))])
        b=self.project('compile')
        rows={r['id']:r for r in self.project('panel_read',section='contract_results')['items']}
        self.assertEqual([rows[k]['passed']for k in ('BREAK','GOOD','EDGE','STOP')],[False,True,False,None])
        self.assertEqual([r['width_ms']for r in rows['BREAK']['result']['segments']],[10,10])
        self.assertEqual(b['reuse']['series']['D21']['scenario']['unaffected_clocks'],1)
        after={r['id']:r for r in self.project('panel_read',section='contract_results',variant='D21')['items']}
        self.assertTrue(after['EDGE']['passed'])
        self.assertTrue(self.project('verify')['replay'])

    def test_cold_job_is_not_a_new_build(self):
        import time
        self.start_fixture()
        saved=self.project('compile')
        self.project('start',revision=saved['revision'],verify_build=saved['build'],err=True)
        ticket=self.project('start',verify_build=saved['build'])
        self.assertEqual(ticket['identity'],saved['identity'])
        end=time.monotonic()+60
        while time.monotonic()<end:
            r=self.project('status',token=ticket['token'])
            if r['state']not in ('running','busy'):break
            time.sleep(.25)
        self.assertEqual(r['state'],'complete',str(r)[:350])
        result=r['outcome']
        self.assertTrue(result['proof_match'] and result['summary_match'] and result['replay'])
        self.assertTrue(result['current'] and result['fresh'])
        self.assertFalse(result['manufacturing'])
        self.assertEqual((r['operation'],r['build']),('verify',saved['build']))
        self.assertEqual(self.project('compile')['build'],saved['build'])

    def test_partial_build(self):
        import time
        self.start_fixture()
        ticket=self.project('start')
        end=time.monotonic()+30
        while time.monotonic()<end:
            status=self.project('status',token=ticket['token'])
            if status['state']!='running':
                break
            time.sleep(.15)
        self.assertEqual(status['state'],'complete',str(status)[:180])
        a=self.project('compile')
        self.assertEqual(status['build'],a['build'])
        self.assertTrue(a['reused_build'])
        verification=dict(id='TRIP',ref='SENSE',kind='observation',title='Отдельное требование к сигналу',
                          use='condition',quote='выдать сигнал',case='VAL',at_ms=21,until_ms=40,expr='ALARM')
        self.change('panel_bind',contracts=[dict(verification,quote='Совершенно другой источник')],err=True)
        self.change('panel_bind',contracts=[verification])
        revised=self.project('compile')
        self.assertEqual(revised['reuse']['avoided']['model'],1)
        self.assertEqual(revised['summary']['contracts']['matched'],1)
        self.assertEqual(self.project('evidence',req_id='SENSE')['proof']['level'],'contract')
        self.assertTrue(self.project('verify')['replay'])

    def test_first_check_and_scope(self):
        self.start_fixture()
        self.assertFalse(self.project('panel_preflight')['blocked'])
        base=self.project('compile')
        response=self.change('optimize',settings=dict(focus=['ALARM'],seed=31))
        self.assertEqual(response['delta']['changed']['region'],['ALARM'])
        self.assertEqual(self.project('inspect',section='impact')['regions']['ALARM'],dict(seed=31))
        self.assertIn('formula',{x['stage']for x in self.project('tree',output='ALARM')['items']})
        self.assertEqual(self.project('panel_function',output='ALARM')['formula']['expr'],'LOW')
        retry=self.change('optimize',settings=dict(focus=[],seed=0))
        self.assertTrue(retry['blocked'])
        self.assertEqual(retry['existing'],base['build'])
        challenge=dict(id='CONFLICT',title='Взаимоисключающие ожидания',applies=['SENSE'],
           scenarios=[dict(id='BOTH',title='Конфликт',refs=['SENSE'],steps=[dict(t=0,set={'LOW':False})],
                           expect=[dict(t=0,until=5,expr='~ALARM'),dict(t=3,expr='ALARM')])])
        self.change('panel_compose',modules=[challenge])
        self.assertEqual(self.project('panel_preflight')['conflicts'][0]['t'],3)
        self.project('compile',err=True)
        self.assertEqual(self.project('inspect',section='builds')['total'],2)
