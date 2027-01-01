'use strict';
// Координаты относятся к проекту. Масштаб и состояние обработки меняют детализацию, но не состав графа.
window.AtlasPlacement=(()=>{
  const clip=(x,a,b)=>Math.min(b,Math.max(a,x));
  const hub=x=>x.activity||x.role==='answer';
  function settle(points,nodes,locked,size,iterations,links=[]){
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
      pairs.push([a,b,base,weak?.026:e.kind==='ответ'?.29:.106]);
      a.degree=(a.degree||0)+1;b.degree=(b.degree||0)+1;
    }
    const rounds=all.length>3000?11:all.length>680?19:iterations;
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
      const phi=1.618034;
      const limit=small?3:6;
      for(const [rank,ids] of ranks.entries()){
        const cols=Math.ceil(ids.length/limit),rows=Math.ceil(ids.length/cols);
        for(const [i,id] of ids.entries()){
          const col=Math.floor(i/rows),dy=i%rows-(Math.min(rows,ids.length-col*rows)-1)*.5;
          const x=rank*(small?166:212)+col*132+11*Math.sin((rank+1)*phi+i*4.2);
          const y=dy*(small?127:113)+19*Math.sin(rank*2.6+i*.627);
          points.set(id,small?{x:y,y:x}:{x,y});
        }
      }
    }
    const size=n=>hub(n)?small?[124,124]:[177,111]:n.role==='section'?[150,106]:
      support?[83,64]:n.role==='part'?[135,90]:small?[92,90]:[138,83];
    return settle(points,model.nodes,locked,size,42,model.edges);
  }
  function paper(edition,model,entries,stored){
    const {print,small,near,byId,order,overview}=edition;
    const points=new Map(),locked=new Set(),placed=new Map(),anchors=[],side=small||print?1:-1;
    const qToA=new Map(),adjacent=new Map(),bands=new Map();
    const remember=(id,key,depth=0)=>{
      if(placed.has(id)||!byId.has(id))return;
      placed.set(id,{key,depth});anchors.push(id);
    };
    for(const n of entries)remember(n.id,n.id);
    for(const [id,key] of edition.owner){
      if(!qToA.has(key))qToA.set(key,[]);
      qToA.get(key).push(id);remember(id,key);
    }
    for(let i=0;i<anchors.length;i++){
      const id=anchors[i],from=placed.get(id);
      for(const peer of near.get(id)||[]){
        if(placed.has(peer.id))continue;
        remember(peer.id,from.key,from.depth+1);
        if(!adjacent.has(from.key))adjacent.set(from.key,[]);
        adjacent.get(from.key).push(peer.id);
      }
    }
    const shelf=entries.map(n=>n.id);
    for(const n of model.nodes)if(!placed.has(n.id)){
      remember(n.id,n.id);shelf.push(n.id);
    }
    const step=edition.step=small?166:print?162:188,slip=small?85:print?74:88;
    const dx=small?216:print?405:374,outer=small?249:print?333:300;
    const noteWidth=small?150:print?194:169,slot=noteWidth+(small?35:print?51:45);
    const extraMap=edition.extras=new Map();
    for(const key of shelf){
      const group=adjacent.get(key)||[],primary=qToA.get(key)||[];
      // Последовательные уровни идут от ответа к его источникам, затем к ссылкам из источников.
      const buckets=new Map();
      for(const id of group){
        const layer=placed.get(id).depth;
        if(!buckets.has(layer))buckets.set(layer,[]);
        buckets.get(layer).push(id);
      }
      const compact=small||buckets.size>4||group.length>58||shelf.length>6;
      const columns=compact?[group]:[...buckets.values()];
      const layout=[],maxRows=Math.max(4,Math.ceil(Math.sqrt(group.length*(small?4:2.7))));
      let cols=0,rows=0;
      for(const list of columns){
        if(!list.length)continue;
        const k=Math.ceil(list.length/maxRows),len=Math.ceil(list.length/k);
        for(let j=0;j<list.length;j+=len){
          const part=list.slice(j,j+len);
          for(const [r,id] of part.entries())layout.push({id,c:cols,r,len:part.length});
          rows=Math.max(rows,part.length);cols++;
        }
      }
      const span=Math.max(step*Math.max(1,primary.length),slip*rows+(group.length?16:0));
      bands.set(key,{layout,primary,span,width:Math.max(dx,dx+outer+slot*(cols-1))});
    }
    const height=Array.from(bands.values()).reduce((a,x)=>a+x.span+29,0);
    const width=Array.from(bands.values()).reduce((a,x)=>Math.max(a,x.width),0);
    const shelves=small?1:Math.max(1,Math.round(Math.sqrt(2.13*height/(width+355))));
    const stride=width+(small?235:print?379:337),capacity=height/shelves;
    const put=(id,x,y)=>{
      const original=stored(byId.get(id));if(original)locked.add(id);
      points.set(id,original||{x:x*side,y});
    };
    const jitter=(i,d)=>print?0:d*Math.sin(i*2.38+.6);
    let col=0,y=0,num=0,serial=0;
    for(const [i,key] of shelf.entries()){
      const {layout,primary,span}=bands.get(key);
      if(y&&y+span*.49>capacity&&col+1<shelves){col++;y=0;}
      const base=col*stride,cy=y+span/2;
      put(key,base+jitter(i,21),cy+jitter(i,8));
      for(const [j,id] of primary.entries()){
        put(id,base+dx+jitter(i+j+1,24),cy+step*(j-(primary.length-1)*.5)+jitter(i+j+.6,10));
      }
      for(const [k,{id,c,r,len}] of layout.entries()){
        const x=base+dx+outer+slot*c+jitter(k,10);
        const y=cy+(r-(len-1)*.5)*slip+jitter(k,5);
        put(id,x,y);
        extraMap.set(id,{number:++serial,source:key,depth:placed.get(id).depth,w:noteWidth,h:print?53:58});
      }
      y+=span+29;num++;
    }
    // Не трогаем уже расставленные пользователем карточки при фоновом приходе новых данных.
    return settle(points,model.nodes,locked,n=>{
      const e=extraMap.get(n.id),[w,h]=e?[e.w,e.h]:edition.bounds(n);
      return [w+23,h+(print?14:22)];
    },33);
  }
  return {sky,paper};
})();
