// Test-process only. No user data or payloads recorded.
import {performance} from 'node:perf_hooks';
import {writeFileSync} from 'node:fs';
import path from 'node:path';
import {isMainThread} from 'node:worker_threads';
if (isMainThread) {
  const events=[], target=path.join(process.env.NATIVE_AGENT_HOME,'timings.json');
  let start,last,mass,stamp;
  function sample() {
    if (start===undefined) return;
    const now=performance.now(),usage=process.memoryUsage();
    const dt=now-last;
    if (dt>20) stamp.gaps.push([Math.round(now-start),Math.round(dt)]);
    last=now;
    stamp.maxMs=Math.max(stamp.maxMs,dt);
    for (const k of Object.keys(mass))stamp[k]=Math.max(stamp[k]??0,usage[k]-mass[k]);
  }
  const write=process.stdout.write;
  process.stdout.write=function(data,...args) {
    sample();
    if (start!==undefined) {
      stamp.elapsed=performance.now()-start;
      events.push(stamp);
    }
    start=last=performance.now();
    mass=process.memoryUsage();
    stamp={maxMs:0,gaps:[]};
    return Reflect.apply(write,this,[data,...args]);
  };
  setInterval(sample,5).unref();
  process.once('exit',()=>writeFileSync(target,JSON.stringify(events)));
}
