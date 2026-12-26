// Запускается внутри Code Mode. f — доверенная библиотека Native, input — явный набор путей.
// Никакая геометрия не подменяет спецификацию. Цена относится только к испытательной ведомости.
async function verifyProject(f,input){
  const plain=r=>r.content.filter(v=>v.type==='text').map(v=>v.text).join('\n');
  const quote={path:input.book,sheet:'Аппараты'}, control={path:input.book,sheet:'Контроль'};
  const graph=await f.run({
    sdk:async(_,c)=>plain(await c.call('mcp__kompas3d__kompas3d_search_sdk',{queries:['IPart7.Parts'],page_size:2})).includes('IPart7.Parts'),
    catalog:async(_,c)=>{
      const r=await c.call('mcp__kompas3d__kompas3d_search_catalog',{queries:['API7 TopPart обход IPart7 и разбор дерева компонентов существующей сборки КОМПАС'],kinds:['template'],page_size:2});
      const id=plain(r).match(/template\.[\w-]*object-access\b/);
      if(!id)throw Error('В каталоге не найден пример API7');
      return id[0];
    },
    api:{deps:['catalog'],run:async({catalog},c)=>{
      const r=await c.call('mcp__kompas3d__kompas3d_read_catalog',{source_requests:Array.from({length:6},(_,i)=>({item_id:catalog,revision:3,limit:40,offset:i*40}))});
      const v=plain(r);
      if(!v.includes('end_reached=True')||!v.includes('"complete": not unresolved,'))throw Error('Проверьте ревизию и число частей каталога');
      return {template:catalog,complete:true};
    }},
    drawing:async(_,c)=>c.data('document.read',{path:input.pdf,ocr:'off'},{title:'Прочитать обозначения на схеме',session_id:'project_pdf'}),
    geometry:async(_,c)=>{
      const code=[
        'import json, hashlib, pathlib',
        'src = pathlib.Path('+JSON.stringify(input.step)+')',
        'proof = pathlib.Path('+JSON.stringify(input.geometry)+')',
        'g = json.loads(proof.read_text("utf-8-sig"))',
        'with src.open("rb") as stream: digest = hashlib.file_digest(stream, "sha256").hexdigest()',
        'if digest != g["hash"]: raise ValueError("Обновите обмер модели")',
        'print(json.dumps(g,ensure_ascii=False))'
      ].join('\n');
      const r=await c.native({title:'Сверить STEP с обмером сборки',language:'python',session_id:'project_step',code});
      return JSON.parse(r.structuredContent.stdout.text);
    },
    bill:async(_,c)=>c.data('query',{tables:{bill:quote,control},sql:'SELECT "Позиция" AS tag, "Штук" AS quantity, "Цена" AS price, "Код" AS drawing, "Цепь" AS circuit FROM bill CROSS JOIN control WHERE "Проверено" = ? ORDER BY tag',parameters:['Да'],limit:500,plan:true},{title:'Сверить листы ведомости в DuckDB',session_id:'project_sql'}),
    reconciliation:{deps:['drawing','bill'],run:async({drawing,bill},c)=>{
      if(bill.next!=null||bill.count!==bill.total||!bill.total)throw Error('Нужна полная ведомость');
      if(!bill.rows.every(r=>r.drawing==='Э7'&&r.circuit==='AUX'))throw Error('Изменилась цепь контроля');
      return c.data('engineering.check',{source:bill.rows,require_all:true,requirements:drawing.engineering.tags},{title:'Проверить состав и стоимость по обозначениям'});
    }},
    projection:{deps:['geometry'],run:({geometry},c)=>c.data('view',{kind:'mesh',title:'Фрагмент сборки · тело '+geometry.mesh_solid_index,data:geometry.mesh},{title:'Показать одно тело обмеренной сборки'})}
  });
  if(!graph.ok)throw Error(JSON.stringify(Object.fromEntries(Object.entries(graph.errors).map(([k,v])=>[k,String(v)]))));
  const {drawing,geometry,bill,sdk,api,reconciliation:check}=graph.results;
  const profile=f.profile();
  const timeline=await f.data('view',{kind:'timeline',data:{trace:profile.trace},title:'Сопоставление источников'},{title:'Показать перекрытие и зависимости'});
  if(!sdk||!api.complete||!geometry.roots||!geometry.solid_occurrences)throw Error('Не подтверждена сборка или её интерфейс');
  return {ok:check.ok,exclusions:check.issues,api,sdk,trace:timeline.events,tools:profile.tools,
    drawing:bill.rows[0].drawing,circuit:bill.rows[0].circuit,labels:drawing.engineering.tags,
    step_hash:geometry.hash,solid_occurrences:geometry.solid_occurrences,size_mm:geometry.size_mm,
    amount:check.quoted_total,rows:check.rows.map(({tag,quantity,amount})=>({tag,quantity,amount}))};
}
