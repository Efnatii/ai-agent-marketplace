// Client-side recipe. The caller supplies already-authorized callbacks.
// Does not execute text returned by a tool or change the client's permissions.
export function checked(result) {
  if (!result || !Array.isArray(result.content)) throw new TypeError('Invalid MCP result');
  const record=result.structuredContent;
  const invalid=record?.job_id && (!['completed','running','stopping'].includes(record.state)
    || (record.state==='completed' && record.exit_code!==0));
  if (result.isError || invalid) {
    const message = result.content.find(b => b.type === 'text')?.text || 'Native call failed';
    throw Object.assign(new Error(message.slice(0, 480)), {result});
  }
  return result;
}
export async function finish(call, initial, {limitMs=90000, now=Date.now}={}) {
  const end = now() + limitMs;
  let r = initial;
  const id = initial?.structuredContent?.job_id;
  let revision;
  for (;;) {
    const data=r?.structuredContent;
    if (id && data?.job_id!==id) {
      checked(r);
      throw Object.assign(new Error('Job changed'),{result:r});
    }
    if (revision) {
      if (!Object.hasOwn(data,'source_revision')) {
        // Do not mutate the server's reply or replace its blocks, media, status or _meta.
        r={...r,structuredContent:{...data,source_revision:{...revision}}};
      } else if (['ref','version','lines'].some(k=>data.source_revision?.[k]!==revision[k])) {
        throw Object.assign(new Error('Source revision changed'),{result:r});
      }
    }
    checked(r);
    if (data?.state !== 'running' && data?.state !== 'stopping') return r;
    if (!revision && data?.source_revision) revision={...data.source_revision};
    if (!id) throw Object.assign(new Error('Missing job identifier'), {result:r});
    const left = Math.floor(end - now());
    if (left < 1) throw Object.assign(new Error('Still running'), {job:id, result:r});
    r = await call({title:'Дождаться расчёта', job_id:id, wait_ms:Math.min(15000,left), output_format:'raw'});
  }
}

// A thrown exception, a failed response, and an empty successful response are distinct.
// All settled branch outcomes remain available when the dependent call is skipped.
export async function stage(branches, use) {
  const outcomes = await Promise.allSettled(branches.map(run => Promise.resolve().then(run).then(checked)));
  if (outcomes.some(x => x.status === 'rejected')) return {ok:false, skipped:true, outcomes};
  try {
    const result = await use(outcomes.map(x => x.value));
    return {ok:true, outcomes, result:checked(result)};
  } catch (error) {
    return {ok:false, skipped:false, outcomes, error};
  }
}
function numberOf(r) {
  const data = r.structuredContent;
  if (data?.job_id && (data.state !== 'completed' || data.exit_code !== 0))
    throw new Error('Unconfirmed exit');
  const raw = data?.stdout?.text ?? r.content.filter(b => b.type === 'text').map(b => b.text).join('\n');
  if (!/^\d+$/.test(raw.trim()) || !Number.isSafeInteger(Number(raw))) throw new Error('Expected an integer');
  return Number(raw);
}
export async function example(call) {
  const request = async spec => finish(call, await call({...spec, output_format:'raw'}));
  const reads = [
    {title:'Сосчитать строки', language:'python', code:'print(19)'},
    {title:'Сосчитать столбцы', language:'powershell', code:'Write-Output 21'},
    {title:'Проверить поправку', language:'bun', source_type:'typescript',
     code:'const extra: number = 2;console.log(String(extra));'},
  ];
  const batch = await stage(reads.map(spec => () => request(spec)), values => {
    const numbers = values.map(numberOf);
    if (!Number.isSafeInteger(numbers.reduce((a,b) => a+b,0))) throw new Error('Range exceeded');
    const code = 'nodeRepl.write(String(' + JSON.stringify(numbers) + '.reduce((a,b) => a+b,0)))';
    return request({title:'Сложить три подтверждённых результата',code});
  });
  if (!batch.ok) throw Object.assign(new Error('Incomplete stage'), {batch});
  return {sum:numberOf(batch.result),batch};
}
