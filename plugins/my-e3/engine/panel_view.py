"""A single offline drawing board for a pinned compilation. Contains only data from the selected build."""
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


def context(name,b):
    from .panel import engine_hash,state
    from .panel_trace import proof_for,assessment_index
    it=b['editor']['intent']
    _,ref,_,drift,_=state(name,b['revision'])
    registry=it.get('registry',it)
    proof=proof_for(b) if b.get('build')else {}
    variants=[]
    if 'study' in b['results']:
        variants=[dict(id='BASE',title='Исходный вариант',n=0)]
        variants.extend({k:x[k] for k in ('id','title','n')}for x in b['results']['study']['choices']if x['state']=='computed')
    return dict(name=name,revision=b['revision'],build=b.get('build'),identity=b['identity'],engine=b.get('engine'),
        variant=b.get('variant'),variants=variants,processing=processing(name,b),
        at=b['at'],current=not drift and b.get('engine')==engine_hash() and state(name)[1]==ref,
        drift=drift,fingerprint=ref['fingerprint'],summary=b['summary'],
        proof=proof,assessment=assessment_index(proof,b['results'].get('contract_results',[])),
        records=registry['records'],criteria=registry['criteria'],
        source=registry['source'],source_receipt=registry.get('source_receipt'),
        modules=it.get('modules',[]),parents=it.get('parents',[]),
        settings=it.get('settings',{}),frozen=it.get('frozen'),embedded=it.get('embedded',False),
        decisions=it.get('decisions',[]),reviews=it.get('reviews',[]),review_log=it.get('review_log',[]),
        contracts=it.get('contracts',[]),regions=it.get('regions',{}),stages=sorted(b['results']),
        view_sizes={k:len(v) if isinstance(v,(dict,list)) else int(bool(v)) for k,v in b['results'].items()},
        branch_keys={v['signal']:list(v.get('branches') or ['SET']) for v in b['results'].get('circuits',[])},
        responses=any(x.get('response') for x in b['results'].get('interventions',[])),
        study_views=_study_views(b['results'].get('study')),
        kind=it['kind'],draft=not b.get('build'))


def _study_views(study):
    if not study:
        return {}
    computed=[study.get('base')]+[q.get('metrics') for q in study.get('choices',[]) if q.get('state')=='computed']
    return dict(checks='ids' in (study.get('observations') or {}),
                ranges=any(m and m.get('timing') for m in computed))


def template(model,parts,glyphs,hosted=False):
    ui=ROOT/'ui'
    tpl=(ui/'panel.html').read_text('utf8')
    code='\n'.join((ui/f).read_text('utf8')for f in ('panel.js','evidence.js','diagnostics.js','criterion-trace.js','supplies.js','protection.js','trials.js','timerange.js','operators.js','statecost.js','acload.js','lineage.js','memory.js','drafting.js','drafting-circuit.js','origin.js','navigation.js','workspace.js'))
    style='\n'.join((ui/f).read_text('utf8')for f in ('panel.css','workspace.css','diagnostics.css','drafting.css','navigation.css','origin.css'))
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
    model['data']=dict(b['results'])
    resources=assets(references)
    equipment=resources['parts']()
    glyphs=resources['glyphs']()
    blob=template(pack(model),pack(equipment),pack(glyphs))
    result=sha256(blob).hexdigest()
    filename=stem(name)+' · '+result[:10]+'.html'
    path=export_file(home()/filename,blob)
    return dict(path=path,sha256=result,identity=b['identity'],current=model['current'],revision=b['revision'],
                build=b['build'],size=len(blob),sections=len(model['data']),symbols=len(glyphs),cards=len(equipment),manufacturing=False)


def resolve(name,build_id=None,revision=None,token=None,variant=None,**unused):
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
    @lru_cache(maxsize=3)
    def branch(variant):
        return b if b.get('variant')==variant else project(b,variant)
    def register(prefix,variant,keys):
        def get():return branch(variant)['results']
        parts[prefix+'model']=lambda:info if variant==b.get('variant') else dict(context(name,branch(variant)),hosted=True,data={})
        parts[prefix+'core']=lambda:{k:get()[k]for k in core if k in keys}
        parts[prefix+'details']=lambda:{k:get()[k]for k in keys if k not in core and k!='search_tree'}
        for k in keys:parts[prefix+'stage.'+k]=lambda k=k:get()[k]
    register('',b.get('variant'),info['stages'])
    for choice in info['variants']:
        i=choice['n']
        raw=b['origin']['results']
        keys=['study',*raw[f'trial.{i}']['stages']] if i else [s for s in raw if not s.startswith('trial.')]
        register(f'v.{i}.',choice['id'],keys)
    meta={k:info[k] for k in ('identity','revision','build','current','draft')}
    return dict(**meta,profile='panel',stages=len(b['results']),variant=b.get('variant')),template('served','served','served',True),parts
