// Own only the stock REPL child. Its loss must never tear down the MCP
// transport or the independent Python, PowerShell and Bun kernels.
import {spawn} from 'node:child_process';
import {randomUUID} from 'node:crypto';
import {IDLE_MS, recoveryNotice} from './native-language-sessions.mjs';

// This is the stock REPL's explicit refusal *before* dispatch. A user error
// with similar text, an EOF, a timeout or any partial reply is ambiguous.
export function refusedBeforeExecution(bytes) {
  if (!bytes || bytes.length > 4096 || !bytes.includes('execution_reset')) return false;
  try {
    const {result:r}=JSON.parse(bytes.toString('utf8'));
    return r?.isError===true && r._meta?.['codex/telemetry']?.error_code==='execution_reset' &&
      !r.structuredContent && r.content?.length===1 && r.content[0].type==='text' &&
      r.content[0].text==='Kernel state was reset after inactivity. This code was not executed. Reinitialize your imports, variables, and browser handles, then retry.';
  } catch { return false; }
}

export function superviseNodeRepl(executable, assets, presentation, {clock=globalThis,handshake,leases=new Map()}={}) {
  let current, closing = false, epoch = 0;
  let initialization=handshake?.initialization,initialized=handshake?.initialized;
  let stateKnown=false, recovery, connection;
  const hasId = id => typeof id === 'number' || typeof id === 'string';
  const wire = obj => JSON.stringify(obj)+'\n';
  const synthetic = (out, id, text, prior) => {
    const result={isError:true,content:[{type:'text',text}],
      _meta:{'native-execution/interrupted':{dispatched:prior}}};
    out.write(wire({jsonrpc:'2.0',id,result}));
  };
  const clear = link => {
    if (link?.idle !== undefined) clock.clearTimeout(link.idle);
    if (link) link.idle=undefined;
  };
  function arm(link) {
    if (closing || !link.used || link.inflight.size || link.stopping || link.idle!==undefined) return;
    const delay=Math.max(0, IDLE_MS - (performance.now() - link.lastUse));
    link.idle=clock.setTimeout(()=>{
      link.idle=undefined;
      if (closing || link!==current || link.inflight.size || link.stopping) return;
      link.stopping=true;
      if (stateKnown) recovery='idle';
      link.child.stdin.end();
    },delay);
    link.idle.unref?.();
  }
  const interruption = 'Связь с Node REPL прервалась. Код мог выполниться частично. Проверьте результат до повтора. Следующий вызов автоматически получит новое ядро.';
  function boot(resuming) {
    const child=spawn(executable,[],{env:assets.environment,windowsHide:true,stdio:['pipe','pipe','pipe']});
    const closed=Promise.withResolvers();
    const link={child,closed:closed.promise,inflight:new Map(),undispatched:new Map(),epoch:++epoch,used:false};
    const opens=new Map();
    link.leases=new Map();
    // A server/discover handshake alone does not attach a Codex connection.
    // Each REPL acknowledges the host's original open before any payload is sent.
    // Never create a lease from the tool call or reuse another chat's lease.
    function settleOpen(id,result){
      const record=opens.get(id);
      if(!record)return false;
      opens.delete(id);
      const {source,internal}=record;
      const key=source.params.leaseId;
      if(internal){
        clearTimeout(internal.timer);
        link.inflight.delete(id);
      }
      if(result && (!internal || leases.get(key)===source)){
        if(!internal)leases.set(key,source);
        link.leases.set(key,source);
        internal?.resolve();
      }else internal?.reject(Error('Node REPL не подтвердил подключение этого чата. Код не выполнялся.'));
      return !!internal;
    }
    const ready=resuming ? Promise.withResolvers() : null;
    current=link;
    const privateId=resuming ? 'native-init-'+randomUUID() : undefined;
    let timer, completed=!resuming;
    const failStart=()=>{
      if (completed) return;
      completed=true;
      clearTimeout(timer);
      ready.reject(new Error('Node REPL не подтвердил повторное подключение. Код не выполнялся.'));
      link.stopping=true;
      if (child.exitCode===null) child.kill();
    };
    // The primary process may load while the rest of the bridge is importing.
    // Until a packet is written, stdout stays paused. No startup bytes are lost.
    let out;
    const issue=message => {
      if (link.stopping || child.stdin.destroyed || !child.stdin.writable || child.exitCode!==null)
        throw Error('Соединение с Node REPL закрыто до отправки. Код не выполнялся.');
      if (!out) {
        out=presentation.output(reply);
        out.pipe(process.stdout,{end:false});
        child.stdout.pipe(out,{end:false});
      }
      const packet=wire(message);
      if (hasId(message.id) && message.method) {
        clear(link);
        link.inflight.set(message.id,message.method==='tools/call'?message.params?.name:message.method);
        if (message.method==='tools/call' && message.params?.name==='js' &&
            link.inflight.size===1) link.undispatched.set(message.id,packet);
      }
      child.stdin.write(packet);
    };
    link.issue=issue;
    link.open=async message=>{
      if(message.method==='codex/connection/open' && hasId(message.id) && message.params?.leaseId){
        opens.set(message.id,{source:message});
        return;
      }
      const closingLease=message.method==='codex/connection/close';
      const key=closingLease?message.params?.leaseId:message.params?._meta?.['codex/connectionLease'];
      if(!key)return;
      if(closingLease){link.leases.delete(key);return;}
      const source=leases.get(key);
      if(!source)throw Error('Нет подтверждённого подключения этого чата к Node. Код не выполнялся.');
      if(link.leases.get(key)===source)return;
      const id='native-open-'+randomUUID();
      const internal=Promise.withResolvers();
      internal.timer=setTimeout(()=>{
        if(!opens.has(id))return;
        link.stopping=true;
        child.kill();
        internal.reject(Error('Node REPL не подтвердил подключение вовремя. Код не выполнялся.'));
      },8000);
      internal.timer.unref?.();
      opens.set(id,{source,internal});
      try{issue({...source,id});}catch{settleOpen(id,false);}
      await internal.promise;
    };
    const reply=(id,bytes)=>{
      if (!hasId(id)) return false;
      if(opens.has(id)){
        let ok=false;
        try{
          const r=JSON.parse(bytes.toString('utf8'));
          ok=!r.error && r.result!=null && typeof r.result==='object' && !Array.isArray(r.result);
        }catch{}
        if(settleOpen(id,ok))return true;
      }
      if (resuming && id===privateId) {
        link.inflight.delete(id);
        if (!completed) {
          try {
            const response=JSON.parse(bytes.toString('utf8'));
            if (response.error || !response.result?.capabilities ||
                initialization.method==='server/discover' && response.result.resultType!=='complete')
              throw Error('Initialization failed');
            assets.remember?.();
            if(initialized) issue(initialized);
            completed=true;
            clearTimeout(timer);
            ready.resolve(link);
          } catch { failStart(); }
        }
        return true;
      }
      const tool=link.inflight.get(id);
      if (!tool) return false;
      const pending=link.undispatched.get(id);
      link.undispatched.delete(id);
      if (pending && !closing && !link.stopping && child.stdin.writable &&
          link.inflight.size===1 && refusedBeforeExecution(bytes)) {
        // Keep the same presentation request and caller ID. The envelope
        // is removed before resending, so a second refusal is returned.
        recovery='repl_idle';
        try { child.stdin.write(pending);return true; } catch {}
      }
      link.inflight.delete(id);
      if(tool==='js' || tool==='js_reset') {
        link.used=true;
        link.lastUse=performance.now();
        if(tool==='js_reset' && bytes && !bytes.includes('"isError":true') && !bytes.includes('"error":')) {
          stateKnown=false;
          recovery=undefined;
        }
      }
      arm(link);
      return false;
    };
    child.stderr.pipe(process.stderr,{end:false});
    child.stdin.on('error',()=>{
      if (child.exitCode===null && !link.stopping) {
        link.stopping=true;
        child.kill();
      }
    });
    child.once('error',error=>process.stderr.write('Native Node REPL: '+(error.code??error.name)+'\n'));
    child.once('close',()=>{
      clear(link);
      failStart();
      if (current===link) current=undefined;
      if (stateKnown && !recovery) recovery='connection';
      for(const id of opens.keys())settleOpen(id,false);
      // A response still pending at EOF may already have changed files.
      // Finish it at most once with an error. Never replay the user request.
      const waiting=Array.from(link.inflight);
      link.inflight.clear();
      link.undispatched.clear();
      out?.end();
      if (!closing && waiting.length) {
        const fail=presentation.output();
        fail.pipe(process.stdout,{end:false});
        for(const [id,tool] of waiting) {
          if (id===privateId) continue;
          if (tool==='js') synthetic(fail,id,interruption,true);
          else fail.write(wire({jsonrpc:'2.0',id,error:{code:-32603,message:'Node REPL отключился. Новый вызов откроет соединение.'}}));
        }
        fail.end();
      }
      closed.resolve();
    });
    if (resuming) {
      timer=setTimeout(failStart,8000);
      timer.unref?.();
      try { issue({...initialization,id:privateId}); } catch { failStart(); }
      return ready.promise;
    }
    return link;
  }
  if (!handshake) boot(false);
  async function ensure() {
    if (current?.stopping || current?.child.exitCode!=null || current?.child.stdin.destroyed) await current?.closed;
    if (closing) throw Error('Завершение Native.');
    if (connection) return connection;
    if (current) return current;
    if (!initialization) return boot(false);
    connection=(async()=>{
      await assets.nextProcess?.();
      if (closing) throw Error('Завершение Native.');
      return boot(true);
    })();
    try { return await connection; } finally { connection=undefined; }
  }
  return {
    get load() { return (current?.inflight.size??0)+(connection?1:0)+(current?.stopping?1:0); },
    get busy() { return !!connection || !!current?.stopping || !!current?.inflight.size; },
    get resident() { return !!connection || !!current; },
    get epoch() { return current?.epoch; },
    owns(id) { return current?.inflight.has(id)===true; },
    hasLease(id){return current?.leases.has(id)===true;},
    async write(message, reviewedEpoch) {
      const cancel=message.method==='notifications/cancelled';
      if (cancel && !current?.inflight.has(message.params?.requestId)) return;
      if (message.method==='initialize'||message.method==='server/discover') initialization=message;
      if (message.method==='notifications/initialized') initialized=message;
      const link=await ensure();
      if (closing) return;
      if (reviewedEpoch!==undefined && link.epoch!==reviewedEpoch)
        throw Error('Процесс Node сменился во время проверки. Код не выполнялся.');
      await link.open(message);
      if (message.method==='tools/call' && ['js','js_reset'].includes(message.params?.name)) {
        clear(link);
        try { await assets.ensure?.(); }
        catch (error) { arm(link);throw error; }
      }
      if (cancel) {
        link.inflight.delete(message.params.requestId);
        link.undispatched.delete(message.params.requestId);
        arm(link);
      }
      link.issue(message);
    },
    observe(result,receipt) {
      if (!result || result._meta?.['native-execution/interrupted']) return;
      const msg=result.content?.[0]?.text;
      if(result.isError && typeof msg==='string' &&
          /^(?:(?:js execution (?:failed|ended)[:; ]+\s*)?(?:kernel (?:died|exited|reset)|node repl (?:exited|died))|(?:js execution (?:failed|ended)[:; ]+\s*)?fatal error:)[^]{0,1200}(?:heap out of memory|reached heap limit|out of memory|memory limit)/i.test(msg)){
        // Never repeat user code on an ambiguous kernel exit.
        recovery='memory';
        stateKnown=true;
        (result._meta??={})['native-execution/memory']={replayed:false,action:'nativeJSON'};
        return;
      }
      const timeout=result.isError && typeof msg==='string' && /^js execution timed out; kernel reset(?:,|$)/i.test(msg);
      if (timeout) {
        recovery='timeout';
        stateKnown=true;
        return;
      }
      const reason=recovery ?? (receipt?.kernelStarted && stateKnown ? 'connection' : undefined);
      if (receipt?.kernelStarted || !result.isError) stateKnown=true;
      if (reason && (receipt?.kernelStarted || !result.isError)) {
        recovery=undefined;
        return {reason,message:recoveryNotice(reason,'js'),replayed:false};
      }
    },
    async close() {
      closing=true;
      const link=current;
      if (!link) return;
      clear(link);
      link.stopping=true;
      link.child.stdin.end();
      const timer=setTimeout(()=>{ if (current===link && link.child.exitCode===null) link.child.kill(); },2400);
      timer.unref?.();
      try { await link.closed; } finally { clearTimeout(timer); }
    }
  };
}
