"""Independent expected results for tabular, estimate and drawing checks. Uses only temporary inputs."""
import sys,tempfile,json,hashlib,time,os,csv
from pathlib import Path
from decimal import Decimal
from collections import Counter
from copy import deepcopy
sys.dont_write_bytecode=True
here=Path(__file__).resolve().parents[1]
def cases(plugin):
    assert __debug__
    root,=Path(plugin,'native-releases').glob('native-*')
    sys.path.insert(0,str(root))
    from native_lab import execute,VERSION
    outcomes={}
    def assess(name,action,check,expect_error=False):
        try: value=action()
        except Exception as error:
            ok=expect_error and isinstance(error,(KeyError,ValueError,ArithmeticError))
            outcomes[name]=dict(ok=ok,exception=type(error).__name__,reason=str(error)[:115] if not ok else 'expected rejection')
            return None
        try:ok=not expect_error and bool(check(value))
        except Exception:ok=False
        outcomes[name]=dict(ok=ok,**({}if ok else {'observed':str(value)[:205]}))
        return value
    def issue(kind,field=None):
        return lambda r:not r['ok'] and any(i.get('kind',i.get('type'))==kind and (not field or i.get('field')==field) for i in r['issues'])
    def rejected(name,action):
        return assess(name,action,lambda v:False,True)
    with tempfile.TemporaryDirectory(prefix='native-proof-')as tmp:
        p=Path(tmp).resolve()
        ctx=dict(root=str(p/'data'),session='lab',chat='closed',policy='same',kernel='x',call='1')
        def op(action,**kw):return execute(dict(ctx,op=action),kw)
        rows=[dict(tag='QF1',article='X32',unit='шт',quantity=2,price='34,50'),
              dict(tag='KM2',article='CM',unit='шт',quantity=0,price='17.59')]
        def bill(before=rows,after=rows,**extra):return op('engineering.check',source=before,evidence=after,**extra)
        assess('zero-priced-line',lambda:bill(requirements=['QF1','KM2'],require_all=True),lambda r:r['ok']and Decimal(r['quoted_total'])==69)
        for field in ['unit','article']:
            changed=deepcopy(rows);changed[0][field]='замена'
            assess('mismatch-'+field,lambda:bill(after=changed),lambda r:issue(field)(r) and r['quoted_total']is None)
            missing=deepcopy(rows);del missing[0][field]
            assess('one-absent-'+field,lambda:bill(after=missing,compare=[field]),lambda r:issue('missing_field',field)(r)and r['quoted_total']is None)
            assess('default-one-absent-'+field,lambda:bill(after=missing),issue('missing_field',field))
            assess('both-absent-explicit-'+field,lambda:bill(missing,missing,compare=[field]),issue('missing_field',field))
            blank=deepcopy(rows);blank[0][field]=' '
            assess('both-blank-explicit-'+field,lambda:bill(blank,blank,compare=[field]),issue('missing_field',field))
        assess('duplicate-evidence',lambda:bill(after=rows+rows[:1]),issue('duplicate_evidence'))
        assess('duplicate-source',lambda:bill(before=rows+rows[:1]),issue('duplicate_source'))
        assess('require-from-spec',lambda:bill(requirements=['QF3']),issue('missing_spec'))
        assess('evidence-row-gone',lambda:bill(after=rows[:1]),issue('missing_evidence'))
        assess('zero-not-null',lambda:bill(after=[rows[0],dict(rows[1],quantity=None)]),issue('invalid_value'))
        assess('quantity-changed',lambda:bill(after=[rows[0],dict(rows[1],quantity=1)]),issue('quantity'))
        assess('negative-quantity',lambda:bill(before=[dict(rows[0],quantity=-2)]),issue('invalid_value'))
        assess('bad-grouping',lambda:bill(before=[dict(rows[0],price='3 4,50'),rows[1]]),issue('invalid_value'))
        assess('absent-price',lambda:bill(before=[{k:v for k,v in row.items()if k!='price'}for row in rows]),lambda r:r['ok'] and r['quoted_total']is None)
        assess('required-amount',lambda:bill(expected_total='78.00'),lambda r:issue('total')(r)and r['quoted_total']is None)
        assess('total-requires-prices',lambda:bill(before=[{k:v for k,v in row.items()if k!='price'}for row in rows],expected_total='69.00'),issue('missing_price'))
        assess('nonempty-prices',lambda:bill(expected_total='69,00'),lambda r:r['ok']and Decimal(r['quoted_total'])==69)
        rejected('unrequested-vacuous-compare',lambda:bill(compare='article'))
        assess('empty-spec-not-valid',lambda:bill([],[]),issue('empty_source'))
        assess('check-unit-even-if-quantity-invalid',lambda:bill([dict(rows[0],quantity='')],[dict(rows[0],unit=None)]),issue('missing_field','unit'))
        rejected('malformed-evidence',lambda:bill(after=[1]))
        rejected('empty-requirement',lambda:bill(requirements=[' ']))
        check=lambda data=rows,**kwargs:op('table.check',source=data,**kwargs)
        assess('columns',lambda:check(required=['unit','article'],key='tag',units={'unit':'шт'},sums={'quantity':2},expected=2),lambda r:r['ok'])
        assess('one-column-string',lambda:check(required='unit'),lambda r:r['ok'])
        assess('negative-blocked',lambda:check([dict(rows[0],quantity=-2)],bounds={'quantity':{'min':0}}),issue('min','quantity'))
        assess('decimal-count',lambda:check([dict(rows[0],quantity='1,5')],bounds={'quantity':{'integer':True}}),issue('integer','quantity'))
        assess('limit-exceeded',lambda:check(bounds={'quantity':{'max':1}}),issue('max','quantity'))
        assess('limit-valid',lambda:check(bounds={'quantity':{'max':2,'min':0,'integer':True}}),lambda r:r['ok'])
        rejected('bounds-inverted',lambda:check(bounds={'quantity':{'max':0,'min':3}}))
        rejected('bounds-unknown-option',lambda:check(bounds={'quantity':{'floor':0}}))
        assess('duplicate-flag',lambda:check(rows+rows[:1],key='tag'),issue('duplicate'))
        assess('missing-code',lambda:check([{**rows[0],'article':None}],required=['article']),issue('missing','article'))
        assess('unit-check',lambda:check(units={'unit':['метр']}),issue('unit','unit'))
        assess('omitted-page',lambda:check(pages=[1,3],page_count=3),issue('page'))
        assess('count-check',lambda:check(expected=3),issue('count'))
        assess('RU-amount',lambda:check([{'v':'1 085,20'},{'v':'3,40'}],sums={'v':'1088,60'}),lambda r:r['ok'] and r['sums']['v']=='1088.60')
        assess('null-vs-zero',lambda:check([{'x':None}],sums={'x':0}),issue('non_numeric'))
        assess('empty-evidence',lambda:check([],expected=2),issue('count'))
        rejected('pages-without-row-set',lambda:check(page_count=4))
        rejected('invalid-units',lambda:check(units={'unit':None}))
        rejected('page-boolean',lambda:check(pages=[True]))
        rejected('expected-boolean',lambda:check(expected=True))
        assess('all-missing-amounts',lambda:check([{'x':'a'},{'x':None},{'x':'5'}],sums={'x':5}),lambda r:not r['ok']and [i['row'] for i in r['issues']]==[1,2]and 'x'not in r['sums'])
        assess('no-duplicate-amount-issue',lambda:check([{'x':None}],sums={'x':0},bounds={'x':{'min':0}}),lambda r:not r['ok']and len(r['issues'])==1)
        assess('multi-key-diff',lambda:op('table.diff',before=rows,after=[dict(rows[0],quantity=4),dict(rows[1],tag='KM3')],key=['tag','unit']),lambda r:len(r['changed'])==len(r['added'])==len(r['removed'])==1 and r['changed'][0]['fields']['quantity']==dict(before=2,after=4))
        assess('absent-vs-null',lambda:op('table.diff',before=[{'id':1},{'id':2,'x':2}],after=[{'id':1,'x':None},{'id':2,'x':2}],key='id'),lambda r:r['changed'][0]['fields']['x']['missing']=='before')
        def total_recipe():
            example={'rows':[{'v':'36,50'},{'v':'5.50'}],'field':'v'}
            op('recipe.save',name='money',steps=[dict(id='sum',op='sum',inputs={'$param':'args'})],
               tests=[{'params':{'args':example},'expected':'42.00'}])
            return op('recipe.run',ref='money',params={'args':example})
        assess('recipe-decimal',total_recipe,lambda r:r['value']=='42.00')
        rejected('duplicate-diff',lambda:op('table.diff',before=rows,after=rows+rows[:1],key='tag'))
        rejected('space-key-diff',lambda:op('table.diff',before=[{'id':'  '}],after=[],key='id'))
        formulas={'net':'quantity * price','tax':'round(net * 0.2,2)','grand':'net+tax'}
        base=dict(key='tag',formulas=formulas,sums=['grand'])
        money=[dict(v,price=v['price'].replace(',','.'))for v in rows]
        assess('calculation-localized',lambda:op('calc.total',source=rows,**base),lambda r:Decimal(r['totals']['grand'])==Decimal('82.80'))
        assess('same-decimal',lambda:op('calc.total',source=money,**base),lambda r:Decimal(r['totals']['grand'])==Decimal('82.80'))
        rejected('fractional-precision',lambda:op('calc.total',source=money,key='tag',formulas={'a':'round(price,1.5)'}))
        rejected('formula-cycle',lambda:op('calc.total',source=money,key='tag',formulas={'a':'b+2','b':'a-2'}))
        def update(**kw):return op('calc.update',name='proof',**base,**kw)
        assess('initial',lambda:update(source=money),lambda r:r['version']==1 and r['calculated_rows']==2)
        rejected('version-boolean',lambda:update(if_version=True,changes=[]))
        rejected('blank-row-key',lambda:op('calc.total',source=[dict(money[0],tag=' ')],**base))
        rejected('rollback-on-bad-input',lambda:update(if_version=1,changes=[dict(tag='KM2',quantity=4),dict(tag='QF1',price='oops')]))
        assess('increment-only',lambda:update(if_version=1,changes=[dict(tag='QF1',quantity=3)]),lambda r:Decimal(r['totals']['grand'])==Decimal('124.2')and r['version']==2 and r['reused_rows']==r['calculated_rows']==1 and r['calculated_cells']==3)
        rejected('edit-stale',lambda:update(if_version=1,changes=[dict(tag='QF1',quantity=1)]))
        assess('note-no-recompute',lambda:update(if_version=2,changes=[dict(tag='QF1',note='edit')]),lambda r:r['calculated_cells']==0 and r['changed']==1 and r['version']==3)
        assess('remove-add',lambda:update(if_version=3,changes=[dict(tag='KM3',price='10.50',quantity=3)],remove=['QF1']),lambda r:Decimal(r['totals']['grand'])==Decimal('37.80') and r['version']==4)
        data=[{'id':i,'lot':'X'if i%3==0 else 'Y','n':i*2}for i in range(103)]
        assess('sql-sum',lambda:op('query',sql='select sum(n) as n from x where lot=?',tables={'x':data},bind=['X']),lambda r:int(r['rows'][0]['n'])==sum(i*2 for i in range(0,103,3)))
        table=assess('page-start',lambda:op('query',sql='select * from x order by id',tables={'x':data},limit=9),lambda r:r['total']==103 and r['next']==9)
        if table:
            assess('last-page',lambda:op('table.page',ref=table['object']['ref'],start=99,limit=9),lambda r:r['rows']==data[99:]and r['next']is None)
        # Read a saved workbook and compare against a separately created drawing and a literal total.
        import openpyxl
        f=p/'prices.xlsx'
        book=openpyxl.Workbook();ws=book.active;ws.append(list(money[0]))
        for row in money:ws.append(list(row.values()))
        book.save(f);book.close()
        assess('input-xlsx',lambda:bill(before={'path':str(f)},requirements=['QF1','KM2'],require_all=True),lambda r:r['quoted_total']=='69.00')
        ip=p/'project';ip.mkdir()
        draw=ip/'wiring.txt';draw.write_text('Схема QF1 KM2','utf-8')
        log=ip/'devices.md';log.write_text('Ведомость QF1 FU3','utf-8')
        def ix(action,**kw):return op('index.'+action,name='ic',**kw)
        assess('index-add',lambda:ix('update',project=str(ip)),lambda r:len(r['updated'])==2)
        assess('index-reuse',lambda:ix('update',project=str(ip)),lambda r:r['unchanged']==2)
        match=assess('index-search',lambda:ix('search',query='QF1'),lambda r:len(r['matches'])==2)
        if match:
            ref=next(x for x in match['matches']if x['path']==draw.name)
            assess('index-origin',lambda:ix('source',id=ref['id']),lambda r:'QF1'in str(r))
            draw.write_text('Схема KM2','utf-8')
            rejected('index-reject-stale',lambda:ix('source',id=ref['id']))
            assess('index-update',lambda:ix('update',project=str(ip)),lambda r:r['updated']==[draw.name])
            assess('impact-by-tag',lambda:ix('impact',tags=['QF1']),lambda r:[d['path'] for d in r['affected']]==[log.name]and r['type']=='review_required')
        group=ip/'devices-aux.md'
        group.write_text('QF1/QF2/QF3 и XT1/2, QF1/QF2','utf-8')
        assess('add-multitag',lambda:ix('update',project=str(ip)),lambda r:r['updated']==[group.name])
        assess('maintain-full-designation',lambda:ix('impact',tags=['QF1/QF2']),lambda r:r['affected'][0]['path']==group.name)
        assess('split-tag-set',lambda:ix('impact',tags=['QF2','QF3','XT1/2']),lambda r:not r['missing'] and set(r['affected'][0]['tags'])=={'QF2','QF3','XT1/2'})
        assess('not-terminal-group',lambda:ix('impact',tags=['XT1']),lambda r:not r['affected']and r['missing']==['XT1'])
        numbered=[dict(tag=k,quantity=1)for k in ['QF1','QF2','QF3','XT1/2']]
        assess('requirements-with-group',lambda:bill(numbered,numbered,requirements={'path':str(group)},require_all=True),lambda r:r['ok'] and r['count']==4)
        group.write_text('QF2/QF4','utf-8')
        assess('replace-multitag',lambda:ix('update',project=str(ip)),lambda r:r['updated']==[group.name])
        assess('discard-old-groups',lambda:ix('impact',tags=['QF3','QF1/QF2','QF4']),lambda r:set(r['missing'])=={'QF3','QF1/QF2'} and r['affected'][0]['tags']==['QF4'])
    return dict(version=VERSION,checks=len(outcomes),passed=sum(v['ok']for v in outcomes.values()),failures=[k for k,v in outcomes.items()if not v['ok']],cases=outcomes)
if __name__=='__main__':
    print(json.dumps(cases(sys.argv[1] if len(sys.argv)>1 else here/'plugins/native-code-mode'),ensure_ascii=False))
