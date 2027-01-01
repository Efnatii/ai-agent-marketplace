"""One pinned drawing board. Comparison data is restricted to explicitly selected builds."""
import base64,gzip,json
from hashlib import sha256
from .common import ROOT,home,stem,export_file,ensure
from . import atlas

def b64(content):return base64.b64encode(content).decode('ascii')
def pack(data):
    body=json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False,sort_keys=True).encode('utf-8')
    return b64(gzip.compress(body,compresslevel=3,mtime=0))
def processing(name,b):
    """Show execution costs separately. Never use job metadata for approval."""
    from . import storage as st
    origin=b.get('origin',b)
    if not origin.get('build') or not origin['summary'].get('study'):return {}
    with st.opened(name) as db:
        row=db.execute("SELECT token FROM attempt WHERE build=? AND revision=? AND state='complete' ORDER BY rowid LIMIT 1",
                       (origin['build'],origin['revision'])).fetchone()
        if not row:return {}
        job=st.status(db,row['token'])['progress'].get('outcome',{})
    if job.get('identity')!=origin['identity'] or job.get('engine')!=origin['engine'] or job.get('reused_build'):return {}
    # Only allowlisted numeric counters. No session identifiers, paths or logs.
    keep=('computed','reused','revalidated','unaffected_clocks','divergent','workers')
    report={}
    for label,groups in job.get('reuse',{}).get('series',{}).items():
        report[label]={key:{k:v for k,v in item.items() if k in keep and type(v) is int}
                       for key,item in groups.items() if key in ('rig','scenario')}
    return report


def sample_index(data):
    """An observed state may occur in several experiments under one frame id."""
    lookup={r['flags']:r['seq'] for r in data.get('frames',())}
    names=data.get('frame_signals',())
    if not names or not lookup:
        return {}
    out={}
    for run in data.get('scenarios',()):
        code=run['id']
        if not run.get('trace') or run['trace'][0]['t']!=0:
            continue
        if not run.get('equivalents',True) or run.get('uncertain'):
            continue
        values=dict.fromkeys(names,0)
        links=[]
        for item in run['trace']:
            values.update(item['delta'])
            key=bytes(int(values[k]) for k in names).hex()
            links.append([item['t'],lookup.get(key)])
        out[code]=dict(end=run['duration'],steps=links)
    return out


def frame_terms(data):
    """Observe the formal terms at a saved state, independently of the output latch.
    Do not infer the voltage, a command edge or mechanical completion from one bit.
    """
    from . import formula as F
    frames=data.get('frames') or ()
    names=data.get('frame_signals') or ()
    logic=data.get('logic') or {}
    if not frames or not isinstance(logic,dict) or not names:return {}
    index={name:i for i,name in enumerate(names)}
    # Packed columns also support repeated frame IDs in different scenarios.
    states=[bytes.fromhex(f['flags']) for f in frames]
    mask=(1<<len(states))-1
    columns={}
    def bits(key):
        if key not in columns:
            j=index[key]
            if any(j>=len(f) or f[j]not in (0,1) for f in states):raise KeyError(key)
            columns[key]=int(''.join('1' if f[j] else '0' for f in states),2)
        return columns[key]
    def vector(t):
        if isinstance(t,str):return bits(t)
        if t[0]=='!':return vector(t[1])^mask
        value=mask if t[0]=='&' else 0
        for child in t[1:]:
            b=vector(child)
            value=value&b if t[0]=='&' else value|b
        return value
    out={}
    for name,q in logic.items():
        terms={}
        for part in ('expr','required','reset','intent','admit'):
            if not q.get(part):continue
            try:
                tree=F.parse(q[part])
                value=vector(tree)
            except (ValueError,KeyError):
                continue
            terms[part]=dict(ids=sorted(F.names(tree)),levels=format(value,'0%db'%len(frames)))
        if terms:out[name]=terms
    return out


def drawing_terms(data):
    """Read the compiler grammar. Keep command, permissive and reset distinct."""
    from .formula import parse
    result={}
    for name,q in data.get('logic',{}).items():
        try:
            result[name]={k:parse(q[k]) for k in ('expr','required','reset') if q.get(k)}
        except ValueError:
            # An incomplete draft is still readable. Never synthesize a missing input.
            result[name]={}
    return result


