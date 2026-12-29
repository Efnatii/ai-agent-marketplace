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
  const request=JSON.parse(Buffer.concat(chunks).toString('utf8'));
  // Only the fixed launcher chooses the reader. No data field can select a probe.
  const reply=process.argv[2]==='--read-source'?
    await (await import('./native-guest-file.mjs')).readGuestFile(request):
    await inspectProject(request);
  process.stdout.write(JSON.stringify(reply));
}catch{
  process.exitCode=1;
}
