// Fetch the public, pinned archives only. No package scripts, cookies, or local application state.
import {createHash,timingSafeEqual} from 'node:crypto';
import {readFile,mkdir,writeFile,lstat,realpath} from 'node:fs/promises';
import {resolve,join,basename} from 'node:path';
import assert from 'node:assert/strict';
const root=resolve(import.meta.dirname,'..');
const base=join(root,'plugins','native-code-mode','packages','native','analysis');
const lock=JSON.parse(await readFile(join(base,'analysis.lock.json'),'utf8'));
const npmBytes=await readFile(join(base,'package-lock.json.lock'));
assert.equal(createHash('sha256').update(npmBytes).digest('hex'),lock.npm.sha256['package-lock.json']);
const {packages}=JSON.parse(npmBytes);
const target=join(root,'work','distribution129');
await mkdir(target,{recursive:true});
assert.equal((await realpath(target)).toLowerCase(),target.toLowerCase());
const inventory={};
const sources=[...['openpyxl','et-xmlfile'].map(n=>['python',n,lock.python[n]]),
 ['powershell','ImportExcel',lock.powershell.ImportExcel],['node','papaparse',packages['node_modules/papaparse']],
 ['bun','decimal.js',packages['node_modules/decimal.js']]];
const known=['files.pythonhosted.org','registry.npmjs.org','www.powershellgallery.com','cdn.powershellgallery.com','psg-prod-eastus.azureedge.net'];
async function transfer(url){
  for(let n=0;n<4;n++){
    const u=new URL(url);
    assert(u.protocol==='https:'&&known.includes(u.hostname)&&!u.port&&!u.username&&!u.password,u.hostname);
    const r=await fetch(u,{redirect:'manual',signal:AbortSignal.timeout(24000)});
    if([301,302,307,308].includes(r.status)){url=new URL(r.headers.get('location'),u);continue}
    assert.equal(r.status,200,'Download status '+r.status);
    const chunks=[];let total=0;
    for await(const part of r.body){total+=part.byteLength;assert(total<=4*1024*1024);chunks.push(part)}
    return Buffer.concat(chunks);
  }
  throw Error('Too many redirects');
}
const checks=await Promise.allSettled(sources.map(async([language,name,rec])=>{
  const url=rec.url||rec.resolved;
  const filename=rec.filename||basename(new URL(url).pathname);
  assert(filename===basename(filename)&&/^[\w.-]+\.(whl|tgz|nupkg)$/i.test(filename));
  const file=join(target,filename);
  const existing=await lstat(file).catch(e=>{if(e.code!=='ENOENT')throw e});
  if(existing)assert(existing.isFile()&&!existing.isSymbolicLink()&&existing.size<=4*1024*1024);
  if(!existing&&!process.argv.includes('--fetch'))throw Error('Missing local archive '+filename);
  const b=existing?await readFile(file):await transfer(url);
  if(rec.size)assert.equal(b.length,rec.size);
  const expected=rec.sha256?Buffer.from(rec.sha256,'hex'):Buffer.from(rec.integrity.slice(7),'base64');
  if(!rec.sha256)assert(/^sha512-/.test(rec.integrity));
  assert(timingSafeEqual(expected,createHash(rec.sha256?'sha256':'sha512').update(b).digest()));
  if(!existing)await writeFile(file,b,{flag:'wx'});
  assert.deepEqual(await readFile(file),b);
  inventory[name]={language,filename,version:rec.version,sha256:createHash('sha256').update(b).digest('hex'),bytes:b.length};
  console.log(language,name,rec.version,b.length);
}));
for(const [i,v]of checks.entries())if(v.status==='rejected'){
  console.error(sources[i][1],v.reason?.message,v.reason?.cause?.code);process.exitCode=1;
}
if(!process.exitCode){
 const index=join(target,'verified.json'),data=JSON.stringify(Object.fromEntries(Object.entries(inventory).sort()),null,2)+'\n';
 await writeFile(index,data,{flag:'wx'}).catch(e=>{if(e.code!=='EEXIST')throw e;});
 assert.equal(await readFile(index,'utf8'),data);
}