def drawing_stencils():
    # Drawing dependencies only, also available with the optional catalogue switched off.
    keys=set(('breaker fuse coil contact_no contact_nc contact_co lamp earth_pe resistor '
              'g721_move_motor_dashed g721_move_manual5_dashed g721_move_manual8_dashed '
              'g721_move_manual13_dashed g721_sign_ac g721_sign_dc_alt g723_ct_i g723_fig1 '
              'g728_c g730_diode g737_converter g737_convert_dc g737_convert_rectifier '
              'g755_no g755_nc g755_switch g755_isolator g755_contactor_no g755_co g755_co_neutral '
              'g756_coil g756_u_low g756_slow_on g756_slow_off g767_diff g767_q_delta g767_q_diff').split())
    return {s['id']:{k:s[k] for k in ('id','title','box','draw','pins','code','source','table',
                                    'designation','page','ref_page','ref_status') if k in s}
            for s in atlas.pack('symbols')['symbols'] if s['id'] in keys}


def delivery(name,b):
    # Read historical context only for persisted base branches. Branches
    # have a different decision identity and must not inherit these counts.
    if not b.get('build') or b.get('variant') not in (None,'BASE') or 'trial_sources'not in b.get('results',{}):
        return None
    from . import storage as st
    from .panel_release import prior,counts,difference,contracts,equipment,issue
    from .panel_clock import report as time_report
    from .panel import engine_hash
    with st.opened(name) as conn:
        old=prior(conn,b)
        metrics=counts(b)
        jobs,estimate=time_report(conn,name,engine_hash())
        def receipt(r):
            return {k:r.get(k) for k in ('revision','build','kind','state','stage','seconds','checked',
                                         'replay','passed','failure','plugin','began','engine')}
        view=dict(counters=metrics,decision=issue(b,metrics),before=None,changes=None,engine=b.get('engine'),
                  costs=estimate,recent=[receipt(r) for r in jobs[:60]],
                  replay=next((receipt(r)for r in jobs if r.get('build')==b['build'] and
                           r['kind']=='verify' and r['state']=='complete'),None))
        if old is not None:
            compare=contracts(old,b)
            rows=compare.pop('items')
            changed=[{k:v for k,v in row.items()if k not in ('old_key','key')} for row in rows
                     if row['state']not in ('stable','open')]
            compare['items']=changed
            view.update(before=old['build'],earlier=counts(old),old_engine=old['engine'],checks=compare,
                        changes=difference(old,b),groups=[r for r in equipment(old,b) if r['changed']])
        return view


def contact_projection(modules,results):
    """Explain old input tables without asserting that their solver tested physical polarity."""
    from .panel_contact_facts import form_for
    m={'inputs':{k:v for t in modules for k,v in t.get('inputs',{}).items()},
       'resources':{q['id']:q for t in modules for q in t.get('resources',[])}}
    return {q['owner']:q['signal'] for q in results.get('input_mechanisms',())
            if q.get('owner') and 'sense' not in q and form_for(m,q['signal']).get('sense')=='released'}


