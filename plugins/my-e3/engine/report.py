"""One self-contained offline reading copy. No command or file-write surface in HTML."""
from __future__ import annotations
from base64 import b64encode
from hashlib import sha256
from html import escape
from . import VERSION,access,ledger,library,projects,equipment,atlas
from .common import ROOT,canonical,ensure,export_file,home,stem
from . import storage as st


def _source(name,build_id,token,revision):
    ensure(sum(x is not None for x in (build_id,token,revision))<=1,
           'Укажите редакцию, номер сборки или токен по отдельности')
    if build_id is not None or token is not None:
        return access.target(name,build_id,token,selective=False)
    with st.opened(name) as db:
        st.integrity(db)
        ensure(st.version(db)!=1,'Импортируйте прежний проект для создания нового отчёта')
        row=st.revision(db,revision)
        rid=row['id']
        latest=st.latest(db)
        hit=db.execute('SELECT max(id) FROM build WHERE rev=?',(rid,)).fetchone()[0]
    if hit is not None:
        return access.target(name,hit,selective=False)
    m=ledger.prepare(row['intent'])
    issues,parents=projects.current_issues(row['intent'],m)
    if rid!=latest:
        issues.append(dict(reason='revision_advanced',area='project',text='Проект обновлён до редакции '+str(latest)))
    if not issues:
        issues.append(dict(reason='no_build',area='P4',text='Редакция ещё не рассчитана'))
    summary=dict(status='draft',candidates=[],options=m['options'],leader=None,unique=0,
                 costs=m['options']['objectives'],untried=0)
    return dict(editor=row,revision=rid,build=None,at=row['at'],identity=row['fingerprint'],
                latest=latest,partial=False,draft=True,issues=issues,parents=parents,current=False,
                summary=summary,deps={},proof={},results={})


def _history(db,row):
    # Only labels and metrics are needed to contrast older builds. Their identities
    # are verified against the input chain, bindings and dependency keys.
    result=[]
    for (idx,) in db.execute('SELECT id FROM build ORDER BY id DESC LIMIT 24'):
        record=st.build(db,idx,metadata_only=True)
        s=record['summary']
        v=next((q for q in s['candidates'] if q['id']==s['leader']),None)
        prior=record['editor']
        result.append(dict(id=idx,rev=record['revision'],at=record['at'],identity=record['identity'],
                    note=prior['note'],engine=record['engine'],state=s['status'],accepted=s.get('passed',0),
                    metrics=v['metrics'] if v else {},id_selected=s['leader'],goals=s['costs'],
                    formula=ledger.collect(prior['intent'])['logic'],coverage=s['coverage'],
                    progress={k:s.get('progress',{}).get(k,[])for k in
                              ('complete','requirements','problems','open')},
                    reused=sum(a[1]for a in record['deps'].values()),total=len(record['deps'])))
    return result


def payload(name,r,variant=None):
    row=r['editor']
    m=ledger.prepare(row['intent'])
    q=access.branch(r,variant,required=False)
    sources=m['history']
    with st.opened(name) as db:
        index=_history(db,row)
        impact=projects.impact(st.revision(db,row['parent'])['intent'],row['intent']) if row['parent'] else {}
    proposed=[k for k in m['pending']]
    control=dict(delta=impact,pending=proposed,parent=row['parent'],issues=m['issues'],
                 audit=row['intent']['audit'],successors=m['successors'],predecessors=m['predecessors'],
                 origin={x['id']:p['name'] for p in row['intent']['parents'] for section in ('requirements','changes')
                         for x in p['snapshot'][section]})
    return dict(name=stem(name),version=VERSION,revision=row['id'],editor=row['fingerprint'],
                note=row['note'],build=r['build'],at=r['at'],latest=r['latest'],current=r['current'],
                stale=r['issues'],partial=r.get('partial',False),draft=r.get('draft',False),control=control,
                identity=r['identity'],builds=index,
                selected=q['id'] if q else None,summary=r['summary'],results=dict(r['results']),proof=r['proof'],
                cache={k:v[1] for k,v in r['deps'].items()},parents=r.get('parents',[]),history=sources,
                active=list(m['active']),bindings=m['bindings'],logic=m['logic'],functions=m['functions'],
                inputs=m['inputs'],order=m['order'],supply=m['supply'],cards=m['lib'],recipes=m['recipes'],
                frozenCatalog=m['frozen_catalog'],
                sensors=sorted(m['bands']),timers=sorted(m['pulses']),selectors=m['selectors'],
                edges=m['edges'],pins=[{k:p[k]for k in ('name','revision','fingerprint')}for p in row['intent']['parents']])


def html(obj,references='common'):
    ui=ROOT/'ui'
    js='\n'.join((ui/k).read_text(encoding='utf8') for k in
                 ('core.js','symbols.js','equipment.js','junctions.js','circuit.js','tree.js','analysis.js','records.js','project.js','motion.js',
                  'review.js','reserve.js','engineering.js','cad-picker.js','cad-ink.js','cad-products.js','cad-library.js','cad-marks.js','cad-sheets.js','atlas.js','cad-small.js','canvas-views.js','origin.js','canvas.js','app.js'))
    css='\n'.join((ui/k).read_text(encoding='utf8') for k in ('theme.css','canvas.css','atlas.css','origin.css','cad-details.css','cad-picker.css','cad-small.css'))
    icon=(ROOT/'assets'/'icon.svg').read_text(encoding='utf8')
    code=b64encode(sha256(js.encode()).digest()).decode()
    raw=canonical(obj).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    title='MY E3 · '+obj['name']
    ports=escape(canonical(equipment.interfaces(obj['history'],obj['active'])))
    csp=("default-src 'none'; script-src 'sha256-"+code+"'; style-src 'unsafe-inline'; "
         "img-src data:; object-src 'none'; base-uri 'none'; form-action 'none'; connect-src 'none'")
    document=f'''<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<title>{escape(title)}</title><link rel="icon" href="data:image/svg+xml;base64,{b64encode(icon.encode()).decode()}">
<style>{css}</style></head><body>
<template id="emblem">{icon}</template>
<template id="equipment">{ports}</template>
<main id="studio" aria-label="MY E3"></main><div id="tip" hidden></div>
{atlas.inline(references)}
<noscript>Для работы с полотном MY E3 нужен JavaScript.</noscript>
<script id="evidence" type="application/json">{raw}</script><script>{js}</script></body></html>'''
    return document.encode('utf-8')


def render(name,build_id=None,variant=None,token=None,revision=None,references="common"):
    r=_source(name,build_id,token,revision)
    data=payload(name,r,variant)
    result=html(data,references)
    h=sha256(result).hexdigest()
    label='сборка '+str(r['build']) if r['build'] else 'редакция '+str(r['revision']) if data['draft'] else 'в работе'
    dest=home()/(stem(name)+' · '+label+' · '+h[:10]+'.html')
    return dict(path=export_file(dest,result),sha256=h,bytes=len(result),variant=data['selected'],
                references=references,partial=data['partial'],draft=data['draft'],**access.header(r))
