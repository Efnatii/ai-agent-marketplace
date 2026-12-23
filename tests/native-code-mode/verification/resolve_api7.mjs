// Example for the read-only KNS SDK test. Reject inconsistent data rather than
// silently using an identifier from a different field or an incomplete source.
export async function fromSdk({owner, id, revision, pages}, sha256) {
  const m=/^([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*\/\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)$/.exec(owner)
  if(!m || !/^template\.[a-z0-9_.-]+$/.test(id)) throw Error('Неоднозначный владелец или идентификатор')
  const [, ,children,collection,item]=m
  const data=pages.replace(/\r\n/g,'\n').split(/\n- `(?=template\.)/).slice(1)
  if(!data.length) throw Error('Нет страниц примера')
  let offset=0,total,checksum,body=''
  for(const [i,chunk] of data.entries()){
    const [header,range,...lines]=chunk.split('\n')
    const hit=/^([^`]+)` · revision (\d+) · `catalog_source_page` · source SHA-256 `([a-f0-9]{64})`\.$/.exec(header)
    const bounds=/; offset=(\d+); limit=(\d+); показано=(\d+)\/(\d+); .*?next_offset=(\d+|None); .*?end_reached=(True|False)\.$/.exec(range)
    if(!hit || !bounds || hit[1]!==id || +hit[2]!==revision || (checksum && checksum!==hit[3]))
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
  const top=[...new Set(Array.from(body.matchAll(/^\s*\w+\s*=\s*cast\(document,\s*["']\w+["']\)\.(\w+)\s*$/gm),x=>x[1]))]
  if(top.length!==1 || !body.includes('cast(part.'+children+', "'+collection+'")') ||
     !body.includes('collection.'+item+'('))throw Error('Пример не подтвердил метод')
  return {top:top[0], children, item, source:id}
}