def context(name,b):
    from .panel import engine_hash,state
    from .panel_trace import proof_for,assessment_index
    from .panel_regime import extra
    from .panel_qualification import proof_status
    from .panel_review import display as review_packet
    it=b['editor']['intent']
    _,ref,_,drift,_=state(name,b['revision'])
    from .activity import cursor
    active=cursor(name)
    from . import storage as st
    with st.opened(name) as conn:
        cold=st.cold_status(conn,b.get('build'),b['revision'])
    registry=it.get('registry',it)
    proof=proof_for(b) if b.get('build')else {}
    variants=[]
    if 'study' in b['results']:
        variants=[dict(id='BASE',title='Исходный вариант',n=0)]
        variants.extend({k:x[k] for k in ('id','title','n')}for x in b['results']['study']['choices']if x['state']=='computed')
    from . import PLUGIN_VERSION
    return dict(name=name,revision=b['revision'],build=b.get('build'),identity=b['identity'],engine=b.get('engine'),
        viewer_version=PLUGIN_VERSION,view_rules=b.get('_view_rules',{}),delivery=delivery(name,b),
        can_compare=bool(variants or b.get('_view_rules',{}).get('compare_builds')),
        sample_index=sample_index(b['results']),frame_terms=frame_terms(b['results']),drawing_terms=drawing_terms(b['results']),
        stencils=drawing_stencils(),historic_release=contact_projection(it.get('modules',()),b['results']),
        indications=[v['signal'] for v in b['results'].get('circuits',[]) if v.get('kind')=='indicator'],
        destinations=dict(samples=sorted({q['signal'] for q in b['results'].get('sample_intervals',[])}),
                          choices=sorted({key for q in b['results'].get('search_tree',[]) for key in q.get('targets',[])}),
                          memory=sorted({q['signal'] for q in b['results'].get('memory_paths',[]) if q.get('signal')})),
        variant=b.get('variant'),variants=variants,processing=processing(name,b),
        at=b['at'],project=active['project'],latest_build=active['build'],latest_revision=active['revision'],
        cold_read=cold,current=cold is not False and not drift and b.get('engine')==engine_hash() and state(name)[1]==ref and b.get('build')==active['build'],
        drift=drift,fingerprint=ref['fingerprint'],summary=b['summary'],
        proof=proof,assessment=assessment_index(proof,b['results'].get('contract_results',[])),
        records=registry['records'],criteria=registry['criteria']+extra(it),screening=it.get('screening'),
        operating=b['results'].get('operating_scope'),scope_source=(it.get('regime_log')or [None])[-1],
        # Project only verified names from the selected result, even before
        # the full current table has been loaded in the browser.
        dc_names=[{k:row[k] for k in ('device','converter_tag','tag_reference','duty','rating','limiter_tag','limiter_device')}
                  for row in (b['results'].get('service_currents') or {}).get('ratings',()) if row.get('converter_tag')],
        source=registry['source'],source_receipt=registry.get('source_receipt'),
        modules=it.get('modules',[]),parents=it.get('parents',[]),
        settings=it.get('settings',{}),frozen=it.get('frozen'),embedded=it.get('embedded',False),
        change_window=review_packet(name,b),witnesses=proof_status(b),decisions=it.get('decisions',[]),reviews=it.get('reviews',[]),review_log=it.get('review_log',[]),
        contracts=it.get('contracts',[]),regions=it.get('regions',{}),stages=sorted(b['results']),
        view_sizes={k:len(v) if isinstance(v,(dict,list)) else int(bool(v)) for k,v in b['results'].items()},
        branch_keys={v['signal']:list(v.get('branches') or ['SET']) for v in b['results'].get('circuits',[])},
        responses=any(x.get('response') for x in b['results'].get('interventions',[])),
        has_source_policy=bool((b['results'].get('decision_limits') or {}).get('source_policies')),
        study_views=_study_views(b['results'].get('study')),
        kind=it['kind'],draft=not b.get('build'))


def _study_views(study):
    if not study:
        return {}
    computed=[study.get('base')]+[q.get('metrics') for q in study.get('choices',[]) if q.get('state')=='computed']
    return dict(checks='ids' in (study.get('observations') or {}),
                principles=bool(study.get('principles',{}).get('target')),
                retention=any((q.get('screen') or {}).get('memory') for q in study.get('choices',[])),
                ranges=any(m and m.get('timing') for m in computed))


