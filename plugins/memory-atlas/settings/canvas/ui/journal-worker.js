'use strict';
// Регулярные выражения и сортировка выполняются только здесь. Хозяин может
// уничтожить этот Worker, даже когда движок RegExp занят одним совпадением.
const compare=new Intl.Collator('ru',{numeric:true,sensitivity:'base'}).compare;
const time=new Intl.DateTimeFormat('ru',{day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'});
const format=s=>s?time.format(new Date(s)):'';
const day=s=>{
  if(!s)return '';
  const d=new Date(s);
  return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
};
let rows=[],expanded=null,projects={},dict={},selection=[],signature='';
const status=k=>dict.stages[k]||k||'Событие';
function level(x){
  if(x.past)return 'past';
  if(['error','interrupted','invalid','size','failed'].includes(x.stage))return 'error';
  if(x.issue||['conflict','review','protected','exists','duplicate','consent'].includes(x.stage))return 'review';
  if(x.stage==='stopped')return 'stopped';
  if(x.stage==='waiting'||x.summaryStage==='waiting'&&['sent','sealed'].includes(x.stage))return 'waiting';
  if(x.done===false)return 'working';
  return 'done';
}
function hydrate(x){
  const group=level(x);
  const area=projects.get(x.project)||(x.project?'Проект недоступен':x.token?'Хранилище':'Устройство');
  const operation=dict.ops[x.op]||(x.pass>1?'Ответ '+x.pass:dict.kinds[x.kind]);
  const state=x.issue&&x.stage==='ready'?'С замечаниями':status(x.stage);
  const engine=dict.engines[x.engine]||'';
  const providers=(x.providers||[]).map(p=>dict.providers[p.name]||p.name);
  const extra=[x.note,x.transfer,x.token,x.id,x.root,x.parent,x.previous,x.batch,x.project,operation,state,area,dict.kinds[x.kind],x.stage,
    x.at,format(x.at),x.pass?'Ответ '+x.pass:'',x.batchSize?'Проход '+x.batchPosition+' из '+x.batchSize:'',engine,...providers,...x.models||[],
    ...(x.providers||[]).flatMap(p=>[p.issue,p.name,p.kind]),
    ...(x.index==null?x.steps||[]:[]).flatMap(v=>[v.note,status(v.stage),v.stage,format(v.at)])].filter(Boolean);
  return {x,area,group,operation,state,engine,providers,extra,day:day(x.at)};
}
function expand({x}){
  if(!x.steps?.length)return [hydrate(x)];
  return x.steps.map((v,index)=>{
    const last=index===x.steps.length-1;
    const item={...x,index,key:x.key+':'+index,at:v.at||null,derived:v.derived,stage:v.stage,note:v.note,
      ms:v.ms??(last&&v.at?x.ms:undefined),issue:last&&x.issue,done:last?x.done:true,past:!last,
      transfer:v.transfer,summaryStage:x.stage,versioned:last&&x.versioned};
    return hydrate(item);
  });
}
function find(p,offset,size){
  if(p.from&&p.to&&p.from>p.to)throw Error('Начальная дата позже конечной.');
  const key=JSON.stringify(p);
  if(key!==signature){
    const text=p.q;
    let match=null;
    if(text){
      let re;
      try{re=new RegExp(p.regex?text:text.replace(/[.*+?^\x24{}()|[\]\\]/g,'\\$&'),p.sensitive?'u':'iu');}
      catch{throw Error('Ошибка в регулярном выражении. Проверьте скобки и знаки повтора.');}
      match=s=>{const m=re.exec(s);return m?[m.index,m.index+m[0].length]:null;};
    }
    const list=[];
    if(p.events&&!expanded)expanded=rows.flatMap(expand);
    for(const row of p.events?expanded:rows){
      const {x,group,day,area,operation,state}=row;
      if(p.project&&p.project!==(x.project||'@')||p.kind&&!(x.kind===p.kind||p.kind==='web'&&x.providers?.length||p.kind==='version'&&x.versioned)||
         p.status&&p.status!==group||p.from&&day<p.from||p.to&&(!day||day>p.to))continue;
      let hit=null;
      if(match){
        for(const t of [x.title,...row.extra]){
          const range=match(t);
          if(range){hit={text:t,range};break;}
        }
        if(!hit)continue;
      }
      const sort=({at:x.at,project:area,title:x.title,kind:operation,stage:state,ms:x.ms})[p.sort];
      list.push({row,sort,hit});
    }
    list.sort((a,b)=>{
      // Неизвестные длительности остаются внизу в обоих направлениях.
      if((a.sort==null)!==(b.sort==null))return a.sort==null?1:-1;
      const v=p.sort==='ms'?(a.sort??0)-(b.sort??0):p.sort==='at'?(a.sort||'').localeCompare(b.sort||''):compare(a.sort,b.sort);
      // При одинаковой миллисекунде учитываем номер этапа. Десятый идёт за девятым.
      const tie=compare(a.row.x.key,b.row.x.key);
      return (p.asc?v:-v)||(b.row.x.at||'').localeCompare(a.row.x.at||'')||(p.sort==='at'&&!p.asc?-tie:tie);
    });
    signature=key;selection=list;
  }
  const start=Math.min(Math.max(0,offset),Math.floor(Math.max(0,selection.length-1)/size)*size);
  const page=selection.slice(start,start+size).map(({row,hit})=>{
    const {x,group,area,operation,state,engine,providers}=row;
    return {...x,group,area,operation,state,engineLabel:engine,providerNames:providers,hit};
  });
  return {page,offset:start,count:selection.length,total:p.events?expanded.length:rows.length};
}
self.onmessage=({data:d})=>{
  try{
    if(d.init){
      signature='';selection=[];dict=d.dict;
      projects=new Map(d.projects.map(p=>[p.id,p.title]));
      rows=d.init.map(hydrate);
      expanded=null;
      self.postMessage({ready:true});return;
    }
    self.postMessage({seq:d.seq,...find(d.filters,d.offset,d.size)});
  }catch(e){self.postMessage({seq:d.seq,error:e.message||'Не удалось применить фильтры.'});}
};
