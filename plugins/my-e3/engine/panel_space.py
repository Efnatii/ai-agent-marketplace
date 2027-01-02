"""Dimensional study attached to a revision. Millimetres in a common XYZ frame.

Only reference geometry is a user input. Placement of the synthesized devices,
new strips, and assignment to ducts are compiler results. No result here grants
manufacturing approval or replaces a source drawing.
"""
from collections import Counter
import json
import re

from .common import ROOT,digest,ensure,fields,string,number

FEATURES=('fixed','service','legacy','rail','backing','duct','nonservice')
PLANES=('plate','door','back','side','over')
BOUNDS=dict(edge=(0,250),headroom=(0,500),exit=(0,200),rail=(0,40),
            wire_od=(.2,100),fill=(.01,1),wall=(0,15),separation=(0,100),
            channel=(8,160),reach=(0,500),door_margin=(0,500),over_gap=(0,500))


def bounds(box,n):
    ensure(type(box)is list and len(box)==n*2,'Неверный размер габарита')
    for x in box:number(x,-100000,100000)
    ensure(all(box[i]<box[i+n] for i in range(n)),'Нулевая толщина или переставленные координаты')


def valid(spec,contracts):
    fields(spec,('contract','source','sha256','unit','faces','obstacles','assumptions'))
    string(spec['source'],1400)
    ensure(type(spec['sha256'])is str and re.fullmatch('[0-9a-f]{64}',spec['sha256']),'Укажите SHA-256 исходника')
    ensure(spec['unit']=='mm','Геометрия должна быть в миллиметрах')
    ensure(any(c.get('kind')=='mount_span' and c['id']==spec['contract'] and
               spec['sha256'] in c.get('rails_source','') for c in contracts),
           'Источник геометрии не совпадает с закреплённым исходником монтажа')
    opts=spec['assumptions']
    fields(opts,tuple(BOUNDS))
    for k,(lo,hi) in BOUNDS.items():number(opts[k],lo,hi)
    ensure(type(spec['faces'])is list and 0<len(spec['faces'])<=24,'Ожидается до 24 поверхностей')
    ensure(type(spec['obstacles'])is list and 0<len(spec['obstacles'])<=12000,'Ожидается опись препятствий')
    faces=set()
    ids=set()
    for f in spec['faces']:
        fields(f,('id','title','role','axis','rect','plane','source'),('hinge','pins','opening_deg'))
        string(f['id'],80);string(f['source'],200);string(f['title'],200)
        ensure(f['id'] not in faces,'Повтор поверхности')
        faces.add(f['id'])
        ensure(f['axis'] in ('+x','-x','+z','-z') and f['role'] in PLANES,'Ось или назначение поверхности')
        ensure((f['role']=='door' and f.get('hinge') in ('min','max')) or
               (f['role']!='door' and 'hinge' not in f),'Укажите ось петли для двери')
        bounds(f['rect'],2);number(f['plane'],-100000,100000)
    for obj in spec['obstacles']:
        fields(obj,('id','title','kind','box'),('face','access_basis'))
        string(obj['id'],80);string(obj['title'],180)
        ensure(obj['id'] not in ids and obj['kind'] in FEATURES,'Повтор или тип элемента описи')
        ids.add(obj['id']);bounds(obj['box'],3)
        if 'face' in obj:ensure(obj['face'] in faces,'Неизвестная поверхность')
        if obj['kind']=='duct':ensure(obj.get('face') in faces,'Короб без поверхности')
        if obj['kind']=='nonservice':string(obj.get('access_basis'),600)
    from .panel_swing import axes
    axes(spec)
    return True


def attach(name,parent,note,impact,study):
    from .panel_project import base,write
    item,_,_=base(name,parent,note,impact)
    ensure(item.get('kind')=='assembly' and not item.get('study'),'Требуется собранный проект вне серии опытов')
    valid(study,item.get('contracts',[]))
    old=item.get('space_studies',[])
    ensure(not any(t['digest']==digest(study) for t in old),'Повторная геометрия и настройки')
    key=digest(study)
    record=dict(parent=parent,basis=digest(item),digest=key,study=study,approval=False)
    item=dict(item,space_studies=old+[record])
    return write(name,parent,item,note,geometry=key,faces=len(study['faces']),
                 obstacles=len(study['obstacles']),approval=False)