def template(model,parts,glyphs,hosted=False):
    ui=ROOT/'ui'
    tpl=(ui/'panel.html').read_text('utf8')
    code='\n'.join((ui/f).read_text('utf8')for f in ('cad-ink.js','cad-products.js','cad-picker.js','cad-library.js','panel.js','operating.js','placement.js','evidence.js','requirement-map.js','diagnostics.js','criterion-trace.js','supplies.js','protection.js','trials.js','decision-evidence.js','contact-ledger.js','grid-review.js','port-map.js','checkpoint.js','review-window.js','functional-routes.js','chronology.js','timerange.js','operators.js','statecost.js','acload.js','lineage.js','memory.js','drafting.js','junctions.js','role-signs.js','logic-field.js','bus-field.js','drafting-circuit.js','power-graph.js','pole-view.js','cad-observation.js','cad-tools.js','cad-marks.js','cad-controls.js','cad-resources.js','cad-readings.js','cad-permits.js','cad-sheets.js','interval-plot.js','compare-data.js','compare.js','origin.js','navigation.js','workspace.js'))
    style='\n'.join((ui/f).read_text('utf8')for f in ('panel.css','workspace.css','diagnostics.css','drafting.css','navigation.css','origin.css','cad-details.css','compare.css','cad-picker.css','cad-surface.css','operating.css','placement.css'))
    csp="'sha256-"+b64(sha256(code.encode('utf8')).digest())+"'"
    tpl=tpl.replace("script-src 'unsafe-inline'","script-src "+csp)
    if hosted:tpl=tpl.replace("connect-src 'none'","connect-src 'self'")
    for k,v in [('STYLE',style),('ICON',b64((ROOT/'assets/icon.svg').read_bytes())),
                ('MODEL',model),('PARTS',parts),('GLYPHS',glyphs),('CODE',code)]:
        token='@@'+k+'@@'
        ensure(tpl.count(token)==1,'Ошибка шаблона представления '+k)
        tpl=tpl.replace(token,v)
    return tpl.encode('utf8')


def assets(references):
    ensure(references in ('common','local','off'),'Недопустимый состав библиотек')
    return dict(parts=lambda:atlas.view(references=='local')['cards'] if references!='off'else [],
                glyphs=lambda:atlas.pack('symbols')['symbols']if references!='off'else [])


def view(name,b,references='common'):
    """The offline export is an explicit request. The hosted path never calls export_file."""
    model=context(name,b)
    if model['can_compare']:
        from .view_facts import comparison
        model['comparison']=comparison(name,b)
    # VerifiedResults holds independent, immutable payloads. Release SQLite
    # before unpacking all stages, compressing the UI and writing the file.
    from .storage import release_read
    release_read(name)
    model['data']=dict(b['results'])
    resources=assets(references)
    equipment=resources['parts']()
    glyphs=resources['glyphs']()
    blob=template(pack(model),pack(equipment),pack(glyphs))
    result=sha256(blob).hexdigest()
    filename=stem(name)+' · '+result[:10]+'.html'
    path=export_file(home()/filename,blob)
    issue=(model.get('delivery') or {}).get('decision',{})
    return dict({k:v for k,v in issue.items()if k!='manufacturing'},path=path,sha256=result,identity=b['identity'],current=model['current'],cold_read=model['cold_read'],revision=b['revision'],
                build=b['build'],size=len(blob),sections=len(model['data']),symbols=len(glyphs),cards=len(equipment),manufacturing=False,
                viewer_version=model['viewer_version'],view_rules=model['view_rules'])


def resolve(name,build_id=None,revision=None,token=None,variant=None,view_rules=None,**unused):
    b=_resolve(name,build_id,revision,token,variant)
    if view_rules is None:
        return b
    from .api import VIEW_RULES,validate
    validate(view_rules,VIEW_RULES)
    history=view_rules.get('compare_builds',[])
    if history:
        ensure(b.get('build') and b['editor']['intent'].get('kind')=='assembly',
               'Выберите рассчитанную сборку щита')
        ensure(len(set(history))==len(history) and b['build'] not in history,
               'В compare_builds укажите другие сборки без повторов')
        from .view_facts import pinned
        b=dict(b,_peers=pinned(name,history))
    modes=view_rules.get('power_order',['main','part','all'])
    ensure(len(set(modes))==3,'Укажите три разных вида щита — main, part, all')
    priorities=view_rules.get('first',[])
    ensure(len(set(priorities))==len(priorities),'Повтор назначения в first')
    duties={x['id'] for m in b['editor']['intent'].get('modules',[]) for x in m.get('duties',[])}
    refs=priorities+([view_rules['duty']] if 'duty' in view_rules else [])
    unknown=[x for x in refs if x not in duties]
    ensure(not unknown,'Нет назначения в выбранной редакции — '+', '.join(unknown))
    if 'signal' in view_rules:
        ensure(any(q['signal']==view_rules['signal'] for q in b['results'].get('circuits',[])),
               'Сохранённой цепи для этого сигнала нет')
    if 'control' in view_rules:
        ensure(b['results'].get('circuits') and b['results'].get('frames'),'Для вида схемы нужны цепи и кадры')
    if {'power_order','power_start','duty','first','sort'}.intersection(view_rules):
        ensure(duties and b['results'].get('network',{}).get('devices'),'В сборке нет силовой сети')
    # Only the projection is annotated. No change to signed inputs, results or cache keys.
    return dict(b,_view_rules=dict(view_rules))


