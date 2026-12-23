// Example for the read-only KNS SDK test. Reject inconsistent data rather than
// silently using an identifier from a different field or an incomplete source.
// The catalog/SDK intersection selects the example. No literal template
// identifier or model-written method name is trusted as a lookup key.
export function selectSource(sdk,catalog) {
  const candidates=new Map()
  const listed=new Set(Array.from(catalog.matchAll(/^[ \t]*- `(template\.[a-z0-9_.-]+)`/gm),x=>x[1]))
  for (const record of sdk.replaceAll('\r\n','\n').split(/^(?=- `)/m)) {
    const ref=/^- `(template\.[a-z0-9_.-]+)`[^\n]* · trusted(?: ·|$)/m.exec(record)
    if(!ref || !listed.has(ref[1])) continue
    const hits=[...record.matchAll(/^\s*Владелец: `(\w+\.\w+ \/ \w+\.\w+)`[^\n]*binding=native_verified\b/gm)]
    for(const [,owner] of hits)candidates.set(ref[1]+'\n'+owner,{id:ref[1],owner})
  }
  if(candidates.size!==1)throw Error('Не найден единственный проверенный источник')
  return candidates.values().next().value
}
export async function resolveChain({owner, id, revision, pages}, sha256) {
  const m=/^([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*\/\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)$/.exec(owner)
  if(!m || !/^template\.[a-z0-9_.-]+$/.test(id)) throw Error('Неоднозначный владелец или идентификатор')
  const [,part,children,collection,item]=m
  const data=pages.replace(/\r\n/g,'\n').split(/\n- `(?=template\.)/).slice(1)
  if(!data.length) throw Error('Нет страниц примера')
  let offset=0,total,checksum,body=''
  for(const [i,chunk] of data.entries()){
    const [header,range,...lines]=chunk.split('\n')
    const hit=/^([^`]+)` · revision (\d+) · `catalog_source_page` · source SHA-256 `([a-f0-9]{64})`\.$/.exec(header)
    const bounds=/; offset=(\d+); limit=(\d+); показано=(\d+)\/(\d+); .*?next_offset=(\d+|None); .*?end_reached=(True|False)\.$/.exec(range)
    if(hit && i===0 && revision===undefined) revision=Number(hit[2])
    if(!Number.isSafeInteger(revision) || revision<1 || !hit || !bounds || hit[1]!==id || +hit[2]!==revision || (checksum && checksum!==hit[3]))
      throw Error('Сменилась версия примера')
    checksum=hit[3]
    const [,from,limit,count,size,next,last]=bounds
    total??=+size
    if(offset!==+from || total!==+size || !+count || +count>+limit || lines[0]!=='```python' ||
       lines.at(-1)!=='```' || lines.at(-2)!=='' || lines.length-3!==+count)
      throw Error('Неполная или повторная страница')
    body+=lines.slice(1,-2).join('\n')+'\n'
    offset+=+count
    const final=i===data.length-1
    if(offset>total || final!==(offset===total) || final!==(last==='True') ||
       (final ? next!=='None' : next!==String(offset))) throw Error('Нарушен порядок страниц')
  }
  if(await sha256(body)!==checksum)throw Error('Текст отличается от версии каталога')
  const top=[...new Set(Array.from(body.matchAll(/^\s*\w+\s*=\s*cast\(document,\s*["'](\w+)["']\)\.(\w+)\s*$/gm),x=>x[1]+'.'+x[2]))]
  const rows=body.split('\n').map(s=>s.trim()).filter(s=>s && !s.startsWith('#'))
  const member=rows.find(line=>line.includes('collection.'+item+'('))
  if(top.length!==1 || !rows.includes('collection = cast(part.'+children+', "'+collection+'")') ||
     !member)throw Error('Пример не подтвердил метод')
  const loop=/collection\.\w+\((\w+)\).*\bfor (\w+) in range\(collection\.Count\)/.exec(member)
  const first=loop && loop[1]===loop[2] ? 0 : null
  const fields={top:top[0].split('.')[1], children, item, source:id}
  return {fields,root:top[0],children:part+'.'+children,member:collection+'.'+item,first,revision,checksum}
}

export async function fromSdk(input,sha256){
  return (await resolveChain(input,sha256)).fields
}
