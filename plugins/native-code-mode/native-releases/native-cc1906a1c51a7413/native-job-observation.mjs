// Waiting must not keep a copy of every timed-out request on a long-lived job.
// One completion listener per outstanding promise. Each waiter detaches as soon
// as its own deadline expires, including the losing branches of "any".
const listeners = new WeakMap();

function subscribe(done, notify) {
  let set = listeners.get(done);
  if (!set) {
    listeners.set(done, set = new Set());
    const complete = () => {
      listeners.delete(done);
      for (const callback of set) callback();
      set.clear();
    };
    done.then(complete, complete);
  }
  set.add(notify);
  return () => set.delete(notify);
}

export function waitForJobs(promises, ms, mode = 'any', signal) {
  if (!promises.length) return Promise.resolve(true);
  if (!ms || signal?.aborted) return Promise.resolve(false);
  return new Promise(resolve => {
    let remaining = mode === 'all' ? promises.length : 1;
    const off = promises.map(done => subscribe(done, () => {
      if (--remaining === 0) finish(true);
    }));
    const expire = () => finish(false);
    const timer = setTimeout(expire, ms);
    signal?.addEventListener('abort', expire, {once:true});
    function finish(complete) {
      clearTimeout(timer);
      for (const remove of off) remove();
      signal?.removeEventListener('abort', expire);
      resolve(complete);
    }
  });
}

const messages = {
  running:'выполняется', stopping:'останавливается', completed:'готово', no_matches:'совпадений нет',
  failed:'ошибка', error:'ошибка среды', timeout:'истекло время', cancelled:'отменено',
  unavailable:'недоступно в этом чате или профиле', unknown:'итог неизвестен после переподключения',
};

// Only the owner can resolve IDs. Do not load stdout, code, the command line,
// or arbitrary user-provided metadata in order to answer a status question.
export async function observeJobs(args, resolve, snapshot, signal) {
  const references = args.job_ids.map(id => resolve(id.toLowerCase()));
  const running = references.filter(item => item?.done && !item.finished);
  const mode = args.wait_for ?? 'any';
  if (mode === 'all' || running.length === references.length) {
    await waitForJobs(running.map(item => item.done), args.wait_total_ms ?? args.wait_ms ?? 0, mode, signal);
  }
  const now = Date.now();
  const jobs = references.map((ref,index) => {
    const job_id = args.job_ids[index].toLowerCase();
    if (!ref) return {job_id, state:'unavailable'};
    const info = snapshot(ref, now);
    if (!Object.hasOwn(messages,info?.state)) return {job_id, state:'unknown'};
    const {state, exit_code, signal, elapsed_ms, session_lost, stdout_bytes, stderr_bytes} = info;
    return {job_id,state,exit_code:exit_code ?? null,signal:signal ?? null,
      ...(info.validation && {validation:info.validation}),
      ...(Number.isSafeInteger(elapsed_ms) && {elapsed_ms:Math.max(0, elapsed_ms)}),
      ...(Number.isSafeInteger(stdout_bytes) && {stdout_bytes}),
      ...(Number.isSafeInteger(stderr_bytes) && {stderr_bytes}),
      ...(session_lost && {session_lost:true})};
  });
  const count = states => jobs.filter(job => states.includes(job.state)).length;
  const pending = count(['running','stopping']);
  const succeeded = count(['completed','no_matches']);
  const unknown = count(['unknown','unavailable']);
  const failed = jobs.length-pending-succeeded-unknown;
  // Keep process counts independent of application checks. A completed
  // process can have discovered invalid rows. No original output is loaded.
  const invalid=jobs.filter(j=>j.validation?.ok===false).length;
  const summary = {jobs,pending,succeeded,failed,unknown,...(invalid&&{validation_failed:invalid})};
  const text = jobs.map(({job_id,state,exit_code,elapsed_ms,signal,validation},i) => {
    const title=references[i]?.title?.trim().replace(/\s+/gu,' ').slice(0,90).toWellFormed();
    return [String(i+1)+'. '+(title||job_id.slice(0,8)),messages[state],
      validation?.ok===false?'проверка выявила ошибки':validation?.review_required?'требуется сверка':'',
      exit_code == null || (exit_code===0 && state==='completed') ? '' : 'код '+exit_code, signal ? 'сигнал '+signal : '',
      elapsed_ms == null ? '' : elapsed_ms+' мс'].filter(Boolean).join(' · ');
  }).join('\n');
  const title = args.title?.trim() || 'Проверить фоновые запуски ('+jobs.length+')';
  return {
    content:[{type:'text',text}],
    ...(args.output_format === 'raw' && {structuredContent:summary}),
    _meta:{'native-execution/title':title,'native-execution/job-group':jobs.map(j=>j.state)},
    ...(failed || unknown ? {isError:true} : {}),
  };
}
