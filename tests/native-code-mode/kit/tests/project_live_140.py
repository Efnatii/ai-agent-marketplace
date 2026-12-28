"""Two trusted fixtures, same module name, different installed versions. No registry or user profile."""
from pathlib import Path
import json,sys,tempfile,re
from session_client import Client,digest,content,pack

def run(home,where,plugin,out):
    assert __debug__ and not (home/'auth.json').exists() and not out.exists()
    name='native-project-conversion-140'
    folders=[]
    receipt={'entry':digest(plugin/'agent.mjs'),'engine':next((plugin/'native-releases').iterdir()).name,'results':[]}
    with tempfile.TemporaryDirectory(prefix='projects-',dir=where) as d:
        work=Path(d).resolve(strict=True)
        for letter,version in [('А','2.0.1'),('Б','7.0.3')]:
            project=work/('Проект '+letter)
            pkg=project/'node_modules'/name
            pkg.mkdir(parents=True)
            (project/'package.json').write_text(pack({'dependencies':{name:version}}),'utf8')
            (pkg/'package.json').write_text(pack({'name':name,'version':version,'type':'module','main':'index.js'}),'utf8')
            (pkg/'index.js').write_text('export function sample(){return "'+version+'"}','utf8')
            folders.append(project)
        with Client(home,work,plugin/'agent.mjs') as c:
            specs=[(0,'node','2.0.1'),(1,'typescript','7.0.3'),(0,'typescript','2.0.1'),(1,'node','7.0.3')]
            queries=[dict(query=name,language=language,project=str(folders[i]))for i,language,v in specs]
            queries.extend([dict(query=name,language='node',project=False),dict(query=name,language='node',project=str(work/'missing'))])
            res=c.run(title='Выбрать модуль в двух разных корнях проекта',op='help',inputs={'queries':queries})
            assert not res.get('isError'),content(res)[:360]
            rows=res['structuredContent']['results']
            assert len(rows)==6 and rows[-1].get('projectError') and not rows[-1].get('selection')
            shared=rows[-2].get('selection') or {}
            assert shared.get('kind') in (None,'runtime') and not shared.get('version') and 'project' not in shared.get('launch',{}),shared
            receipt.update(lookups=1,queries=len(rows),missingIsolated=True,baseIsolated=True)
            for index in [0,1,2,3,0,1]:
                i,language,expected=specs[index]
                chosen=rows[index]['selection']
                spec=chosen['launch']
                assert chosen['environment']=='project' and chosen['version']==expected
                assert spec['project']==str(folders[i]) and spec['language']==('bun' if language=='typescript' else 'node')
                read='(await import("'+name+'")).sample()'
                if language=='typescript':
                    assert spec['source_type']=='typescript'
                    code='{const value: string = '+read+';console.log(value)}'
                else:code='nodeRepl.write('+read+')'
                raw=c.until(c.run(title='Прочитать версию модуля '+str(i),code=code,**spec))
                data=raw.get('structuredContent') or {}
                value=(data.get('stdout') or {}).get('text') or content(raw)
                value=re.sub(r'\033\[[0-9;]*m','',value).strip()
                print(index,language,value[:220],flush=True)
                if language=='typescript' and raw.get('isError'):
                    # A supported restricted-host observation is recorded separately
                    # from a successful import and requires two independent signals.
                    assert 'Cannot find package' in value and 'EPERM' in value,value[:360]
                    code="""{
                      const fs=await import("node:fs");
                      const dir="node_modules/native-project-conversion-140";
                      const version=JSON.parse(fs.readFileSync(dir+"/package.json","utf8")).version;
                      let access="readable";
                      try {fs.readdirSync(dir)} catch(e) {access=e.code}
                      console.log(version+" "+access)
                    }"""
                    proof=c.until(c.run(title='Сверить запрет каталога и версию по манифесту',code=code,**spec))
                    observed=(proof.get('structuredContent',{}).get('stdout') or {}).get('text') or content(proof)
                    assert not proof.get('isError') and observed.strip()==expected+' EPERM',observed[:260]
                    receipt['results'].append(dict(project=i,language=language,want=expected,got=None,manifest=expected,denied='EPERM'))
                    continue
                assert value==expected and not raw.get('isError'),(expected,value[:340])
                receipt['results'].append(dict(project=i,language=language,want=expected,got=value))
    with out.open('x',encoding='utf8')as fp:json.dump(receipt,fp,indent=2)
    print('imported',sum(bool(r['got']) for r in receipt['results']),'denied',sum(bool(r.get('denied')) for r in receipt['results']))
if __name__=='__main__':run(*map(lambda x:Path(x).resolve(),sys.argv[1:]))
