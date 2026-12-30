/* Compiled topology, signal functions and terminal directions are separate things.
 * A functional mark never adds an edge, a contact number or a device to a project. */
const schemaInk=(()=>{
 const pen='var(--ink)',accent='var(--accent)',muted='var(--muted)',hot='var(--safe)';
 const stencil=k=>syms?.[k]||M?.stencils?.[k];
 const {figure,glyph,tri,trace,validate}=cadInk(stencil,esc,txt);
 function branch(q){
   if(!q)return null;
   const d=q.kind||q.strategy||q.role;
   if(q.role==='indicator'||d==='indicator')return 'lamp';
   if(['close','open','select_I','select_II','select_Z'].includes(d)&&q.target)return 'motor';
   if(d==='undervoltage_hold')return 'minimum';
   if(d==='shunt')return 'release';
   if(['reserve','main','fast'].includes(d)&&q.target)return 'coil';
   if(q.behavior==='ton')return 'onDelay';
   if(q.behavior==='tof')return 'offDelay';
   if(q.behavior==='hold')return 'pulse';
   if(q.behavior==='latch'||q.behavior==='qualify')return 'memory';
   if(q.behavior==='edge')return 'trigger';
   if(d==='supply')return domain(q.domain);
   if(['button','selector','analog','monitor','feedback','data','telemetry','external'].includes(d))return d;
   if(d==='alarm'||q.role==='alarm')return 'alarm';
   if(d==='dry'||q.role==='dry')return 'out';
   return null
 }
 function domain(k){return /^DC/.test(k||'')?'dc':/^AC/.test(k||'')?'ac':'signal'}
 function duty(id){
   const d=DUTY?.[id];if(!d)return null;
   const a=D.network?.devices?.filter(e=>e.service===id)||[];
   const p=a.find(e=>e.kind==='breaker')||a.find(e=>!['protective','return','neutral'].includes(e.kind));
   return p?.kind||null
 }
 function signal(id,info){
   const q=info||names?.[id],b=branch(q);
   if(M.indications?.includes(id))return 'lamp';
   if(b)return b;
   const tree=M.drawing_terms?.[id]?.expr;
   return Array.isArray(tree)?({'&':'and','|':'or','!':'not'})[tree[0]]:duty(id)||'signal'
 }
 function swatch(k,label=''){
   const g=figure(k,23,17,.8);return g?'<svg class="roleSwatch" width="46" height="34" viewBox="0 0 46 34" aria-hidden="true"><title>'+esc(label)+'</title>'+g+'</svg>':''
 }
 // Keep the reference geometry. Move only the blade, about its own pivot.
 function contact(c,x,y,half,on,live,reference=false){
   const nc=(c.mechanical||c.kind)==='nc',k=nc?'g755_nc':'g755_no',src=stencil(k);
   if(!src)return '';
   let draw=src.draw;
   if(!reference&&on===!nc){
     draw=draw.slice();
     const [op,style,pts]=draw[1];draw[1]=[op,style,[...pts.slice(0,-1),nc?[-3,3]:[0,3]]]
   }
   const act=operator(c);
   const col=live?hot:pen,tag=reference?'rest':on?'closed':'open';
   let body=glyph(k,x,y,half/7,false,col,draw);
   const idle=c.mechanical||c.kind;
   validate(idle==='nc'?'closed':'open',body);
   if(!reference&&on&&!nc){
     // The straight blade would otherwise disappear into a live conductor.
     body+='<path d="M'+(x-3*half/7)+' '+y+'h'+(5*half/7)+'" fill="none" stroke="'+col+
       '" stroke-width="3.4" stroke-linecap="butt" data-blade="closed"/>';
   }
   if(act){
     const button=act==='button'?'g721_move_manual5_dashed':'g721_move_manual8_dashed';
     const lift=(reference?nc:on)?(nc?1.2:0):-1.2;
     body+=glyph(button,x,y+lift*half/7-18,.9,false,col);
   }
   return '<g transform="translate('+(2*x)+' 0) scale(-1 1)" data-pole-state="'+tag+'" data-contact-id="'+esc(c.id)+'" data-nominal="'+(nc?'nc':'no')+'">'+body+'</g>'
 }
 function changeover(x,y,scale,selected,ref,live){
   const k='g755_co',src=stencil(k);if(!src)return '';
   let draw=src.draw;
   if(selected&&!ref){
     draw=draw.slice();draw[1]=['L',1,[[0,-7],[0,-2],[0,3]]]
   }
   return '<g transform="translate('+x+' '+y+') scale(-1 1)" data-throw="'+(ref?'rest':selected?'no':'nc')+'">'+
     validate('changeover',glyph(k,0,0,scale,false,live?hot:pen,draw))+'</g>'
 }
 // A dashed line is the system boundary. The tap is the only junction here.
 function boundary(r){
    const tip=usageRole[r.role]||r.role;
    const ink=r.role==='outside'?'var(--muted)':r.role==='send'?'var(--safe)':'var(--accent)';
    const dash=x=>'<path d="M'+x+' 1V31" stroke="var(--muted)" stroke-width="1.3" stroke-dasharray="4 3"/>';
    const dot=(x,y)=>'<circle cx="'+x+'" cy="'+y+'" r="2.45" fill="'+ink+'"/>';
    const path=d=>trace(d,ink,1.65);
    let z='';
    switch(r.role){
      case 'read':z=dash(21)+path('M3 16H41')+tri(44,16,0,ink);break;
      case 'send':z=dash(21)+path('M44 16H7')+tri(3,16,180,ink);break;
      case 'duplex':z=dash(21)+path('M3 10H42M44 22H5')+tri(44,10,0,ink)+tri(3,22,180,ink);break;
      case 'outside':z=dash(39)+path('M1 16H29')+tri(31,16,0,ink);break;
      case 'passive':case 'tap':
        z=dash(13)+dash(37)+path('M1 12H48');
        if(r.role==='tap')z+=path('M25 12V26')+dot(25,12)+tri(25,30,90,ink);
        break;
      default:return esc(tip)
    }
    return '<span class="boundaryRole" title="'+esc(tip)+'" data-boundary="'+esc(r.role)+'">'+
      '<svg aria-hidden="true" width="49" height="32" viewBox="0 0 49 32">'+z+'</svg>'+esc(tip)+'</span>'
 }
 function supply(id,domainName){
   const t=domain(domainName||D.supply_map?.[id]?.domain||names[id]?.domain);
   return t==='signal'?'':swatch(t,id)
 }
 function unit(id){
   const d=devices?.[id],kind=d?.kind;
   if(!kind)return '';
   return swatch(kind,d.label||id)
 }
 function operator(c){
   const k=names?.[c.drive]?.kind;
   return !coil?.[c.owner]&&['selector','button'].includes(k)?k:null
 }
 function port(key){
   return key==='TRIGGER'?'trigger':key==='RESET'?'reset':'signal'
 }
 return {glyph,tri,figure,validate,branch,signal,duty,domain,swatch,contact,changeover,stencil,operator,port,boundary,supply,unit}
})();

