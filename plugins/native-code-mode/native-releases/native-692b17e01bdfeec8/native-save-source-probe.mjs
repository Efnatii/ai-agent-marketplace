// Fixed child under the caller's actual sandbox, with no CLI source text.
import {writeSource} from './native-save-source.mjs';
try {
  const chunks=[];let size=0;
  for await(const chunk of process.stdin) {
    if((size+=chunk.length)>7*1024*1024)throw Error('size');
    chunks.push(chunk);
    if(chunk.includes(10))break;
  }
  const input=JSON.parse(Buffer.concat(chunks).toString('utf8'));
  process.stdout.write(JSON.stringify(await writeSource(input)));
} catch {process.exitCode=1;}
