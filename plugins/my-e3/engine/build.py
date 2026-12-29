"""Build from immutable intent. Publication is one short SQLite transaction."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from hashlib import sha256
from multiprocessing import get_context
import sys

import setup_engine
from . import VERSION,ledger,matrix,projects,proof,recipes,storage as st
from .common import ROOT,canonical,digest,ensure,integer,loads,now
from . import acceptance,iteration


def engine_info():
    files=[ROOT/'engine'/f'{key}.py' for key in
           ('build','ledger','atlas','device_checks','equipment','trials','formal','proof','library','timer','formula','refine','recipes',
            'comparator','packing','continuity','dc','waves','matrix','common','projects','storage','synchrony','transfers','indication','sensors','separation','feasibility','acceptance','iteration','unit','switched')]
    files += [ROOT/'catalog.json',ROOT/'requirements.lock']
    sources={p.name:sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest() for p in files}
    sources['equipment.json.gz']=sha256((ROOT/'resources/equipment.json.gz').read_bytes()).hexdigest()
    data=dict(version=VERSION,packages=setup_engine.versions(),python='.'.join(map(str,sys.version_info[:2])),
              sources=digest(sources))
    return dict(data,id=digest(data))


def require_clean(intent):
    model=ledger.prepare(intent)
    errors,parents=projects.current_issues(intent,model)
    ensure(not errors,'Расчёт приостановлен. '+' / '.join(p['area']+' — '+p['text'] for p in errors[:8]))
    return model


def incoming(name,rev=None):
    meta,row=projects.read(name,rev)
    require_clean(row['intent'])
    with st.opened(name,True) as db:
        rev=row['id']
        ensure(st.revision(db,rev)['fingerprint']==row['fingerprint'],'Проект обновился до запуска')
        token=st.start(db,rev,dict(phase='queued',revision=rev,version=VERSION))
    return dict(name=name,token=token,revision=rev,started=now(),fingerprint=row['fingerprint'])


class Pipeline:
    def __init__(self,name,row,token=None,*,direct=False):
        self.name=name
        self.row=row
        self.token=token
        self.direct=direct
        self.m=ledger.prepare(row['intent']) if direct else require_clean(row['intent'])
        self.engine=engine_info()
        self.opt=self.m['options']
        self.data={}
        self.deps={}
        self.proof={}
        self.visited={}
        self.scheduled={}
        self.front={}
        self.pending={}
        self.pools={}
        self.tree=[]
        self.summary=dict(runtime=self.engine,revision=row['id'],status='running',candidates=self.tree,
                          options=self.opt,leader=None,unique=0,costs=self.opt['objectives'],untried=0,
                          mode='Модель сигнальных цепей 24 В DC')
        self.completed=set()
        self.profiles={}
        self.policy=None
        self.previous={}
        pin=row['intent'].get('baseline')
        if pin:
            with st.opened(name)as db:
                baseline=st.build(db,pin['build'],metadata_only=True)
            ensure(baseline['identity']==pin['identity'],'Подменена исходная сборка сравнения')
            self.summary['baseline']=dict(build=pin['build'],revision=baseline['revision'],
                                          identity=pin['identity'],same_engine=baseline['engine']==self.engine['id'])
            if baseline['engine']==self.engine['id']:
                self.previous=baseline['summary']

    def key(self,stage,inputs):
        return digest([self.engine['id'],stage,inputs])

    def lookup(self,stage,key):
        if stage in self.deps:
            ensure(self.deps[stage][0]==key,'Нарушена однозначность этапа '+stage)
            return self.data[stage]
        if not self.direct:
            with st.opened(self.name) as db:
                obj=st.cache_get(db,key,stage)
            if obj is not None:
                self.data[stage]=obj
                self.deps[stage]=[key,True]
                return obj
        return None

    def record(self,stage,key,obj):
        # Force identical JSON-native values before reuse or comparison.
        obj=loads(canonical(obj))
        if not self.direct:
            with st.opened(self.name,True) as db:
                st.cache_put(db,key,stage,obj)
        self.deps[stage]=[key,False]
        self.data[stage]=obj
        return obj

    def step(self,stage,inputs,fn):
        key=self.key(stage,inputs)
        saved=self.lookup(stage,key)
        return saved if saved is not None else self.record(stage,key,fn())

    def progress(self,phase):
        if not self.token:
            return
        outline={k:v for k,v in self.summary.items() if k!='candidates'}
        outline.update(candidates=[q for q in self.tree if q['id'] in self.completed])
        partial=dict(phase=phase,revision=self.row['id'],version=VERSION,completed=len(self.completed),
                     opened=len(self.tree),limit=self.opt['budget'],summary=outline,proof=self.proof,deps=self.deps)
        with st.opened(self.name,True) as db:
            st.update(db,self.token,partial)

    def initial(self):
        from . import feasibility,formal
        m=self.m
        logic={k:[v['expr'],sorted(v['refs'])]for k,v in m['logic'].items()}
        formal_input=[m['inputs'],m['selectors'],logic,m['order'],m['expected_order'],
                      {k:[v['expr'],v['ref']] for k,v in m['functions'].items()},m['guards'],m['mutex']]
        self.facts=self.step('formal',formal_input,lambda:formal.requirements(m))
        self.summary['states']=self.facts['count']
        self.policy=iteration.Policy(iteration.context(m,self.facts['rows']),self.previous.get('policy'))
        self.bands={}
        self.timing={}
        gate=self.step('feasibility',feasibility.key(m,self.facts,{},{}),
                       lambda:feasibility.analyze(m,self.facts,{},{}))
        self.summary['feasibility']=gate
        if not self.facts['ok'] or not gate['ok']:
            self.basic=proof.checks(m,self.facts,{},{},precheck=gate)
            self.proof=self.basic
            self.summary['initial_issues']=[k for k,v in self.basic.items() if v['state']=='failed']
            unknown=any(v.get('status')=='unknown'for v in self.facts['checks'])
            self.summary.update(status='unknown' if unknown else
                                'inconsistent' if not self.facts['ok'] else 'no_solution_in_search',
                                unique=0,attempts=0,passed=0,incomplete=unknown,stopped_before_search=True)
            self.progress('criteria')
            return False
        for n,s in sorted(m['bands'].items()):
            policy=self.opt['bands'].get(n,{})
            self.bands[n]=self.step('sensor.'+n,[s,policy],lambda:matrix.band(s,policy))
            ensure(self.bands[n]['ok']==gate['sensor_windows'][n]['ok'],
                   'Проверка области порогов разошлась с перебором канала '+n)
        for n,s in sorted(m['pulses'].items()):
            policy=self.opt['timer'].get(n)
            full=self.step('pool.'+n,s['limits'],lambda:matrix.timer_run(s['limits'],None,direct=self.direct))
            self.timing[n]=self.step('timer.'+n,[s,policy],lambda:matrix.select_timer(s,policy,full))
            ensure(self.timing[n]['passed']==gate['timer_windows'][n]['count'],
                   'Допустимая область времени разошлась с независимым перебором '+n)
        self.basic=proof.checks(m,self.facts,self.bands,self.timing)
        self.proof=self.basic
        self.summary['initial_issues']=[k for k,v in self.basic.items() if v['state']=='failed']
        self.progress('criteria')
        if any(not v['ok']for v in [*self.bands.values(),*self.timing.values()]):
            self.summary.update(status='no_solution_in_search',unique=0,passed=0,attempts=0,
                                incomplete=False,stopped_before_search=True,
                                feasibility=feasibility.analyze(m,self.facts,self.timing,self.bands))
            return False
        self.locals={}
        for out in m['order']:
            args=[m['logic'][out]['expr'],m['guards_by_output'][out],self.opt['passes']]
            self.locals[out]=self.step('function.'+out,args,lambda:recipes.recipes_for(*args))
        return True

    def decide(self,check,net):
        """Do not queue a third same-principle attempt before seeing the first two."""
        info=iteration.profiles(self.m,net)
        pid=check['id']
        self.profiles[pid]=info
        if self.pending:
            # Resolve suspected repeats in tree order. Unrelated implementations still
            # run in parallel. The decision never depends on which worker finishes first.
            pending=[c for c in self.tree if c['id'] in self.pending]
            check_keys={k for k in self.m['order'] if self.m['functions'][k]['role']!='alarm'}
            check_keys.update(x['output'] for x in self.m['settle']+self.m['guards'])
            check_keys.add('*')
            for name in sorted(check_keys):
                matches=[it for it in pending if it['id'] in self.pending and
                         self.profiles[it['id']][name]['logic']==info[name]['logic']]
                if not matches:continue
                identical=any(self.profiles[q['id']][name]['time']==info[name]['time'] for q in matches)
                known_issue=any((k['output']or '*')==name for k in self.policy.records)
                if identical or known_issue or len(matches)>=2:
                    for prior in matches:self.finish(prior)
        known=check['inputs'] in self.policy.archive
        check['decision']=self.policy.screen(check,info,known)
        if check['decision']['action']=='stop':
            decision=check['decision']
            check.update(state='skipped',issues=[dict(reason=decision['reason'],output=decision['output'],
                                                     previous=decision['previous'])])
            self.completed.add(pid)
            return False
        return True

    def carry_key(self):
        # Only a synthesis plan can be continued. Pin every choice that could
        # exclude its topology or components. A new priority can rank it afresh.
        keys=('catalog','products','families','max_per_signal','separate','passes')
        return digest([self.m[k] for k in ('logic','functions','order','hardware','guards','lib')]+
                      [{k:self.opt[k]for k in keys},'price' in self.opt['objectives']])

    def incumbent(self):
        saved=self.previous.get('last_good')
        if not saved:
            return None
        state=dict(previous=saved['id'],schema=saved['schema'],revision=saved['revision'])
        self.summary['carry']=state
        if self.opt['budget']<2:
            state.update(status='budget')
        elif saved['key']!=self.carry_key():
            state.update(status='rules_changed')
        elif saved['width']>min(self.opt['width_mm'],self.m['supply']['width_mm'])+1.e-7:
            state.update(status='width')
        else:
            # Recreate from a recipe, solve the resource problem and re-run every
            # affected check. No finished net is copied or edited by a caller.
            plan=loads(canonical(saved['plan']))
            plan.pop('parent',None)
            plan.pop('trigger',None)
            plan['origin']=saved['id']
            plan['id']='V'+digest(['incumbent',saved['schema']])[:14]
            state.update(status='checked',candidate=plan['id'])
            return plan
        return None

    def retain(self,leader):
        plan=dict(self.scheduled[leader['id']])
        plan.pop('origin',None)
        return dict(key=self.carry_key(),plan=plan,schema=leader['schema'],id=leader['id'],
                    revision=self.row['id'],width=leader['metrics']['width'])

    def submit(self,plan,pool):
        from . import packing,refine,trials
        # The coordination result belongs to the immutable stage cache.
        plan=dict(plan)
        pid=plan['id']
        check=dict(id=pid,tree_id=plan['tree_id'],methods=plan['methods'],branches=plan['branches'],
                   round=plan['round'],goals=plan['goals'],separate=plan['separate'],state='queued',
                   parent=plan.get('parent'),focus=plan.get('focus'),trigger=plan.get('trigger'),
                   narrow=plan.get('narrow',{}),issues=[],warnings=0,feeds=plan.get('feeds',{}),
                   margin_us=plan.get('edge_margin_us'),poles=plan.get('pool_by_contact',{}))
        self.tree.append(check)
        self.scheduled[pid]=plan
        prefix=digest([plan['tree_id'],plan['separate'],plan['goals'],check['narrow']])
        if 'origin' in plan:
            check['origin']=plan['origin']
            omit=list(plan.get('excluded',[]))
        else:
            omit=self.pools.setdefault(prefix,[])
            plan['excluded']=list(omit)
        config=refine.config(self.m,plan,omit)
        check['pack']='packing.'+pid
        result=self.step(check['pack'],config,lambda:packing.allocate(config))
        if 'origin' in plan:
            self.summary['carry']['identical']=result.get('schema')==self.summary['carry']['schema']
        if not result['ok']:
            check.update(state='unknown' if result['cause'] in ('unknown','size_limit')else 'rejected',
                         issues=[dict(reason=result['cause'])])
            self.completed.add(pid)
            return
        omit.append(result['slots'])
        net=result['net']
        audit=packing.audit(net,self.m,plan['separate'])
        ensure(all(d['code'] in config['codes'][d['drive']] for d in net['devices'].values()),
               'Решатель вернул запрещённое исполнение')
        ensure(all(net['devices'][q['relay']]['code'] in check['poles'][q['id']]
                   for q in net['contacts'] if q['id'] in check['poles']),'Неверно назначены задержки групп')
        shape=result['schema']
        ensure(digest(net)==shape,'Схема не совпадает с назначенными группами')
        check.update(schema=shape,audit=audit,metrics=result['metrics'])
        if shape in self.visited:
            check['same_as']=self.visited[shape]
            return
        rows=self.facts['rows']
        params=trials.stage_inputs(self.m,net,rows,self.timing,self.bands)
        check['inputs']=digest(params)
        if not self.decide(check,net):return
        self.visited[shape]=pid
        self.summary['unique']=len(self.visited)
        partial={}
        need={}
        labels={}
        for kind,payload in params.items():
            stage=kind+'.'+shape[:16]
            labels[kind]=stage
            key=self.key(stage,payload)
            value=self.lookup(stage,key)
            if value is None:
                need[kind]=[stage,key]
            else:
                partial[kind]=value
        check['stages']=labels
        future=None
        if need:
            keep={}
            if 'dc' in need and 'continuity' in partial:
                keep['continuity']=dict(normal=partial['continuity']['normal'])
            if 'matrix' in need and 'waves' in partial:
                keep['waves']=partial['waves']
            if 'separation' in need:
                for key in ('transfers','waves','pins','continuity'):
                    if key in partial:keep[key]=partial[key]
            if 'transfers' in need:
                for stage in ('continuity','pins','waves','dc'):
                    if stage in partial:
                        keep[stage]=partial[stage]
            arguments=(self.m,net,rows,self.timing,list(need),keep,self.bands)
            if pool:
                future=pool.submit(trials.check,*arguments)
            else:
                future=trials.check(*arguments)
        self.pending[pid]=[partial,need,future]

    def finish(self,check):
        from . import trials,unit
        pid=check['id']
        if pid in self.completed:
            return
        if 'same_as' in check:
            original=next(q for q in self.tree if q['id']==check['same_as'])
            ensure(original['id'] in self.completed,'Нет первичного испытания')
            check['decision']=dict(action='identical',previous=original['id'])
            for key in ('stages','state','issues','warnings','unverified','proof','summary','metrics','progress','verified_functions'):
                check[key]=original[key]
            self.completed.add(pid)
            return
        partial,need,future=self.pending.pop(pid)
        if need:
            result=future.result() if hasattr(future,'result') else future
            for k,(stage,key) in need.items():
                partial[k]=self.record(stage,key,result[k])
        circuit=self.data[check['pack']]
        issues=trials.fault_list(partial)
        separate={}
        for name in self.m['order']:
            bench=unit.cut(self.m,circuit['net'],self.facts['rows'],name)
            label='unit.'+name+'.'+digest(bench)[:16]
            logged=self.step(label,bench,lambda:unit.bench(bench))
            separate[name]={k:v for k,v in logged.items() if k not in ('traces','issues')}
            separate[name]['stage']=label
            issues.extend(logged['issues'])
        partial['units']=dict(ok=all(v['ok'] for v in separate.values()),by_name=separate)
        tests=proof.checks(self.m,self.facts,self.bands,self.timing,circuit,partial)
        unverified=[k for k,v in tests.items() if v['state']=='open']
        failed=[k for k,v in tests.items() if v['state']=='failed']
        issues.extend(dict(reason='criterion',ref=k)for k in failed)
        i='proof.'+check['schema'][:16]
        self.step(i,tests,lambda:tests)
        ok=all(s['ok']for s in partial.values()) and not failed
        state=('open' if unverified else 'passed') if ok else 'rejected'
        w=partial['waves']
        diag=dict(inputs=self.facts['count'],contacts=circuit['metrics']['contacts'],
                  states=len(partial['continuity']['normal']),faults=partial['continuity']['tests'],
                  dc=partial['dc']['points'],wave_cases=len(w['cases']),traces=w['tests'],
                  timing_violations=w['violations'],transfers=partial['transfers']['count'],required=partial['transfers']['total'])
        if partial['transfers']['state']=='partial' or not w['full_corners']:
            state='unknown'
        notes=(w['startup_notes'] if partial['transfers']['state']=='complete' else w['warning_count'])
        notes+=partial['transfers']['warning_count']
        check['metrics']=dict(check['metrics'],warnings=notes)
        check.update(state=state,proof=i,issues=issues,warnings=notes,
                     unverified=unverified,summary=diag)
        measured=acceptance.progress(self.m,pid,partial,tests,circuit['net'])
        ensure(not measured['broken'],'Не удалось проверить физические границы функций')
        ensure(state!='passed' or measured['total']==measured['count'],'Пропущен контроль взаимодействия')
        progress_stage='progress.'+check['schema'][:16]
        self.step(progress_stage,measured,lambda:measured)
        check.update(progress=progress_stage,verified_functions=measured['count'])
        previous=next((x for x in self.tree if x['id']==check.get('parent') and x.get('progress')),None)
        origin=self.data[previous['progress']] if previous else self.previous.get('progress')
        check['delta']=acceptance.delta(origin,measured)
        check['observations']=self.policy.observe(check,self.profiles[pid],iteration.observations(self.m,partial))
        self.completed.add(pid)
        if not self.summary.get('example') or state=='passed':
            self.summary['example']=pid
            self.proof=tests

    def run_batch(self,plans,pool,phase):
        # Consume in stable order. Worker completion order must not change the ranking.
        batch=[]
        for task in plans:
            if task['id'] in self.scheduled:
                continue
            if len(self.tree)>=self.opt['budget']:
                self.summary['untried']+=1
                continue
            self.submit(task,pool)
            batch.append(self.tree[-1])
            self.progress(phase)
        for check in batch:
            self.finish(check)
            self.progress(phase)
        return batch

    def compute(self):
        if 'last_good' in self.previous:
            self.summary['last_good']=self.previous['last_good']
        self.progress('start')
        if self.initial():
            from . import synchrony,refine,indication
            roots,info=recipes.requests(self.m,self.locals)
            opt=self.opt
            self.summary.update(search=info,workers=opt['workers'])
            budget=opt['budget']
            can_refine=any(x in opt['passes'] for x in ('feedback','balance','cascade','synchronize','substitute'))
            # Inspect primary options first, reserving space for a data-driven repair.
            n=min(len(roots),max(1,min(5,budget//2))) if can_refine else len(roots)
            workers=min(opt['workers'],budget)
            factory=(ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn'))
                     if workers>1 and not self.direct else nullcontext(None))
            with factory as pool:
                prior=self.incumbent()
                if prior:
                    self.run_batch([prior],pool,'incumbent')
                    n=min(n,budget-1)
                early=self.run_batch(roots[:n],pool,'analysis')
                repairs=[]
                fingerprints=set()
                if can_refine:
                    # A policy cut can suppress the simulation, never the search
                    # for an alternative principle based on the original logic.
                    first=next((q for q in early if q.get('stages')),None) or next(
                         (q for q in early if q.get('schema')),early[0] if early else None)
                    if first and any(k in opt['passes'] for k in ('synchronize','cascade')):
                        root=self.scheduled[first['id']]
                        trigger=first['issues'][0] if first['issues'] else dict(reason='extra_pass')
                        data=[root,trigger,self.m['lib'],self.m['hardware'],opt,self.m['logic'],self.m['order'],
                              self.m['functions'],self.m['successors'],self.m['separation']]
                        groups=self.step('coordination',data,lambda:synchrony.proposals(self.m,root,trigger))
                        repairs.extend(groups['items'])
                        self.summary['coordination']=groups['log']
                    for q in early:
                        if not q.get('stages') or q['state']!='rejected' or q.get('same_as'):
                            continue
                        plan=self.scheduled[q['id']]
                        keys=q['stages']
                        if not self.data[keys['continuity']]['ok']:
                            continue
                        obs=self.data[keys['waves']]
                        for refined in refine.propose(self.m,plan,obs,self.facts['rows']):
                            if refined['id'] not in fingerprints:
                                fingerprints.add(refined['id'])
                                repairs.append(refined)
                self.summary['refinements']=len(repairs)
                reserve=5 if 'opposite' in opt['passes'] else 2
                head=repairs[:max(0,budget-len(self.tree)-reserve)] if 'quiet' in opt['passes'] and budget>=10 else repairs
                self.run_batch(head,pool,'refining')
                working=proof.ranking(self.m,self.tree)
                if working is None and 'opposite' in opt['passes']:
                    # A conservative current bound left open can be a starting point,
                    # never a passing result. Try a different physical principle.
                    def supply_only(q):
                        # A device may depend on the very same current bound.
                        # Coalesce this cause for routing, never for acceptance.
                        ref=self.m['supply']['ref']
                        pending=set(q['unverified'])
                        if ref not in pending:
                            return False
                        proof_rows=self.data[q['proof']]
                        for key in pending-{ref}:
                            evidence=proof_rows[key]['evidence']
                            if not (evidence.get('role')=='dc_source' and evidence.get('selected')
                                    and evidence.get('inputs',{}).get('bound_status')=='open'):
                                return False
                        return True
                    unresolved=[q for q in self.tree if q['state']=='open' and not q.get('same_as')
                                and q.get('stages') and supply_only(q)]
                    working=min(unresolved,key=lambda c:(c['warnings'],c['metrics']['coil_ma'],c['id']),default=None)
                if working and 'quiet' in opt['passes']:
                    trial=self.data[working['stages']['transfers']]
                    extras=indication.reduce(self.m,self.scheduled[working['id']],working,trial)
                    self.summary['extra_attempts']=len(extras)
                    self.run_batch(extras,pool,'indication')
                self.run_batch(repairs+roots[n:],pool,'optimization')
            leader=proof.ranking(self.m,self.tree)
            winners=sum(q['state']=='passed' and 'same_as' not in q for q in self.tree)
            self.summary['passed']=winners
            self.summary['attempts']=len(self.tree)
            if leader:
                self.proof=self.data[leader['proof']]
                self.summary['last_good']=self.retain(leader)
                self.summary.update(status='passed',leader=leader['id'],example=leader['id'])
            else:
                state='open' if any(q['state']=='open' for q in self.tree) else 'no_solution_in_search'
                self.summary.update(status=state)
                best=max((q for q in self.tree if 'progress' in q),
                         key=lambda q:(q['state']=='open',q['verified_functions'],q['summary']['transfers'],-len(q['issues'])),default=None)
                if best:
                    self.summary['example']=best['id']
                    self.proof=self.data[best['proof']]
            self.summary['incomplete']=bool(info['limited'] or self.summary['untried'] or
                    any(q['state']=='unknown' for q in self.tree) or any(v['omitted'] for v in self.locals.values()))
        self.summary['policy']=self.policy.summary()
        sample=next((x for x in self.tree if x['id']==self.summary.get('example') and x.get('progress')),None)
        self.summary['progress']=(self.data[sample['progress']] if sample else
                                  acceptance.incomplete(self.m,self.proof))
        self.summary['delta']=acceptance.delta(self.previous.get('progress'),self.summary['progress'])
        if self.policy.cut:self.summary['incomplete']=True
        ensure(set(self.m['active'])==set(self.proof),'Потеряны основания')
        self.summary['coverage']={s:sum(q['state']==s for q in self.proof.values())for s in ('passed','failed','open')}
        self.summary['evidence_for']=self.summary.get('example')
        self.summary['result_stamp']=digest([self.row['fingerprint'],self.summary,self.proof,
                                              {k:digest(v) for k,v in self.data.items()}])
        return self

    def save(self):
        ensure(not self.direct,'Повторная проверка не меняет проект')
        self.progress('saving')
        # A project may advance while its old immutable revision is being simulated.
        require_clean(self.row['intent'])
        with st.opened(self.name,True) as db:
            rev=self.row['id']
            ensure(st.revision(db,rev)['fingerprint']==self.row['fingerprint'],'Изменился вход проекта')
            i=st.store_build(db,rev,self.engine['id'],self.summary,self.proof,self.deps)
            summary=self.summary
            current=rev==st.latest(db)
            response=dict(name=self.name,revision=rev,token=self.token,build=i,current=current,
                          status=summary['status'],leader=summary['leader'],unique=summary['unique'],
                          passed=summary.get('passed',0),attempts=summary.get('attempts',0),
                          stopped_before_search=summary.get('stopped_before_search',False),
                          conflicts=summary.get('feasibility',{}).get('conflicts',[]),
                          functions=summary.get('progress',{}).get('complete',[]),total_functions=len(self.m['order']),
                          skipped=len(summary['policy']['stopped']),delta=summary.get('delta'),
                          coverage=summary['coverage'],stamp=summary['result_stamp'],artifacts=len(self.deps),
                          reused=sum(v[1] for v in self.deps.values()))
            st.update(db,self.token,dict(phase='finished',outcome=response),'complete',i)
        with st.opened(self.name) as db:
            saved=st.build(db,i)
            ensure(saved['summary']==loads(canonical(summary)) and saved['proof']==loads(canonical(self.proof)),
                   'Контроль после открытия не пройден')
        return response


def execute(task):
    name=task['name']
    try:
        meta,row=projects.read(name,task['revision'])
        ensure(task['fingerprint']==row['fingerprint'],'Сменилась редакция при старте')
        return Pipeline(name,row,task['token']).compute().save()
    except BaseException as exc:
        with st.opened(name,True) as db:
            last=st.status(db,task['token'])
            if last['state']=='running':
                st.update(db,task['token'],dict(last['progress'],phase='error',error=str(exc)[:800]),'error')
        raise


def compile_project(name,revision=None):
    return execute(incoming(name,revision))


def read_build(name,build_id=None,revision=None,*,selective=False):
    with st.opened(name)as db:
        st.integrity(db)
        old=st.build(db,build_id,revision,selective=selective)
        current=st.latest(db)
    model=ledger.prepare(old['editor']['intent'])
    issues,parents=projects.current_issues(old['editor']['intent'],model)
    if old['revision']!=current:
        issues.append(dict(reason='revision_advanced',area='project',text='Уже существует редакция '+str(current)))
    if old['engine']!=engine_info()['id']:
        issues.append(dict(reason='engine_changed',area='engine',text='Версия расчёта изменилась. Повторите сборку.'))
    return dict(old,issues=issues,current=not issues,parents=parents,latest=current)


def verify(name,build_id=None):
    old=read_build(name,build_id)
    ensure(old['engine']==engine_info()['id'],'Нужна исходная версия расчётного ядра или новая сборка')
    new=Pipeline(name,old['editor'],direct=True).compute()
    expected={k:v[0] for k,v in new.deps.items()}
    saved={k:v[0] for k,v in old['deps'].items()}
    keys=set(new.data)|set(old['results'])
    diffs=[k for k in sorted(keys) if k not in new.data or k not in old['results'] or
           digest(new.data[k])!=digest(old['results'][k])]
    if digest(new.summary)!=digest(old['summary']):
        diffs.append('summary')
    if digest(new.proof)!=digest(old['proof']):
        diffs.append('proof')
    if expected!=saved:
        diffs.append('dependencies')
    return dict(name=name,revision=old['revision'],build=old['build'],match=not diffs,
                current=old['current'],issues=old['issues'],stages=len(keys),changed=diffs,
                engineering=new.summary['status'],leader=new.summary['leader'],
                stamp=new.summary['result_stamp'],verified=not diffs and old['current'] and new.summary['status']=='passed')