function contactSample(c,actual){
 const pair=c.pair?Object.values(contacts).filter(t=>t.pair===c.pair&&t.owner===c.owner&&t.group_no===c.group_no&&t.left===c.left):[];
 const nc=pair.find(t=>(t.mechanical||t.kind)==='nc'),no=pair.find(t=>(t.mechanical||t.kind)==='no');
 function sample(x,ref){
   let ink=txt(x,20,ref?'Исходное':'В кадре','inkTag');
   if(no&&nc){
     const chosen=c===no?actual.closed:!actual.closed;
     ink+=schemaInk.changeover(x,68,4.2,chosen,ref,chosen&&!ref)+
       txt(x-38,72,no.pins?.[0]||'','inkTag','end')+txt(x+39,47,nc.pins?.[1]||'','inkTag','start')+
       txt(x+39,72,no.pins?.[1]||'','inkTag','start')
   }else ink+=schemaInk.contact(c,x,62,29,actual.closed,false,ref)+
       txt(x-39,66,c.pins?.[0]||'','inkTag','end')+txt(x+39,66,c.pins?.[1]||'','inkTag','start');
   return ink
 }
 const glyphs='<svg width="100%" height="98" viewBox="0 0 300 98" class="contactSample" aria-label="Нормальное положение и положение в кадре">'+
   sample(75,true)+sample(225,false)+'</svg>';
 return glyphs+(pair.length===2&&nc&&no?div(pair.map(v=>chip(contactLabel(v),'contact',v.id)).join(''),'row'):'')
}

// Only the selected candidate has terminal assignments. Rows without a
// saved graph are compared by their metrics, never by fabricated drawings.
function previewBranch(t){
 if(t.type==='a')return {...t,w:41,h:26};
 const children=t.children.map(previewBranch),serial=t.type==='s';
 const max=k=>Math.max(0,...children.map(c=>c[k])),sum=k=>children.reduce((n,c)=>n+c[k],0);
 return {...t,children,w:serial?sum('w'):max('w')+34,h:serial?max('h'):sum('h')}
}
function sparkBranch(t,x,y){
 if(t.type==='a'){
   const k=(t.wire.mechanical||t.wire.kind)==='no'?'g755_no':'g755_nc',mid=x+t.w/2;
   return '<g data-preview="'+esc(t.wire.id)+'"><title>'+esc(t.wire.drive+' · '+contactLabel(t.wire))+'</title>'+
      ln(x,y,mid-16,y)+'<g transform="translate('+mid+' '+y+')scale(-1 1)">'+glyph(k,0,0,16/7)+'</g>'+ln(mid+16,y,x+t.w,y)+'</g>'
 }
 if(t.type==='s'){
    let next=x;return t.children.map(c=>{const z=sparkBranch(c,next,y);next+=c.w;return z}).join('')
 }
 const ys=[],a=x+8,b=x+t.w-8;
 let next=y-t.h/2,result=ln(x,y,a,y)+ln(b,y,x+t.w,y);
 for(const child of t.children){
   const cy=next+child.h/2,left=x+(t.w-child.w)/2;
   ys.push(cy);next+=child.h;
   result+=ln(a,cy,left,cy)+sparkBranch(child,left,cy)+ln(left+child.w,cy,b,cy)
 }
 for(const xx of [a,b]){
   result+=ln(xx,ys[0],xx,ys.at(-1));
   for(const v of junctionYs(ys,y))result+=dot(xx,v,2.7)
 }
 return result
}
