'use strict';
// Координаты относятся к проекту. Масштаб и состояние обработки меняют детализацию, но не состав графа.
window.AtlasPlacement=(()=>{
  const clip=(x,a,b)=>Math.min(b,Math.max(a,x));
  const hub=x=>x.activity||x.role==='answer';
  function settle(points,nodes,locked,size,iterations,links=[],origin=null){
    const all=nodes.map((n,i)=>{
      const p=points.get(n.id),[w,h]=size(n);
      return {n,i,p,w,h,base:{...p},keep:locked.has(n.id)};
    });
    if(!all.length||all.every(x=>x.keep))return points;
    const byId=new Map(all.map(e=>[e.n.id,e]));
    const stepX=all.reduce((m,x)=>Math.max(m,x.w),1),stepY=all.reduce((m,x)=>Math.max(m,x.h),1);
    const pairs=[];
    for(const e of links){
      const a=byId.get(e.from),b=byId.get(e.to);
      if(!a||!b||a.keep&&b.keep)continue;
      const weak=['ссылается','метка','сходство'].includes(e.kind);
      const base=e.kind==='ответ'?1.16:e.kind==='материал'?.93:e.kind==='продолжение'?1.72:1.28;
      pairs.push([a,b,base,weak?(links.length>95?.047:.026):e.kind==='ответ'?.29:.106]);
      a.degree=(a.degree||0)+1;b.degree=(b.degree||0)+1;
    }
    const rounds=origin?iterations:all.length>3000?11:all.length>680?19:iterations;
    for(let k=0;k<rounds;k++){
      const cooling=Math.min(1,(rounds-k-5)/Math.max(1,rounds*.43));
      if(cooling>0&&pairs.length){
        // Учитываем малую степень узла сильнее. Общий источник тяготеет к своим вопросам.
        for(const [a,b,base,force] of pairs){
          const x=b.p.x-a.p.x,y=b.p.y-a.p.y,d=Math.hypot(x/167,y/113)||.001;
          const diff=clip((d-base)/d,-.55,.93)*force*cooling;
          const shift=(u,sign)=>{
            if(u.keep)return;
            const pull=sign*diff*(hub(u.n)?.66:1)/Math.sqrt(u.degree);
            u.p.x+=x*pull;u.p.y+=y*pull;
          };
          shift(a,1);shift(b,-1);
        }
        for(const q of all)if(!q.keep){
          const anchor=(q.n.activity?.059:q.n.role==='section'?.039:.018)*cooling;
          q.p.x+=(q.base.x-q.p.x)*anchor;
          q.p.y+=(q.base.y-q.p.y)*anchor;
        }
      }
      // Пространственный индекс учитывает только соседние ячейки. Это важно для всего каталога.
      const bins=new Map();
      let moves=0;
      for(const a of all){
        const col=Math.floor(a.p.x/stepX),row=Math.floor(a.p.y/stepY);
        for(let c=col-1;c<=col+1;c++)for(let r=row-1;r<=row+1;r++){
          const group=bins.get(c*1000003+r);
          if(!group)continue;
          for(const b of group){
            if(a.keep&&b.keep)continue;
            if(origin){
              const p=origin.get(a.n.id),q=origin.get(b.n.id);
              if(p.x===a.p.x&&p.y===a.p.y&&q.x===b.p.x&&q.y===b.p.y)continue;
            }
            const w=(a.w+b.w)*.5,h=(a.h+b.h)*.5;
            const x=a.p.x-b.p.x,y=a.p.y-b.p.y;
            const dx=w-Math.abs(x),dy=h-Math.abs(y);
            if(dx<=.08||dy<=.08)continue;
            const hAxis=dx/w<dy/h;
            const diff=(hAxis?dx:dy)+.45;
            const key=hAxis?'x':'y',sign=(hAxis?x:y)<0?-1:1;
            const head=a.keep?0:b.keep?1:.5;
            a.p[key]+=sign*diff*head;
            b.p[key]-=sign*diff*(1-head);
            moves++;
          }
        }
        const cell=col*1000003+row;
        if(!bins.has(cell))bins.set(cell,[]);
        bins.get(cell).push(a);
      }
      if(!moves&&(!pairs.length||cooling<=0))break;
    }
    return points;
  }
  // В разных обзорах раздел и его выдача принадлежат своему вопросу.
  // Общие материалы имеют единственный адрес на полотне и несколько входящих рёбер.
  function dense(model){
    return model.nodes.length>=12||model.nodes.filter(n=>n.activity).length>=3||
      model.nodes.length>=14&&model.edges.some(e=>e.kind==='материал');
  }
  function library(model,paper=false){
    const headings=model.nodes.filter(n=>n.role==='section'&&!n.basis);
    if(!paper&&!dense(model))return null;
    const byId=new Map(model.nodes.map(n=>[n.id,n])),keys=new Map(),groups=[],zone=new Map(),sections=new Set();
    const boundary=new Set(),roots=new Set(),links=new Map(),repeated=new Map(),sources=new Set();
    const palette=['#8dbdff','#79e1d1','#c2a0ff','#ffb890','#86dbfa','#e9a7d7','#acdda4','#f1cd8d'];
    for(const n of headings){
      const name=String(n.title||n.name||n.id).replace(/\s*·\s*[\d\s\u00a0]+$/u,'').trim();
      const key=name.toLocaleLowerCase('ru');
      if(!keys.has(key)){
        const index=groups.length;
        const g={key,name,index,color:palette[index%palette.length],heads:[],members:[],adjacent:new Map()};
        groups.push(g);keys.set(key,g);
      }
      const g=keys.get(key);
      g.heads.push(n);zone.set(n.id,g);sections.add(n.id);
    }
    const bridge=(x,y)=>{if(!links.has(x))links.set(x,[]);links.get(x).push(y);};
    for(const {from,to,kind} of model.edges){
      if(!byId.has(from)||!byId.has(to))continue;
      if(kind==='материал'&&sections.has(from)&&!zone.has(to)&&!hub(byId.get(to))){
        const g=zone.get(from);g.members.push(byId.get(to));zone.set(to,g);
      }
      if(kind==='раздел'&&sections.has(to))boundary.add(from);
      if(!['материал','раздел','ссылается','метка','сходство'].includes(kind)){
        bridge(from,to);bridge(to,from);
      }
    }
    if(!paper&&headings.length&&zone.size-sections.size<12&&model.nodes.length<35)return null;
    for(const n of model.nodes){
      if(n.catalogue&&n.role==='answer'||boundary.has(n.id)){
        boundary.add(n.id);roots.add('a'+(n.root||n.request||''));
      }
    }
    // Близкие разделы ставим рядом, связь между заметками не смешивает сами разделы.
    const join=(a,b)=>a.adjacent.set(b,(a.adjacent.get(b)||0)+1);
    const peers=new Map();
    const near=(a,b)=>{if(!peers.has(a))peers.set(a,new Set());peers.get(a).add(b);};
    for(const e of model.edges){
      const a=zone.get(e.from),b=zone.get(e.to);
      if(a&&b&&a!==b){join(a,b);join(b,a);}
      if(a&&a===b&&e.kind!=='материал'){near(e.from,e.to);near(e.to,e.from);}
      if(e.kind==='совпадение'&&b)sources.add(e.to);
    }
    for(const g of groups){
      const sorted=g.members.slice().sort((a,b)=>Number(sources.has(b.id))-Number(sources.has(a.id))||
        (peers.get(b.id)?.size||0)-(peers.get(a.id)?.size||0));
      const visited=new Set(),order=[];
      for(const n of sorted){
        if(visited.has(n.id))continue;
        const a=[n.id];visited.add(n.id);
        for(let i=0;i<a.length;i++){
          const id=a[i];order.push(byId.get(id));
          for(const k of peers.get(id)||[])if(!visited.has(k)&&zone.get(k)===g&&!sections.has(k)){
            visited.add(k);a.push(k);
          }
        }
      }
      g.members=order;
    }
    const cards=[],outside=model.nodes.filter(n=>!zone.has(n.id));
    const assigned=new Map(),queue=[];
    const add=(n,g,d)=>{
      if(!n||zone.has(n.id)||assigned.has(n.id))return;
      assigned.set(n.id,g);queue.push(n);
      if(d===1)g.answers.push(n);
      if(d===2)g.more.push(n);
    };
    for(const n of outside)if(n.activity){
      const g={n,answers:[],more:[],overview:roots.has(n.id)};
      cards.push(g);add(n,g,0);
    }
    for(const g of cards)for(const id of links.get(g.n.id)||[]){
      const n=byId.get(id);
      if(n?.role==='answer'&&(!n.root||'a'+n.root===g.n.id))add(n,g,1);
    }
    for(let i=0;i<queue.length;i++){
      const n=queue[i];
      for(const id of links.get(n.id)||[])add(byId.get(id),assigned.get(n.id),2);
    }
    for(const n of outside)if(!assigned.has(n.id)){
      const g={n,answers:[],more:[],overview:false};cards.push(g);add(n,g,0);
    }
    const counts=new Map();
    for(const g of cards){
      if(g.n.role!=='query'||!g.n.title)continue;
      counts.set(g.n.title,1+(counts.get(g.n.title)||0));
    }
    const main=cards.filter(g=>g.overview),other=cards.filter(g=>!g.overview);
    // Два одинаковых запроса различимы и при совпадающих названиях разделов.
    const same=new Map();
    for(const g of cards){
      const k=String(g.n.title||'').trim();if(!k)continue;
      if(!same.has(k))same.set(k,[]);
      same.get(k).push(g);
    }
    for(const set of same.values())if(set.length>1)for(const [i,g] of set.entries()){
      repeated.set(g.n.id,i+1);
      if(g.answers.length===1)repeated.set(g.answers[0].id,i+1);
    }
    return {groups,zone,sections,roots,boundary,byId,cards,main,other,repeated,counts,assigned,sources};
  }
  // Это граф для расчёта координат. На полотно попадают только исходные узлы и рёбра.
  function pack(atlas,model,scale,sheet){
    const parts=[...atlas.main,...atlas.groups,...atlas.other],tau=Math.PI*2;
    const cell=new Map(),pairs=new Map();
    const areas=parts.map((g,i)=>{
      const core=g.heads||[g.n,...g.answers],leaves=g.members||g.more;
      const hole=g.heads?1.24+Math.sqrt(core.length-1)*.51:core.length===1?(sheet?1.17:.92):1.72+Math.sqrt(core.length-2)*.41;
      const r=g.envelope||Math.sqrt(hole*hole+leaves.length*(sheet?.57:.47))+(sheet?.69:.56);
      const area={g,id:'r'+i,i,r,core,leaves,hole,adj:new Map(),weight:0,x:0,y:0};
      for(const n of [...core,...leaves])cell.set(n.id,area);
      return area;
    });
    for(const {from,to,kind} of model.edges){
      const a=cell.get(from),b=cell.get(to);if(!a||!b||a===b)continue;
      const key=a.i<b.i?a.id+'-'+b.id:b.id+'-'+a.id;
      if(!pairs.has(key))pairs.set(key,{a,b,score:0});
      pairs.get(key).score+=kind==='раздел'?3.9:['редакция','продолжение','опубликовано'].includes(kind)?6:
        ['ссылается','сходство','метка'].includes(kind)?.43:1.9;
    }
    for(const {a,b,score} of pairs.values()){
      const w=Math.log1p(score)+.056*Math.min(score,220);
      a.adj.set(b,w);b.adj.set(a,w);a.weight+=w;b.weight+=w;
    }
    // Повторные обращения к одной теме занимают общее место. Расчёт групп
    // использует исходные рёбра. У каждого вопроса сохраняются свои ответы и позиции.
    if(areas.length>160&&!atlas.packed){
      const batches=new Map();
      for(const a of areas){
        const n=a.g.n;
        const key=n?.role==='query'&&!a.g.overview&&atlas.counts?.get(n.title)>1?'query/'+n.title:a.id;
        if(!batches.has(key))batches.set(key,[]);
        batches.get(key).push(a);
      }
      if(batches.size<areas.length*.82){
        const summaries=[];
        for(const areas of batches.values()){
          if(areas.length===1){
            const one=areas[0];
            summaries.push({n:one.core[0],answers:one.core.slice(1),more:one.leaves,overview:one.g.overview,envelope:one.r,areas});
            continue;
          }
          const subnodes=areas.flatMap(a=>[...a.core,...a.leaves]);
          const outer=areas.map(a=>a.r).sort((a,b)=>a-b);
          const spacing=outer[Math.floor(outer.length*.55)]*(sheet?1.7:1.54);
          let envelope=0;
          for(const [j,a] of areas.entries()){
            const t=2.39996323*j+areas[0].i*1.083,d=Math.sqrt(j)*spacing;
            a.local={x:Math.cos(t)*d,y:Math.sin(t)*d};envelope=Math.max(envelope,d+a.r);
          }
          summaries.push({n:subnodes[0],answers:[],more:subnodes.slice(1),areas,envelope:envelope+.38});
        }
        // В большой истории источники иначе стягиваются в один центр. Распределяем
        // серии вокруг их наиболее связанного раздела, изолированные оставляем отдельно.
        const heads=summaries.filter(s=>s.areas[0].g.heads),clusters=new Map(heads.map(h=>[h.areas[0],[h]]));
        const detached=[];
        for(const unit of summaries){
          if(clusters.has(unit.areas[0]))continue;
          const weights=new Map();
          for(const a of unit.areas)for(const [q,w] of a.adj)if(clusters.has(q))weights.set(q,(weights.get(q)||0)+w);
          const target=[...weights].sort((a,b)=>b[1]-a[1])[0]?.[0];
          if(target&&!unit.overview)clusters.get(target).push(unit);
          else detached.push(unit);
        }
        atlas.bundles=new Map();atlas.tint=new Map();
        let regions;
        if(heads.length>=2&&detached.length<summaries.length*.7){
          const masses=detached.map(g=>({...g,units:[g]}));
          for(const [source,units] of clusters){
            const subnodes=units.flatMap(unit=>[unit.n,...unit.answers,...unit.more]);
            const area=units.reduce((r,s)=>r+s.envelope**2,0);
            masses.push({n:subnodes[0],answers:[],more:subnodes.slice(1),units,envelope:Math.sqrt(area)*1.12});
            for(const unit of units)for(const a of unit.areas)for(const n of a.core)atlas.tint.set(n.id,source.g.color);
          }
          const outer=pack({packed:true,main:masses,groups:[],other:[]},model,scale,sheet);
          regions={areas:[]};
          for(const center of outer.areas){
            const units=center.g.units;
            const inner=pack({packed:true,main:units,groups:[],other:[]},model,scale,sheet);
            for(const sub of inner.areas){
              sub.x+=center.x*1.17;sub.y+=center.y*1.17;
              regions.areas.push(sub);
            }
          }
        }else regions=pack({packed:true,main:summaries,groups:[],other:[]},model,scale,sheet);
        for(const center of regions.areas){
          const group=center.g.areas;
          for(const a of group){
            a.x=center.x+(a.local?.x||0);a.y=center.y+(a.local?.y||0);
            if(group.length>1)for(const n of a.core)atlas.bundles.set(n.id,group[0].core[0].id);
          }
        }
        return {areas,cell};
      }
    }
    // CoSE в штатной поставке Cytoscape. Начальные точки различны и воспроизводимы.
    // В большом проекте не запускаем попарное отталкивание тысяч тел.
    if(areas.length>2&&areas.length<=72&&pairs.size){
      const elements=areas.map(({i,r,id})=>({data:{id,d:r*152},
        position:{x:420*Math.sqrt(i+.35)*Math.cos(2.399963*i),y:420*Math.sqrt(i+.35)*Math.sin(2.399963*i)}}));
      for(const {a,b,score} of pairs.values())elements.push({data:{source:a.id,target:b.id,strength:Math.log1p(score)}});
      const graph=cytoscape({headless:true,styleEnabled:true,layout:{name:'preset'},elements,
        style:[{selector:'node',style:{width:'data(d)',height:'data(d)'}}]});
      try{
        graph.layout({name:'cose',animate:false,randomize:false,fit:false,numIter:95,initialTemp:126,coolingFactor:.945,
          componentSpacing:130,gravity:.44,nodeRepulsion:()=>56000,nodeOverlap:3,
          idealEdgeLength:e=>130/Math.sqrt(e.data('strength')),edgeElasticity:e=>158/Math.sqrt(e.data('strength'))}).run();
        for(const p of areas){
          const q=graph.getElementById(p.id).position();
          if(Number.isFinite(q.x+q.y))p.seed={x:q.x,y:q.y};
        }
      }finally{graph.destroy();}
    }
    const queue=areas.slice().sort((a,b)=>Number(!!b.g.overview)-Number(!!a.g.overview)||b.weight-a.weight||b.r-a.r);
    const placed=[],largest=Math.max(...areas.map(a=>a.r)),cells=new Map();
    let x0=0,x1=0,y0=0,y1=0,density=0;
    const bin=largest*2+.8;
    const insert=(p,x,y)=>{
      p.x=x;p.y=y;p.ready=true;placed.push(p);
      x0=Math.min(x0,x-p.r);x1=Math.max(x1,x+p.r);y0=Math.min(y0,y-p.r);y1=Math.max(y1,y+p.r);
      density+=p.r*p.r;
      const id=Math.floor(x/bin)*1000003+Math.floor(y/bin);
      if(!cells.has(id))cells.set(id,[]);cells.get(id).push(p);
      for(const [q,k] of p.adj)q.attached=(q.attached||0)+k;
    };
    const intersects=(x,y,r)=>{
      const u=Math.floor(x/bin),v=Math.floor(y/bin);
      for(let i=u-1;i<=u+1;i++)for(let j=v-1;j<=v+1;j++){
        const group=cells.get(i*1000003+j);if(!group)continue;
        for(const p of group)if((p.x-x)**2+(p.y-y)**2<(p.r+r-.002)**2)return true;
      }
      return false;
    };
    if(queue.length)insert(queue.shift(),0,0);
    for(let k=1;queue.length;k++){
      if(queue.length<170)queue.sort((a,b)=>Number(!!b.g.overview)-Number(!!a.g.overview)||
        (b.attached||0)-(a.attached||0)||b.weight-a.weight||b.r-a.r);
      const p=queue.shift(),friends=[...p.adj].filter(([q])=>q.ready).sort((a,b)=>b[1]-a[1]);
      const contacts=placed.length<17?placed:[...new Set([...friends.slice(0,4).map(([q])=>q),...placed.slice(-6)])];
      let best=Infinity,point=null;
      const root=placed[0];
      const want=Math.atan2((p.seed?.y||0)-(root.seed?.y||0),(p.seed?.x||0)-(root.seed?.x||0));
      const consider=(x,y)=>{
        if(intersects(x,y,p.r))return;
        const width=Math.max(x1,x+p.r)-Math.min(x0,x-p.r),height=Math.max(y1,y+p.r)-Math.min(y0,y-p.r);
        const fit=Math.max(width/scale,height);
        let score=fit*1.95+.29*(width/scale+height)+Math.hypot(x/scale,y)*.24;
        for(const [q,w] of friends){
          const d=Math.hypot(x-q.x,y-q.y);
          const screen=Math.hypot((x-q.x)*(sheet?2.24:1.24),y-q.y);
          score+=w*(d-p.r-q.r)*.84+(screen-d)*w*.68;
          if(areas.length>38||!d)continue;
          for(const u of placed){
            if(u===q)continue;
            const f=clip(((u.x-x)*(q.x-x)+(u.y-y)*(q.y-y))/(d*d),0,1);
            const gap=Math.hypot(x+(q.x-x)*f-u.x,y+(q.y-y)*f-u.y);
            if(gap<u.r*.82)score+=(u.r*.82-gap)*Math.min(w,2.5)*1.8;
          }
        }
        score+=Math.cos(Math.atan2(y,x)-want)*-.72;
        if(score<best){best=score;point={x,y};}
      };
      const turns=areas.length<40?42:areas.length<160?19:9;
      for(const q of contacts)for(let i=0;i<turns;i++){
        const a=want+i*tau/turns,d=p.r+q.r+.12;
        consider(q.x+Math.cos(a)*d,q.y+Math.sin(a)*d);
      }
      if(!point){
        for(let i=0;i<150;i++){
          const a=2.399963*(i+k),r=Math.sqrt(density*1.25)*(1+i*.016);
          consider(r*Math.cos(a)*Math.sqrt(scale),r*Math.sin(a)/Math.sqrt(scale));
          if(point&&i>15)break;
        }
      }
      if(!point)point=scale>1?{x:x1+p.r,y:0}:{x:0,y:y1+p.r};
      insert(p,point.x,point.y);
    }
    // Подбираем поворот целого созвездия без перестановки вершин по строкам.
    // Широкий и портретный экран получают разные проекции одной топологии.
    let bestFit=Infinity,bestAngle=0,kx=1,ky=1;
    for(let i=0;i<36;i++){
      const angle=i*Math.PI/36,c=Math.cos(angle),s=Math.sin(angle);
      let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity;
      for(const p of areas){
        const x=p.x*c-p.y*s,y=p.x*s+p.y*c;
        x0=Math.min(x0,x-p.r);x1=Math.max(x1,x+p.r);y0=Math.min(y0,y-p.r);y1=Math.max(y1,y+p.r);
      }
      const w=x1-x0,h=y1-y0;
      const major=Math.max(w/scale,h),minor=Math.min(w/scale,h);
      const allow=areas.length>40?1.28:1.12;
      const fx=clip(scale*h/w,1,allow),fy=clip(w/(scale*h),1,allow);
      let total=0,len=0,peak=0;
      for(const {a,b,score:w} of pairs.values()){
        const dx=a.x-b.x,dy=a.y-b.y;
        const value=Math.hypot((dx*c-dy*s)*fx*(sheet?2.28:1.22),(dx*s+dy*c)*fy);
        total+=w;len+=value*w;peak=Math.max(peak,value);
      }
      const score=major+.09*(major-minor)+Math.min(i,36-i)*.007+
        (total?len/total:0)*(areas.length<26?1.24:.63)+peak*.17;
      if(score<bestFit){
        bestFit=score;bestAngle=angle;
        kx=fx;ky=fy;
      }
    }
    if(bestAngle>Math.PI*.5)bestAngle-=Math.PI;
    const c=Math.cos(bestAngle),s=Math.sin(bestAngle);
    for(const p of areas){
      const x=p.x*c-p.y*s,y=p.x*s+p.y*c;
      p.x=x*kx;p.y=y*ky;
    }
    return {areas,cell};
  }
  // Перестановка внутри уже отведённых мест сокращает суммарную длину
  // реальных связей. Пины пользователя и центры разделов не участвуют.
  function shorten(areas,points,links,locked){
    const near=new Map();
    const add=(a,b,w)=>{
      if(!points.has(a)||!points.has(b)||a===b)return;
      if(!near.has(a))near.set(a,[]);
      near.get(a).push([b,w]);
    };
    for(const e of links){
      const w=e.kind==='материал'?.16:e.kind==='совпадение'||e.kind==='часть'?2:1;
      add(e.from,e.to,w);add(e.to,e.from,w);
    }
    const cost=(v,u,p)=>{
      let dist=0;
      for(const [id,w] of near.get(v)||[]){
        if(id===u)continue;
        const q=points.get(id);
        dist+=Math.hypot(p.x-q.x,p.y-q.y)*w;
      }
      return dist;
    };
    const big=points.size>600;
    for(let pass=0;pass<(big?2:4);pass++){
      let moved=0;
      for(const a of areas){
        const ids=a.leaves.map(n=>n.id).filter(id=>!locked.has(id)&&near.has(id));
        if(ids.length<2)continue;
        const turns=Math.min(big?9:32,ids.length-1);
        for(const [i,v] of ids.entries()){
          const p=points.get(v),base=cost(v,null,p);
          if(!base)continue;
          let best=null,gain=.5;
          for(let j=1;j<=turns;j++){
            const u=ids[(i+Math.ceil(j*(ids.length-1)/turns)+pass)%ids.length];
            if(u===v)continue;
            const q=points.get(u);
            const saving=cost(v,u,p)+cost(u,v,q)-cost(v,u,q)-cost(u,v,p);
            if(saving>gain){best=u;gain=saving;}
          }
          if(best){points.set(v,points.get(best));points.set(best,p);moved++;}
        }
      }
      if(!moved)break;
    }
  }
  // Не даём небольшому разделу перехватить внешние материалы более крупного.
  // Корректируем только свободные места, а при ручном переносе сохраняем выбор пользователя.
  function ownRegion(groups,points,locked,size,other){
    if(groups.length<2||groups.length>80||locked.size===points.size)return;
    const centers=groups.map(g=>{
      const p=g.heads.reduce((s,n)=>({x:s.x+points.get(n.id).x,y:s.y+points.get(n.id).y}),{x:0,y:0});
      return {g,x:p.x/g.heads.length,y:p.y/g.heads.length};
    });
    const d=(p,q)=>(p.x-q.x)**2+(p.y-q.y)**2;
    const belongs=(p,c)=>centers.every(a=>a===c||d(p,a)>=d(p,c)*1.014);
    const bins=new Map(),bin=351;
    const put=(n,p)=>{
      const i=Math.floor(p.x/bin)*1000003+Math.floor(p.y/bin);
      if(!bins.has(i))bins.set(i,[]);
      bins.get(i).push({p,sz:size(n)});
    };
    const allowed=(p,c,w,h)=>{
      if(!belongs(p,c))return false;
      const x=Math.floor(p.x/bin),y=Math.floor(p.y/bin);
      for(let i=x-1;i<=x+1;i++)for(let j=y-1;j<=y+1;j++){
        const here=bins.get(i*1000003+j);if(!here)continue;
        for(const {p:q,sz} of here)if(Math.abs(p.x-q.x)<(w+sz[0])*.5&&Math.abs(p.y-q.y)<(h+sz[1])*.5)return false;
      }
      return true;
    };
    const pending=[];
    for(const n of [...other,...groups.flatMap(g=>g.heads)])put(n,points.get(n.id));
    for(const c of centers)for(const n of c.g.members){
      const p=points.get(n.id);
      if(locked.has(n.id)||belongs(p,c))put(n,p);else pending.push({n,c,p});
    }
    for(const {n,c,p} of pending){
      const [w,h]=size(n);
      let best=p,cost=Infinity,found=0;
      for(let j=0;j<Math.min(900,c.g.members.length*6+65);j++){
        const angle=j*2.39996,r=Math.sqrt(j+.1)*.57;
        const q={x:c.x+w*r*Math.cos(angle),y:c.y+h*r*Math.sin(angle)};
        if(!allowed(q,c,w,h))continue;
        const val=d(q,p)+d(q,c)*.61;
        if(val<cost){cost=val;best=q;}
        if(++found===24)break;
      }
      points.set(n.id,best);put(n,best);
    }
    return pending.length;
  }
  function regionPositions(model,atlas,existing,small,ratio,edition=null){
    const placed=new Map(),locked=new Set(),sheet=!!edition,print=edition?.print;
    const anchors=new Map();
    const ux=sheet?(small?197:print?232:221):small?91:106;
    const uy=sheet?(print?89:101):small?100:85;
    const aspect=clip((small?1/ratio:ratio)*uy/ux,.37,2.45);
    const {areas,cell}=pack(atlas,model,aspect,sheet),extra=sheet?edition.extras=new Map():null;
    // Две ветви с общим источником занимают свободную диагональ.
    // Сторону чтения определяет вид, расстояние — объём обеих ветвей.
    if(sheet&&!small&&!atlas.groups.length&&areas.length===2&&areas[0].adj.has(areas[1])){
      const [a,b]=areas,d=Math.hypot(b.x-a.x,b.y-a.y);
      const angle=clip(Math.atan(ux/(uy*ratio))*.76,.36,.83);
      b.x=a.x+Math.cos(angle)*d*(print?1:-1);
      b.y=a.y+Math.sin(angle)*d;
    }
    const size=n=>sheet?leafSize(edition,n):skySize(n,small,!!atlas.groups.length);
    let serial=0;
    const put=(n,x,y,kind='',source='')=>{
      const old=existing(n.id);if(old)locked.add(n.id);
      anchors.set(n.id,{x:x*ux,y:y*uy});
      placed.set(n.id,old||{x:x*ux,y:y*uy});
      if(extra&&kind)extra.set(n.id,{number:++serial,source,depth:kind==='heading'?1:2,
        w:kind==='heading'?(small?204:print?266:241):(small?152:print?188:168),
        h:kind==='heading'?(print?78:81):(print?53:59),section:kind==='heading'});
    };
    const pointsTo=new Map();
    const point=(a,b)=>{
      const p=cell.get(a),q=cell.get(b);if(!p||!q||p===q)return;
      if(!pointsTo.has(a))pointsTo.set(a,{x:0,y:0});
      const toward=pointsTo.get(a),d=Math.hypot(q.y-p.y,q.x-p.x)||1;
      toward.x+=(q.x-p.x)/d;toward.y+=(q.y-p.y)/d;
    };
    for(const e of model.edges){point(e.from,e.to);point(e.to,e.from);}
    for(const a of areas){
      const {x,y,g,core,leaves,hole}=a;
      const own=g.n?.id||g.heads?.[0]?.id;
      const angle=a.i*2.39996323+.67;
      const phase=Math.atan2(-y,-x);
      let dx=0,dy=0;
      for(const [q,w] of a.adj){
        const d=Math.hypot(x-q.x,y-q.y)||1;
        dx+=(q.x-x)*w/d;dy+=(q.y-y)*w/d;
      }
      const focus=Math.hypot(dx,dy)>.01?Math.atan2(dy,dx):phase;
      if(g.heads){
        g.side=Math.abs(x)>.65*Math.abs(y)?Math.sign(x):0;
        g.vert=g.side?0:Math.sign(y);
        const len=core.length;
        if(len===1)put(core[0],x,y,'heading','a'+(core[0].root||core[0].request)+'-answer');
        else for(const [i,n] of core.entries()){
          const direction=phase+Math.PI*.5+i*2*Math.PI/len;
          const d=sheet?Math.max(.68,len*.226):Math.max(.47,len*.156);
          put(n,x+d*Math.cos(direction),y+d*Math.sin(direction),'heading','a'+(n.root||n.request)+'-answer');
        }
      }else if(core.length===1)put(g.n,x,y);
      else{
        const base=sheet?print?0:Math.PI:focus;
        const dir=base+(sheet?.23:.32)*Math.sin(angle*2.18);
        const reach=sheet?.95:1.03,centre=core.length===2?reach:reach*.68;
        put(g.n,x-centre*Math.cos(dir),y-centre*Math.sin(dir));
        for(const [i,n] of g.answers.entries()){
          const d=core.length===2?reach:.75+.43*Math.sqrt(i+1);
          const ray=dir+(core.length===2?0:(i-(g.answers.length-1)*.5)*Math.min(1.21,Math.PI*1.45/g.answers.length));
          put(n,x+d*Math.cos(ray),y+d*Math.sin(ray));
        }
      }
      // Внутри области свободные места идут по золотому углу. Общий документ
      // занимает место ближе к тем разделам, из которых к нему приходят ссылки.
      const slots=leaves.map((_,i)=>{
        const ray=angle+i*2.39996323;
        const dist=Math.sqrt(hole*hole+(i+.35)*(sheet?.57:.47));
        return {u:Math.cos(ray)*dist,v:Math.sin(ray)*dist,ray};
      });
      const memberOrder=leaves.slice().sort((p,q)=>Number(pointsTo.has(q.id))-Number(pointsTo.has(p.id)));
      for(const [i,n] of memberOrder.entries()){
        let k=0;
        const v=pointsTo.get(n.id);
        if(v&&slots.length<450){
          let score=-Infinity;
          for(const [j,p] of slots.entries()){
            const value=(v.x*p.u+v.y*p.v)/Math.pow(p.u*p.u+p.v*p.v,.31);
            if(value>score){score=value;k=j;}
          }
        }else if(slots.length>450)k=slots.length-1;
        const p=slots[k];slots[k]=slots.at(-1);slots.pop();
        const primary=sheet&&edition.owner.get(n.id)===own;
        put(n,x+p.u,y+p.v,primary?'':'note',own);
      }
    }
    if(locked.size===placed.size)return placed;
    // Новые узлы получают смещение своей ветки. У уже разложенных элементов остаются координаты пользователя.
    if(locked.size){
      for(const a of areas){
        const ids=[...a.core,...a.leaves].map(n=>n.id);
        const fixed=ids.filter(id=>locked.has(id));
        if(!fixed.length||fixed.length===ids.length)continue;
        const spine=a.core.map(n=>n.id).filter(id=>locked.has(id));
        const mean=axis=>(spine.length?spine:fixed).reduce((s,id)=>s+placed.get(id)[axis]-anchors.get(id)[axis],0)/(spine.length||fixed.length);
        const dx=mean('x'),dy=mean('y');
        for(const id of ids)if(!locked.has(id)){
          const p=placed.get(id);p.x+=dx;p.y+=dy;
        }
      }
    }
    if(!atlas.groups.length){
      settle(placed,model.nodes,locked,size,sheet?32:43,model.edges);
      if(sheet&&placed.size<=65&&model.edges.length<=160)refineSheet(placed,model,locked,edition,ratio);
      return placed;
    }
    // Центры разделов остаются раздельными. Подтягиваем общие материалы к границе соседних областей.
    const hold=new Set([...locked,...atlas.sections,...atlas.boundary,...atlas.roots]);
    const cross=model.edges.filter(e=>atlas.zone.has(e.from)&&atlas.zone.has(e.to)&&e.kind!=='материал');
    settle(placed,model.nodes,locked,size,16);
    shorten(areas,placed,model.edges,locked);
    settle(placed,model.nodes,hold,size,25,cross);
    ownRegion(atlas.groups,placed,locked,size,model.nodes.filter(n=>!atlas.zone.has(n.id)));
    shorten(areas,placed,model.edges,locked);
    return placed;
  }
  // Для малых карт важна вся цепочка от вопроса до источника.
  // Примеряем свободные места вокруг настоящих соседей. Длинный путь
  // через чужую карточку хуже, чем небольшой изгиб в свободном месте.
  function refineSheet(points,model,locked,edition,ratio){
    const rows=model.nodes.map(n=>{
      const p=points.get(n.id),e=edition.extras.get(n.id);
      const [w,h]=e?[e.w,e.h]:edition.bounds(n);
      return {n,p,base:{...p},w:w/2,h:h/2,links:[]};
    });
    const byId=new Map(rows.map(r=>[r.n.id,r])),links=[];
    for(const e of model.edges){
      const a=byId.get(e.from),b=byId.get(e.to);
      if(!a||!b||a===b)continue;
      const strength=e.kind==='ответ'?2.1:e.kind==='ссылается'?.59:1;
      const edge={a,b,strength};
      links.push(edge);a.links.push(edge);b.links.push(edge);
    }
    const cross=(a,b,q)=>{
      const dx=b.x-a.x,dy=b.y-a.y,x=q.p.x-a.x,y=q.p.y-a.y;
      if(Math.abs(2*x-dx)>Math.abs(dx)+2*q.w+16||Math.abs(2*y-dy)>Math.abs(dy)+2*q.h+16)return false;
      return Math.abs(x*dy-y*dx)<(q.w+7)*Math.abs(dy)+(q.h+7)*Math.abs(dx);
    };
    const aspect=edition.small?1/ratio:ratio,turn=edition.print?1:-1;
    const targets=rows.filter(q=>q.links.length&&!locked.has(q.n.id)).sort((a,b)=>a.links.length-b.links.length);
    const rounds=rows.length>32?2:4;
    for(let k=0;k<rounds;k++)for(const u of targets){
      let best=Infinity,px=u.p.x,py=u.p.y;
      const other=u.links.map(e=>e.a===u?e.b:e.a);
      const test=(x,y)=>{
        let x1=x-u.w,y1=y-u.h,x2=x+u.w,y2=y+u.h,score=0;
        for(const t of rows){
          if(t===u)continue;
          const dx=Math.abs(t.p.x-x)-t.w-u.w,dy=Math.abs(t.p.y-y)-t.h-u.h;
          if(dx<23&&dy<18)return;
          if(dx<43&&dy<36)score+=1.4*Math.min(43-dx,36-dy);
          x1=Math.min(x1,t.p.x-t.w);x2=Math.max(x2,t.p.x+t.w);
          y1=Math.min(y1,t.p.y-t.h);y2=Math.max(y2,t.p.y+t.h);
        }
        u.p.x=x;u.p.y=y;
        const width=x2-x1,height=y2-y1;
        score+=.71*Math.max(width/aspect,height)+.14*Math.abs(width/aspect-height);
        score+=.057*Math.hypot(x-u.base.x,y-u.base.y);
        for(const e of u.links){
          const {a,b,strength}=e;
          const dx=b.p.x-a.p.x,dy=b.p.y-a.p.y,gx=Math.abs(dx)-a.w-b.w,gy=Math.abs(dy)-a.h-b.h;
          const gap=Math.max(gx,gy);
          score+=strength*(.32*Math.hypot(dx,dy)+.38*gap+1.35*Math.max(0,(strength>1?75:48)-gap));
          if(strength>1&&!edition.small)score+=turn*dx<a.w+b.w?112:Math.abs(dy)*.21;
          for(const v of rows)if(v!==a&&v!==b&&cross(a.p,b.p,v))score+=260*strength;
        }
        if(score>=best)return;
        for(const {a,b,strength} of links)if(a!==u&&b!==u&&cross(a.p,b.p,u))score+=260*strength;
        if(score<best){best=score;px=x;py=y;}
      };
      test(px,py);
      const count=rows.length>32?13:24;
      for(const target of other.slice(0,5)){
        for(let j=0;j<count;j++){
          const angle=(j+.31*k+.16)*2*Math.PI/count,c=Math.cos(angle),s=Math.sin(angle);
          const gap=(hub(u.n)&&hub(target.n)?76:49)+(j%3)*11;
          const r=1/Math.max(Math.abs(c)/(u.w+target.w+gap),Math.abs(s)/(u.h+target.h+gap));
          test(target.p.x+r*c,target.p.y+r*s);
        }
      }
      u.p.x=px;u.p.y=py;
    }
    return points;
  }
  function leafSize(edition,n){
    const e=edition.extras.get(n.id),[w,h]=e?[e.w,e.h]:edition.bounds(n);
    return [w+23,h+(edition.print?14:22)];
  }
  function skySize(n,small,support){
    return hub(n)?small?[124,124]:[177,111]:n.role==='section'?[127,69]:
      support?[82,60]:n.role==='part'?[135,90]:small?[92,90]:[138,83];
  }
  // У одного вопроса несколько проходов. Показываем общие основания справа от них.
  function sky(model,points,existing,small){
    const locked=new Set(model.nodes.filter(n=>existing(n.id)).map(n=>n.id));
    const groups=model.nodes.filter(n=>n.activity);
    const support=model.nodes.some(n=>n.role==='section');
    if(!locked.size&&groups.length===1&&!support&&model.nodes.length<=57){
      const root=groups[0],near=new Map(model.nodes.map(n=>[n.id,new Set()]));
      for(const e of model.edges){near.get(e.from)?.add(e.to);near.get(e.to)?.add(e.from);}
      const order=[root.id],depth=new Map([[root.id,0]]),ranks=[];
      for(let i=0;i<order.length;i++){
        const id=order[i],level=depth.get(id);(ranks[level]??=[]).push(id);
        for(const v of near.get(id)||[])if(!depth.has(v)&&near.has(v)){
          depth.set(v,level+1);order.push(v);
        }
      }
      for(const [rank,ids] of ranks.entries()){
        const radius=rank*(small?142:174);
        for(const [i,id] of ids.entries()){
          const theta=(i-(ids.length-1)/2)*Math.min(.84,Math.PI*1.28/ids.length)+.32*Math.sin(1.94*rank+i*.36);
          const x=radius*Math.cos(theta)*1.14,y=radius*Math.sin(theta)*.91;
          points.set(id,small?{x:y,y:x}:{x,y});
        }
      }
    }
    const size=n=>hub(n)?small?[124,124]:[177,111]:n.role==='section'?[150,106]:
      support?[83,64]:n.role==='part'?[135,90]:small?[92,90]:[138,83];
    return settle(points,model.nodes,locked,size,42,model.edges);
  }
  function paper(edition,model,stored){
    const {small,byId,board}=edition,{cy}=board;
    const ratio=small?clip((cy.height()-250)/cy.width(),1.1,2.6):clip(cy.width()/Math.max(250,cy.height()-248),1.3,3);
    const points=regionPositions(model,board.atlas,id=>stored(byId.get(id)),small,ratio,edition);
    // Номер сноски зависит от первого появления источника, а не от его места
    // после расстановки. Два ответа могут указывать на одну и ту же сноску.
    let serial=0;
    for(const id of byId.keys()){
      const note=edition.extras.get(id);
      if(note)note.number=++serial;
    }
    return points;
  }

  // Вес вычисляется один раз при захвате. Цепь не усиливает сама себя при обходе цикла.
  function dependencies(model,atlas,id,points){
    const nodes=new Map(model.nodes.map(n=>[n.id,n])),edges=new Map(),parents=new Map();
    const root=nodes.get(id),section=atlas?.sections.has(id),group=atlas?.zone.get(id);
    const connect=(from,to,w,reverse=false)=>{
      if(!nodes.has(from)||!nodes.has(to)||from===to)return;
      if(!edges.has(from))edges.set(from,[]);
      edges.get(from).push({to,w,reverse});
    };
    const strong=new Map([['ответ',.94],['часть',.83],['основания',.83],['редакция',.71],['продолжение',.70],
      ['переданное вложение',.81],['вложение',.77],['опубликовано',.82],['предыдущая версия',.69],['на проверке',.79],
      ['снято с публикации',.73],['материал',.93],['совпадение',.67],['интернет',.64],['раздел',.39],['уточнение',.57]]);
    for(const {from,to,kind} of model.edges){
      const a=nodes.get(from),b=nodes.get(to);if(!a||!b)continue;
      const factor=strong.get(kind);
      if(factor)parents.set(to,(parents.get(to)||0)+1);
      const inside=atlas?.zone.has(to);
      const forward=inside&&kind!=='раздел'&&kind!=='материал'?.09:factor||.105;
      connect(from,to,forward);
      connect(to,from,kind==='ответ'?.57:kind==='материал'?.105:factor?.23:.085,true);
    }
    const weights=new Map([[id,1]]),queue=[id];
    for(let i=0;i<queue.length;i++){
      const prev=queue[i],weight=weights.get(prev);
      if(weight<.26)continue;
      for(const {to,w,reverse} of edges.get(prev)||[]){
        if(reverse&&prev!==id)continue;
        const shared=reverse?1:Math.sqrt(parents.get(to)||1);
        const influence=weight*w/shared;
        if(influence<.058||influence<=(weights.get(to)||0)+.001)continue;
        weights.set(to,influence);
        if(!reverse)queue.push(to);
      }
    }
    // Перетаскивается общая область, даже если на неё указывают два отдельных обзора.
    if(section)for(const n of [...group.heads,...group.members])if(n.id!==id)weights.set(n.id,.965);
    if(atlas&&(atlas.roots.has(id)||atlas.boundary.has(id))){
      for(const g of atlas.groups)for(const n of g.members)weights.delete(n.id);
    }
    if(root?.activity&&root.role==='query'){
      for(const n of model.nodes)if(n.role==='answer'&&'a'+(n.root||n.request)===id)weights.set(n.id,.94);
    }
    // Слабые связи тянут только ближайшее окружение.
    const p=points.get(id);
    for(const [key,w] of weights)if(w<.25){
      const q=points.get(key);
      if(!q||Math.hypot(q.x-p.x,q.y-p.y)>870)weights.delete(key);
    }
    return weights;
  }
  function shift(board,drag,final){
    const {id,base,weights,target}=drag,p=base.get(id),dx=target.x-p.x,dy=target.y-p.y;
    const sky=board.styleName==='sky',small=board.cy.width()<640;
    const size=n=>sky?skySize(n,small,!!board.atlas):leafSize(board.edition,n);
    const distance=Math.hypot(dx,dy),points=new Map(),fixed=new Set([id]);
    const gain=sky?1:1.42;
    for(const [key,q] of base){
      const weight=weights.get(key)||0;
      // Непосредственная ветка следует за курсором. Дальние связи сохраняют свой район.
      const amount=weight>.72?weight:weight*gain*510/(gain*510+distance*.67);
      points.set(key,{x:q.x+dx*amount,y:q.y+dy*amount});
    }
    const all=board.model.nodes.filter(n=>base.has(n.id));
    if(!final&&all.length>1150)return points;
    // Фиксируем только захваченный элемент. Ближайшие соседи освобождают место.
    return settle(points,all,fixed,size,final?32:4,[],base);
  }
  // Уточняем расположение на экране после масштабирования. Сначала оставляем
  // неподвижные и свободные карточки, для тесных мест ищем ближайший зазор.
  // Изменение масштаба не перезаписывает сохранённые координаты узлов.
  function clearPaper(points,dimensions,fixed){
    const bins=new Map(),span=28,badges=[],dots=[];
    const visit=(q,put=false)=>{
      const left=Math.floor((q.p.x-q.w)/span),right=Math.floor((q.p.x+q.w)/span);
      const top=Math.floor((q.p.y-q.h)/span),bottom=Math.floor((q.p.y+q.h)/span);
      for(let x=left;x<=right;x++)for(let y=top;y<=bottom;y++){
        const key=x*1000003+y,cell=bins.get(key);
        if(put){if(cell)cell.push(q);else bins.set(key,[q]);continue;}
        if(!cell)continue;
        for(const u of cell){
          if(Math.abs(u.p.x-q.p.x)<u.w+q.w&&Math.abs(u.p.y-q.p.y)<u.h+q.h)return false;
        }
      }
      return true;
    };
    for(const [id,p] of points){
      const d=dimensions.get(id),r={p,w:d.size[0]*.5,h:d.size[1]*.5};
      if(fixed.has(id))visit(r,true);
      else if(d.compact)dots.push(r);
      else badges.push(r);
    }
    for(const group of [badges,dots]){
      const pending=[];
      for(const item of group){
        if(visit(item))visit(item,true);
        else pending.push(item);
      }
      for(const item of pending){
        const {x,y}=item.p;
        const tiny=item.w<9;
        const sx=tiny?item.w*1.18:clip(item.w*.58,3,16);
        const sy=tiny?item.h*1.18:clip(item.h*.58,3,12);
        for(let i=1;i<=3200;i++){
          const a=2.39996323*i,d=Math.sqrt(i)*(i<=360?1:1+(i-360)*.0009);
          item.p.x=x+sx*d*Math.cos(a);item.p.y=y+sy*d*Math.sin(a);
          if(visit(item))break;
        }
        visit(item,true);
      }
    }
  }
  // На больших картах масштабируем сами листы, а для подписей отбираем свободные
  // места на экране. Раздвигание тысяч точек фиксированного размера при каждом
  // повороте колеса искажает форму графа и расстояния между его разделами.
  function sheetIndex(edition,z){
    const {board:b,byId,extras}=edition,{cy,atlas}=b;
    const W=cy.width(),H=cy.height(),pan=cy.pan(),watch=b.active||b.linked;
    const points=new Map(),dimensions=new Map(),choices=[],occupied=[],titles=new Set();
    const limit=clip(Math.round(W*H/63500),5,25),small=W<690;
    const top=H<565?63:89,bottom=H-(small?171:143);
    const dot=clip(z*125+1.25,2.5,6),faint=z<.069;
    const palette=edition.print?['#91482b','#40412d','#865337','#886557']:['#245df5','#4869b1','#6873b8','#8e6e39'];
    for(const n of cy.nodes()){
      const id=n.id(),raw=byId.get(id);if(!raw)continue;
      const p=n.position(),x=p.x*z,y=p.y*z;
      const insert=extras.get(id),fam=insert?.section&&atlas.zone.get(id),pin=watch===id||b.branch?.id===id;
      const type=raw.tone==='change'?3:raw.activity?0:raw.role==='answer'?1:2;
      const q={compact:true,ratio:1,w:dot,h:dot,dot,ink:palette[type],type};
      points.set(id,{x,y});dimensions.set(id,q);
      const cx=pan.x+x,cy0=pan.y+y;
      if(!pin&&(cx<19||cx>W-19||cy0<top||cy0>bottom))continue;
      const heading=fam&&b.headingFor(fam)?.id===id;
      const title=heading?fam.name:raw.title||raw.name||'';
      const question=!!raw.activity,answer=raw.role==='answer';
      if(!pin&&!heading&&!question&&(!answer||faint))continue;
      const ratio=Math.max(z,edition.print?.33:.346);
      const w=heading?clip(53+24*Math.max(...title.split(/\s+/).map(t=>t.length)),205,382):small?275:edition.print?375:355;
      const h=heading?(title.length>13?102:87):116;
      const dx=ratio*w*.5+8,dy=ratio*h*.5+7;
      if(!pin&&(cx<dx+6||cx>W-dx-6||cy0<top+dy||cy0>bottom-dy))continue;
      const copies=atlas.counts?.get(title)||1;
      const score=pin?1e6:heading?200:atlas.roots.has(id)?100:answer?0:12+Math.log(copies)*3;
      choices.push({id,x,y,dx,dy,w,h,ratio,score,copies,title:answer?'↳ '+(edition.owner.get(id)||id):title});
    }
    for(const card of choices.sort((a,b)=>b.score-a.score)){
      if(occupied.length>=limit)break;
      if(titles.has(card.title)&&faint||occupied.some(o=>Math.abs(o.x-card.x)<o.dx+card.dx&&Math.abs(o.y-card.y)<o.dy+card.dy))continue;
      titles.add(card.title);occupied.push(card);
      const {id,ratio,w,h,copies}=card;
      Object.assign(dimensions.get(id),{compact:false,ratio,w,h,copies});
    }
    return {points,dimensions};
  }
  function paperOverview(edition,z){
    const b=edition.board,large=edition.byId.size>160;
    if(!b.atlas||z>=(large?.63:.35))return null;
    if(b.large()&&z<.275)return sheetIndex(edition,z);
    const points=new Map(),dimensions=new Map(),fixed=new Set(),list=[];
    const limit=clip(Math.floor(b.cy.width()*b.cy.height()/56000),4,24);
    const many=b.atlas.cards.length>limit&&z<.245;
    const crowded=(many||large||b.cy.width()<680)&&z<.245;
    // Когда нет библиотечных разделов, ориентиром служат сами запросы.
    const names=new Set();
    if(many&&!b.atlas.groups.length){
      const choices=b.atlas.cards.slice().sort((a,c)=>c.answers.length-a.answers.length||c.more.length-a.more.length);
      for(const g of choices.slice(0,limit))names.add(g.n.id);
    }
    const held=b.branch?.moved?b.branch.id:b.lastMoved;
    const dot=crowded?(b.cy.width()<680?5.2:6.2):8;
    const saved=edition.projection;
    const reuse=saved&&saved.model===edition.byId&&saved.z===z&&saved.id===held&&saved.active===b.active&&saved.width===b.cy.width()&&saved.height===b.cy.height();
    if(reuse&&saved.raw.every(([p,x,y])=>p.x===x&&p.y===y))return saved;
    const raw=[];
    for(const [id,n] of edition.byId){
      const node=b.cy.getElementById(id);if(!node.length)continue;
      const insert=edition.extras.get(id),primary=b.atlas.roots.has(id)||b.atlas.boundary.has(id);
      const region=insert?.section&&b.atlas.zone.get(id),p=node.position();
      raw.push([p,p.x,p.y]);
      const repeat=region&&b.headingFor(region)?.id!==id;
      const compact=z<.275&&(!!insert&&!insert.section||
        b.active!==id&&(repeat||many&&!insert&&!primary&&!names.has(id)));
      const ratio=compact||insert&&!insert.section?z:Math.max(z,.305);
      let [w,h]=insert?[insert.w,insert.h]:edition.bounds(n);
      if(primary&&!compact&&!insert&&z<.38)w=Math.max(w,255);
      if(region&&!compact&&z<.57){
        const chars=Math.max(...region.name.split(/\s+/).map(x=>x.length));
        w=Math.max(w,Math.min(392,42+chars*23));h=Math.max(h,region.name.length>13?103:81);
      }
      if(held===id)fixed.add(id);
      points.set(id,{x:p.x*z,y:p.y*z});
      const pad=edition.print?0:.05*w*ratio;
      const size=compact?[dot+.52,dot+.52]:[w*ratio+5,h*ratio+4+pad];
      dimensions.set(id,{compact,ratio,w,h,size,dot});
      if(!compact||id===held||!crowded)list.push(n);
    }
    settle(points,list,fixed,n=>dimensions.get(n.id).size,large&&z>=.275?5:15);
    clearPaper(points,dimensions,fixed);
    return edition.projection={points,dimensions,raw,model:edition.byId,z,id:held,active:b.active,width:b.cy.width(),height:b.cy.height()};
  }
  // Одинаковые направления стягиваем в пучки. В Cytoscape остаётся отдельное ребро
  // с собственными концами и собственной подсветкой для каждого источника.
  function curves(atlas,position){
    if(!atlas?.groups.length)return null;
    const centers=new Map();
    for(const g of atlas.groups){
      const pts=g.heads.map(n=>position(n.id)).filter(Boolean);
      if(pts.length)centers.set(g,pts.reduce((r,p)=>({x:r.x+p.x/pts.length,y:r.y+p.y/pts.length}),{x:0,y:0}));
    }
    const mix=(p,q,k)=>({x:p.x+(q.x-p.x)*k,y:p.y+(q.y-p.y)*k});
    return (kind,from,to,a,b)=>{
      const group=atlas.zone.get(from),other=atlas.zone.get(to);
      if(!group||!other)return;
      const c=centers.get(group),d=centers.get(other);if(!c||!d)return;
      if(kind==='материал'&&group===other&&group.heads.length>1){
        return [mix(c,b,.26),mix(c,b,.55)];
      }
      if(kind!=='ссылается'||group===other||group.adjacent.get(other)<4)return;
      return [mix(mix(c,d,.35),mix(a,b,.30),.36),mix(mix(c,d,.65),mix(a,b,.70),.36)];
    };
  }
  return {sky,paper,paperOverview,dense,library,regionPositions,dependencies,shift,curves};
})();