def population(data,contract,other=None):
    """Use the socket envelope, not a bare coil. Uncatalogued bodies stay open."""
    rows=(other or json.loads((ROOT/'resources'/'catalogues'/'envelopes.json').read_text('utf-8')))['items']
    lib={(z['article'],z.get('socket')):z for z in rows}
    foot={x['article']:x for x in contract.get('bases',())}
    bodies={a['id']:a for a in data.get('bodies',[])}
    units=[];unknown=[]
    for c in data.get('coils',[]):
        b=bodies.get(c['id'],{})
        article=b.get('article')
        s=foot.get(article,{})
        socket=b.get('socket') or s.get('socket')
        dims=lib.get((article,socket))
        if not dims or (s.get('socket') and socket!=s['socket']):
            unknown.append(dict(id=c['id'],article=article,socket=socket))
            continue
        width=max(dims['width'],s.get('pitch_mm') or 0,b.get('mm') or 0)
        units.append(dict(id=c['id'],name=c['driver'],domain=c['domain'],supply=c['supply'],
                article=article,socket=socket,width=width,height=dims['height'],depth=dims['depth'],
                terminals=2+sum(len(c) for c in b.get('groups',()) if isinstance(c,list)),source=dims['source'],
                **({'calculation':dims['calculation'],'datum':dims['datum']} if dims.get('calculation') else {})))
    return units,unknown


def evaluate(spec,data,contract):
    from .panel_grid import plan
    from .panel_route import route
    units,unknown=population(data,contract)
    from .panel_access import compare
    access=compare(spec,data)
    cases=[]
    for ident,exchange,extend in (('existing',False,False),('reuse',True,False),('expanded',True,True)):
        result=plan(spec,units,exchange=exchange,extend=extend)
        from .panel_swing import audit,refine
        if extend:result=refine(spec,result,units)
        else:result['swing']=audit(spec,result)
        paths=route(spec,result,data)
        if extend:
            from .panel_locality import optimise
            paths,result['locality']=optimise(spec,result,data,paths)
            from .panel_wireway import enlarge
            paths=enlarge(spec,result,data,paths)
            from .panel_segregation import separate
            paths,result['segregation']=separate(spec,result,data,paths)
            from .panel_passage import reduce_crossings
            paths,result['crossings']=reduce_crossings(spec,result,data,paths)
        result['routing']=paths
        if extend:
            from .panel_passage import study
            result['passage']=study(spec,result,data)
            result['summary']['door_connections']=result['passage']['door_min']
            from .panel_joint_routes import propose
            result['joints']=propose(spec,result,data)
            from .panel_harness import study as screen_loops
            loops=screen_loops(spec,result,data,access)
            if loops:
                result['harness']=loops
                result['summary']['harness']=loops['summary']
            from .panel_seats import alternatives
            access['rearrange']=alternatives(spec,result,data,access)
        # Local routing permutes identical envelopes. Refresh owner labels.
        swing=result['swing']=audit(spec,result) if extend else result['swing']
        ui=result['summary']
        ui['closed_fit']=ui['fit']
        ui['fit']=ui['closed_fit'] and swing['clear'] and not unknown
        ui.update(variant=ident,swing=swing['conflicts'],unmeasured_doors=len(swing['missing']),wire_runs=paths['routed'],open_routes=paths['unrouted'],
                  fill_conflicts=paths['overfilled'],mixed=paths['mixed'],clear=paths['clear'],
                  internal=paths['internal'],located=paths['located'],
                  unknown_devices=len(unknown),construction_approval=False)
        cases.append(result)
    from .panel_space_review import attach as review_final
    review_final(spec,cases,access)
    return dict(geometry=spec,study_hash=digest(spec),spatial_variants=cases,unmeasured=unknown,access=access,
                spatial_summary=dict(items=len(units),unknown=len(unknown),surfaces=len(spec['faces']),
                    elements=dict(Counter(o['kind'] for o in spec['obstacles'])),
                    breaker_width_conflicts=access['width_conflicts'],breaker_width_checks=access['measurements'],
                    motor_window_risks=access['aperture_risks'],
                    replacement_trials=sum(len(a['proposals']) for a in access['rearrange']['trials']),
                    installed_ducts=sum(o['kind']=='duct' for o in spec['obstacles']),
                    variants=[a['summary'] for a in cases],accepted=False,
                    scope='Габаритное исследование аппаратуры управления на геометрии исходного шкафа. '
                          'Расстановка и поворот дверей по огибающим. Сечения, нагрев и гибкие связи требуют подтверждения.'))
