"""Isolated relay output stage for supported sinking timers.

No node or pin can be supplied by the caller. Output voltage, pulse width and
the independent coil rail are checked separately. A candidate is never a
certificate for the AC load or a guarantee at other coil temperatures.
"""
from .common import ensure

CAT='https://files.omron.eu/downloads/latest/datasheet/en/g2r-_-s_general-purpose_relay_datasheet_en.pdf?v=2'
SINK={'H5CC-AS','H5CC-ASD'}
PART='G2R-1-SD 24 VDC (S)'

def select(resource,supplies,mode):
    if resource.get('article') not in SINK:return None
    cfg=resource['limits']
    feeds=[(k,v) for k,v in supplies.items() if v.get('source')=='CONTROL'
           and v.get('domain')=='DC24' and v.get('found') and len(v.get('pair',[]))==2]
    ok=bool(len(feeds)==1 and mode=='hold' and cfg.get('model')=='E' and cfg.get('min_ms')==1
            and cfg.get('open_ms',0)>=3 and cfg.get('tolerance',0)>=.00005)
    supply,pair=(feeds[0][0],feeds[0][1]['pair']) if len(feeds)==1 else (None,[])
    # Nominal 24 V DC at 23 °C. Do not infer a temperature or line range.
    low_ohms=1113*.9
    high_ohms=1113*1.1
    load=round(1000*24/low_ohms,5)
    pickup=24-1.5
    residual=.0001*high_ohms
    ok=ok and pickup>=.7*24 and residual<.15*24 and load<=100 and 24<=30
    return dict(eligible=ok,article=PART,kind='sink',rail=supply,pair=pair,ma=load,
                nominal_ma=21.6,pickup_min=pickup,off_max=round(residual,5),
                make_ms=15,open_ms=20,source=CAT+'#page=7',confirmed=False,
                scope='При 24 В и 23 °C. Проверить крайние напряжения, нагрев, пусковую нагрузку контакта и изоляцию.')

def attach(pack,plans):
    for cell in plans:
        stage=(cell.get('device') or {}).get('buffer')
        if not stage:continue
        ensure(stage['eligible'],'Непригодная выходная ступень')
        sig=cell['signal'];name='K.BUF.'+sig
        supply=stage['rail'];pos,neg=stage['pair']
        sink='SINK.'+sig
        cell['buffer']=dict(stage,id=name,drain=sink)
        cell['ports'][-1:]=[
            dict(role='transistor',inputs=[cell['id'],neg],to=sink),
            dict(role='coil',inputs=[pos,sink],to=name),
            dict(role='isolated_output',inputs=[cell['pair'][0],name],to=cell['output'])]
        documented=stage['article']==PART
        common=dict(id=name,driver=sig,supply=supply,domain='DC24',ma=stage['ma'],mm=15.5 if documented else None)
        pack['bodies'].append(dict(**common,category='timer_buffer',article=stage['article'],
            source=stage['source'],basis=stage['scope'],group='output',candidate=stage['article'],coil=None,
            pins=[],assigned=1,capacity=1,make=stage['make_ms'],release=stage['open_ms'],refs=cell['refs']))
        pack['coils'].append(dict(**common,start=pos,back=sink,kind='timer_buffer',target='output',
            invert=False,matched=True,verified=False,timed=True))
        a=pack['allocation']
        if documented:
            # J226, pp. 10 and 12: diode coil pin 5 is +, pin 1 is -.
            # Terminal assignments are socket designations, not field terminals.
            pack['bodies'][-1].update(coil=['A1','A2'],groups=[['11','12','14']],
                  socket='P2RF-05-PU',device_mm=13,catalogue_basis=CAT+'#page=12',
                  source_digest='818bb8dd395d0519bfb30ca52d0fdf47e7483e42bbdd95c328f55756bee73012')
            cell['buffer'].update(socket='P2RF-05-PU',mounting=CAT+'#page=12',polarity=CAT+'#page=10',
                 pins={'A1':pos,'A2':sink,'11':cell['pair'][0],'14':cell['output']},
                 coil_pins={'A1':'5','A2':'1'},free=['12'])
            a['known_mm']=round(a.get('known_mm',0)+common['mm'],2)
        for k in ('bodies','catalogue','repeaters'):a[k]+=1
        a['unconfirmed']=a.get('unconfirmed',0)+1
        ledger=next((c for c in pack['coil_power'] if c['source']==supply),None)
        if ledger is None:
            ledger=dict(source=supply,domain='DC24',volt=24,bodies=0,known=0,ma=0,unknown=0,ready=True,
                        basis='Катушки выходного каскада при 24 В')
            pack['coil_power'].append(ledger)
        ledger.update(bodies=ledger['bodies']+1,known=ledger['known']+1,
                      ma=round(ledger['ma']+stage['ma'],5),VA=round((ledger['ma']+stage['ma'])*.024,6))
