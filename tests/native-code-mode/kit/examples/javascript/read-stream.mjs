import {createHash} from 'node:crypto';
import {checked} from './pipeline.mjs';

const fail=what=>{throw new Error('Native · '+what)};
const hash=b=>createHash('sha256').update(b).digest('hex');
function exact(data) {
  if(typeof data!=='string' || data.length>131072)fail('Invalid encoded page');
  const bytes=Buffer.from(data,'base64');
  if(bytes.toString('base64')!==data)fail('Non-canonical base64');
  return bytes;
}
export async function readStream(call, terminal, name='stdout', limit=64*1024*1024) {
  const d=terminal?.structuredContent, id=d?.job_id;
  if(!['stdout','stderr'].includes(name)||!Number.isSafeInteger(limit)||limit<0)fail('Invalid options');
  if(!id||!['completed','failed','timeout','cancelled'].includes(d.state)||d.output_available===false)
    fail('A terminal job with accessible output is required');
  const receipt=d.streams?.[name];
  let total=receipt?.bytes,digest=receipt?.sha256,offset=0;
  if(total!=null&&(!Number.isSafeInteger(total)||total<0||total>limit))fail('Size exceeds the requested limit');
  if (total===0 && digest===hash(Buffer.alloc(0)))return Buffer.alloc(0);
  const chunks=[];
  for (;;) {
    const page=checked(await call({title:'Дочитать '+name+' с байта '+(offset+1),
        job_id:id,stream:name,offset,preview:false,output_format:'raw'}));
    const links=page.content.filter(x=>x.type==='resource_link'&&x.name===name);
    const head='data:application/json;base64,';
    if(links.length!==1||typeof links[0].uri!=='string'||!links[0].uri.startsWith(head))fail('Wrong stream resource');
    const info=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(exact(links[0].uri.slice(head.length))));
    if((info.job_id!=null&&info.job_id!==id)||(info.stream!=null&&info.stream!==name))fail('Source changed');
    total??=info.bytes;
    digest??=info.sha256;
    if(!Number.isSafeInteger(total)||total<0||total>limit||typeof digest!=='string'||!/^[a-f0-9]{64}$/.test(digest))
      fail('Invalid receipt');
    if(info.offset!==offset||info.bytes!==total||info.sha256!==digest)fail('Discontinuous page');
    const bytes=exact(info.base64);
    if(bytes.length>32768||bytes.length>total-offset||(!bytes.length&&total!==0))fail('Missing or excessive bytes');
    chunks.push(bytes);
    offset+=bytes.length;
    if(info.next_offset===null)break;
    if(info.next_offset!==offset||offset>=total||chunks.length>65536)fail('Broken cursor');
  }
  if(offset!==total)fail('Truncated result');
  const raw=Buffer.concat(chunks,total);
  if(hash(raw)!==digest)fail('SHA-256 mismatch');
  return raw;
}
