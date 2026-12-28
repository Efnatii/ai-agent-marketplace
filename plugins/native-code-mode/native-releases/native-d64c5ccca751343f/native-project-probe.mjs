// Single request over stdin. Loaded only by the sandboxed Node child.
import {inspectProject} from './native-project-inspect.mjs';
try {
  const chunks=[];
  let length=0;
  for await(const chunk of process.stdin){
    length+=chunk.length;
    if(length>49152)throw Error('size');
    chunks.push(chunk);
    if(chunk.includes(10))break;
  }
  const reply=await inspectProject(JSON.parse(Buffer.concat(chunks).toString('utf8')));
  process.stdout.write(JSON.stringify(reply));
}catch{
  process.exitCode=1;
}