def _resolve(name,build_id=None,revision=None,token=None,variant=None):
    from . import storage as st
    from .panel_reader import select
    from .panel import read
    ensure(sum(v is not None for v in (build_id,revision,token))<=1,'Укажите один номер сборки, редакции или запуска')
    if token:
        with st.opened(name)as db:
            job=st.status(db,token)
        if job['state']=='complete':build_id=job['build']
        else:revision=job['revision']
    if build_id:return select(dict(name=name,build_id=build_id,variant=variant))
    editor,ref=read(name,revision)
    with st.opened(name)as db:
        hit=db.execute('SELECT max(id) FROM build WHERE rev=?',(ref['revision'],)).fetchone()[0]
    if hit and not token:return select(dict(name=name,build_id=hit,variant=variant))
    ensure(not variant,'Нет рассчитанного варианта в этой редакции')
    orig=editor['intent']
    ensure(orig['kind'] in ('draft','assembly','registry'),'Для просмотра модуля используйте содержащую его сборку')
    modules=orig.get('modules',[])
    d={k:{n:q for m in modules for n,q in m.get(k,{}).items()}for k in ('logic','inputs')}
    d['signals']=d.pop('inputs')
    d['network']=dict(devices=[],arcs=[],ports=[],actions=[])
    d['scenarios']=[]
    return dict(editor=editor,revision=ref['revision'],identity=ref['fingerprint'],build=None,results=d,
                summary=dict(passed=False,manufacturing=False,job=job['state'] if token else None),
                proof={},at=editor['at'])


def prepare_view(name,references='common',**selector):
    """Signed result sections are decoded when the corresponding view is needed."""
    b=resolve(name,**selector)
    info=context(name,b)
    info.update(hosted=True,data={})
    parts=assets(references)
    core=('logic','signals','network','functions','findings','limit_checks','operating_limits','command_limits','timing_couplings',
          'function_map','module_progress','dependencies','contract_results','hardware_status','memory_paths','timer_screen')
    from functools import lru_cache
    from .panel_campaign import project
    if info['can_compare']:
        from .view_facts import comparison
        @lru_cache(maxsize=1)
        def compare():
            return comparison(name,b)
        parts['comparison']=compare
    @lru_cache(maxsize=3)
    def branch(variant):
        return b if b.get('variant')==variant else project(b,variant)
    def register(prefix,variant,keys):
        def get():return branch(variant)['results']
        parts[prefix+'model']=lambda:info if variant==b.get('variant') else dict(context(name,branch(variant)),hosted=True,data={},view_rules=info['view_rules'],can_compare=info['can_compare'])
        parts[prefix+'core']=lambda:{k:get()[k]for k in core if k in keys}
        parts[prefix+'details']=lambda:{k:get()[k]for k in keys if k not in core and k!='search_tree'}
        for k in keys:parts[prefix+'stage.'+k]=lambda k=k:get()[k]
    register('',b.get('variant'),info['stages'])
    for choice in info['variants']:
        i=choice['n']
        raw=b['origin']['results']
        keys=['study',*raw[f'trial.{i}']['stages']] if i else [s for s in raw if not s.startswith('trial.')]
        register(f'v.{i}.',choice['id'],keys)
    meta={k:info[k] for k in ('identity','revision','build','current','draft','view_rules','viewer_version')}
    meta.update((info.get('delivery') or {}).get('decision',{}))
    return dict(**meta,profile='panel',stages=len(b['results']),variant=b.get('variant')),template('served','served','served',True),parts
