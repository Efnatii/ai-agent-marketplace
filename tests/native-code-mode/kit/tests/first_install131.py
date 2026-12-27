"""Check the two actual free-model requests, bounded execution and reselection on a fresh install."""
from harness131 import Audit,digest,pack,make,root,load,check
from libraries129 import names,sources,install,exercise,details
from pathlib import Path
import base64,hashlib,sys
TEST=root/'tests'
def verified():
    rows=load(TEST/'first-actions-131.json')
    check([(x['case'],x['lang'],x['want'])for x in rows]==[(v[0],v[2],v[3])for v in load(TEST/'first-131.json') if v[1]=='clean'],'Cases')
    check(len(rows)==4 and sum(len(x['queries']) for x in rows)==5,'Lookups')
    for r in rows:
        check(names[r['lang']]==r['want'],'Expected library')
        for a in r['queries']+[r['second']]:
            check(set(a)<={'op','inputs','catalog','language','title','output_format'} and 0<len(a['title'])<=80,'Query only')
            if 'inputs'in a:
                check(a['op']=='help'and 'catalog'not in a,'Read-only search')
            else:check(a.get('op','catalog')=='catalog'and 'catalog'in a,'Catalog')
            q=a.get('inputs',a.get('catalog'))
            check(isinstance(q,dict) and set(q)<={'query','language','manager','limit'} and isinstance(q['query'],str),'No executable paths or code')
        q=r['second']['catalog']
        check(q['query']==r['want'] and q['language']==r['lang']and q['manager']is True,'Bounded manager check')
    return rows
def before(a,rows,artifacts):
    # The live queries have no script, job operation or authority to install.
    src="""const groups="""+pack(rows)+""";
    const query=async a=>{
      const r=await tools.mcp__native_js__js({...a,output_format:'raw'});
      const s=r.structuredContent;
      if(r.isError||!s) throw Error(r.content?.[0]?.text?.slice(0,180)||'missing');
      return {s,t:r.content[0].text};
    };
    const requests=await Promise.allSettled(groups.map(async g=>{
      const probes=await Promise.allSettled(g.queries.map(query));
      for(const x of probes){
        if(x.status==='rejected')throw x.reason;
        const r=x.value.s,p=r.proposal;
        if(r.selection||r.items?.length||r.manager||p?.kind!=='install'||p?.state!=='not_found'||
          p.name!==g.want||p.language!==g.lang||p.next?.catalog?.query!==g.want||
          p.next.catalog.language!==g.lang||p.next.catalog.manager!==true)throw Error('proposal '+g.case);
      }
      const {s,t}=await query(g.second),p=s.proposal;
      if(s.items.length||s.total||p?.next||!s.manager||!t.includes(s.manager)||!t.includes('script_path')||
         p.name!==g.want||p.language!==g.lang||p.integrity!==probes[0].value.s.proposal.integrity)throw Error('manager '+g.case);
      return [g.case,p.name,p.language,p.version,p.integrity,s.manager,t.replace(s.manager,'Native/packages.mjs')];
    }));
    text(JSON.stringify(requests.map(x=>x.status==='fulfilled'?x.value:['failed',String(x.reason).slice(0,240)])));"""
    result,calls=a.execute('Найти библиотеки и проверить доступность установщика',src)
    a.expect('queries-before-install',9,len(calls))
    check(len(result)==4 and all(r[0]!='failed'for r in result),str([x[:2]for x in result])[:360])
    answers=[]
    for req,row in zip(rows,result):
        k=req['want'];lang=req['lang']
        m=artifacts[k];path=root/'work/distribution129'/m['filename']
        integrity='sha256:'+digest(path) if lang in ('python','powershell') else 'sha512-'+base64.b64encode(hashlib.sha512(path.read_bytes()).digest()).decode()
        a.expect('proposal-'+lang,[req['case'],k,lang,m['version'],integrity],row[:5])
        check(Path(row[5])==a.packs/'packages.mjs','Wrong manager path')
        check('Native/packages.mjs'in row[6] and k in row[6] and 'manager=true' not in row[6],'Unexpected manager report')
        answers.append(dict(case=req['case'],reply=row[6]))
    make(a.attempt/'responses.json',answers)
    a.expect('manager-content',digest(a.installed/'packages/native/packages.mjs'),digest(a.packs/'packages.mjs'))
def after(a,rows,artifacts):
    src="""const tests="""+pack([q for r in rows for q in r['queries']])+""";
    const batch=await Promise.allSettled(tests.map(async q=>{
      const r=await tools.mcp__native_js__js({...q,output_format:'raw'});
      const s=r.structuredContent;
      if(r.isError||s.proposal||s.manager)throw Error('proposal/manager after install');
      const x=s.selection||s.items?.[0];return [x.language,x.name,x.version];
    }));
    text(JSON.stringify(batch.map(x=>x.status==='fulfilled'?x.value:['failed',String(x.reason)])));"""
    actual,calls=a.execute('Повторить те же запросы с установленными библиотеками',src)
    a.expect('queries-after-install',5,len(calls))
    a.expect('use-installed-without-another-install',[[r['lang'],r['want'],artifacts[r['want']]['version']]for r in rows for _ in r['queries']],actual)
def main(label,tag,phase):
    a=Audit(label,tag)
    check(phase in ('before','after'),'Phase')
    rows=verified()
    a.log.update(test=digest(__file__),actionInputs=digest(TEST/'first-actions-131.json'),phase=phase)
    artifacts=sources(a)
    with a.open():
        (before if phase=='before' else after)(a,rows,artifacts)
    a.finish()
if __name__=='__main__':main(*sys.argv[1:])
