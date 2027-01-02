// Loaded only by the sandboxed Node child.
import {inspectProject} from './native-project-inspect.mjs';
async function inspectMany(batch){
  if(!Array.isArray(batch)||batch.length<2||batch.length>12||
     batch.reduce((n,x)=>n+x.queries.length,0)>12)throw Error('size');
  const answers=batch.map(()=>null);
  let next=0;
  async function worker(){
    while(next<batch.length){
      const i=next++;
      try{
        const row=await inspectProject(batch[i]);
        if(Buffer.byteLength(JSON.stringify(row))<=65536)answers[i]=row;
      }catch{/* Unreadable directory. Other projects have independent results. */}
    }
  }
  await Promise.all([worker(),worker()]);
  return answers;
}
// The caller selects the protocol via argv. Data cannot switch to reading
// sources, writing files, or invoking interpreters.
async function metadataSession(){
  let pending=Buffer.alloc(0);
  for await(const bytes of process.stdin){
    if(pending.length+bytes.length>49152)throw Error('size');
    pending=Buffer.concat([pending,bytes]);
    const end=pending.indexOf(10);
    if(end<0)continue;
    if(end!==pending.length-1)throw Error('frame');
    const request=JSON.parse(pending.toString('utf8'));
    pending=Buffer.alloc(0);
    const rows=Array.isArray(request)?request:[request];
    let answer=null;
    try{
      if(Array.isArray(request))answer=await inspectMany(request);
      else if(Array.isArray(request.queries)&&request.queries.length<=12)
        answer=await inspectProject(request);
    }catch{/* A denied directory must not poison the next request. */}
    const msg=JSON.stringify(answer);
    const max=Array.isArray(request)?1+rows.length*65537:65536;
    // Drop per-file observations before sending the reply. Only the checked
    // executable and the catalog code remain warm.
    (await import('./native-package-catalog.mjs')).clearProjectMetadata();
    process.stdout.write((Buffer.byteLength(msg)<=max?msg:'null')+'\n');
  }
}
if(process.argv[2]==='--metadata-session'){
  try{await metadataSession()}catch{process.exitCode=1}
}else try {
  const chunks=[];
  let length=0;
  for await(const chunk of process.stdin){
    length+=chunk.length;
    if(length>49152)throw Error('size');
    chunks.push(chunk);
    if(chunk.includes(10))break;
  }
  const request=JSON.parse(Buffer.concat(chunks).toString('utf8'));
  // Only the fixed launcher chooses the reader. No data field can select a probe.
  const reply=process.argv[2]==='--read-source'?
    await (await import('./native-guest-file.mjs')).readGuestFile(request):
    process.argv[2]==='--projects'?await inspectMany(request):await inspectProject(request);
  process.stdout.write(JSON.stringify(reply));
}catch{
  process.exitCode=1;
}
