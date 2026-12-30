/* Compiled topology, signal functions and terminal directions are separate things.
 * A functional mark never adds an edge, a contact number or a device to a project. */
const schemaInk=(()=>{
 const pen='var(--ink)',accent='var(--accent)',muted='var(--muted)',hot='var(--safe)';
 const stencil=k=>syms?.[k]||M?.stencils?.[k];
 const at=(x,y,s,g,props='')=>'<g transform="translate('+x+' '+y+') scale('+s+')" '+props+'>'+g+'</g>';
 function trace(d,c=pen,w=1.7){
   return '<path fill="none" stroke="'+c+'" stroke-width="'+w+'" d="'+d+'"/>';
 }
 function figure(k,x,y,s=1,c=pen){
   if(!k)return '';
   let z='';
   const art=(id,sc,flat=false,xx=0,yy=0,draw=null)=>glyph(id,xx,yy,sc,flat,c,draw);
   const direct={lamp:['lamp',2,true],relay:['coil',2],coil:['g756_coil',2],minimum:['g756_u_low',1.6],
       onDelay:['g756_slow_on',1.55],offDelay:['g756_slow_off',1.55],open:['g755_no',2.3],closed:['g755_nc',2.3],
       fuse:['fuse',2],breaker:['breaker',2],contactor:['g755_contactor_no',2.3],transfer:['g755_co_neutral',2.3],
       isolator:['g755_isolator',2.3],switch:['g755_switch',2.3],diode:['g730_diode',2,true],
       current_sensor:['g723_ct_i',1.32],shunt:['g755_no',2.3],limiter:['resistor',2,true],
       acdc:['g737_convert_rectifier',1.34,true],regulated:['g737_convert_dc',1.34,true],isolation:['g723_fig1',.95],
       charge:['g728_c',2],ac:['g721_sign_ac',3.45,true],dc:['g721_sign_dc_alt',3.7,true],
       rcd_sensor:['g767_diff',3.25,true],protective:['earth_pe',2.8,true]};
   if(Object.hasOwn(direct,k))z=art(...direct[k]);
   else if(k==='motor'){
     const id='g721_move_motor_dashed';
     // Use the machine and its letter. The mechanism has its own link in the view.
     z=art(id,2.75,true,0,0,stencil(id)?.draw?.slice(0,2))
   }else if(k==='button'||k==='selector'){
     const id=k==='button'?'g721_move_manual5_dashed':'g721_move_manual8_dashed';
     z=art(id,1.3,false,0,-13);
   }else if(k==='release')z=art('g721_move_manual13_dashed',1.55,true,-15,0);
   else if(k==='rcd')z=art('g755_switch',2.25)+art('g767_q_delta',3.6,true,8,8);
   else if(k==='stabilizer')z=art('g737_converter',4/3,true)+art('g721_sign_ac',.9,true,-3.5,-3.5)+art('g721_sign_ac',.9,true,3.5,3.5);
   else if(k==='storage')z=art('g721_sign_dc_alt',2.55,true,0,0)+trace('M-12 0a12 12 0 1 0 24 0a12 12 0 1 0 -24 0M-16 0h4M12 0h4',c);
   else if(k==='pulse'||k==='memory'){
     z=trace(k==='pulse'?'M-17 6H-10V-7H10V6H17M-10 9V14M10 9V14M-10 12H10':'M-16 6H-9V-6H17M-12 -10V10M9 -10V10',c)
   }else if(k==='trigger')z=trace('M-15 7H0V-7H15M-5 -1L0 -7L5 -1',c);
   else if(k==='reset')z=trace('M-15 -7H0V7H15M-5 1L0 7L5 1',c);
   else if(k==='thermalCut')z=trace('M-15 4H-9V-10A3 3 0 0 1 -3 -10V4A5 5 0 1 1 -9 4M-6 -4V9M2 6H5L13 -3M12 6H18',c);
   else if(k==='monitor'||k==='analog'){
     z=trace(k==='monitor'?'M-11 0a11 11 0 1 0 22 0a11 11 0 1 0 -22 0M-5 5L6 -6M0 -6H6V0':'M-16 7H5V-7H16M-16 3H-5V-7H5',c)
   }else if(k==='data'||k==='telemetry')z=trace('M-15 5H-8V-6H-1V5H7V-6H15',c);
   else if(k==='alarm')z=trace('M0 -12L13 10H-13ZM0 -5V3M0 5V7',c);
   else if(k==='neutral'||k==='return')z=trace('M-18 0H18',c);
   else if(k==='dry')z=art('g755_no',2.3);
   else if(k==='mergePower')z=trace('M-19 -9H-3L5 0H19M-19 9H-3L5 0',c)+tri(19,0,0,c);
   else if(k==='limitInrush')z=trace('M-17 10H-10V-5H-3L7 6H17M-17 -10H17',c);
   else if(k==='interlock')z=trace('M-17 -7H-8L2 -13M5 -7H17M-17 7H-8L2 1M5 7H17',c)+
        '<path d="M-4 -9V5" stroke="'+c+'" stroke-dasharray="3 2" stroke-width="1.3"/>';
   else if(k==='transferPair')z=art('g755_co',2);
   else if(k==='ssr')z=trace('M-18 0H-12M12 0H18M-12 -12H12V12H-12ZM-7 6H-2V-6H7M-2 6L4 0',c);
   else if(k==='ecb')z=trace('M-18 0H-12M12 0H18M-12 -11H12V11H-12ZM-4 -6V6M0 -5L7 0L0 5',c);
   else if(k==='storedPower')z=trace('M-19 0H-9M9 0H19M-9 -10H9V10H-9ZM-5 -4H0M-2.5 -6.5V-1.5M2 4H7',c);
   else if(k==='phaseCheck')z=trace('M-20 -8H-6M-20 0H-6M-20 8H-6M-6 -13H17V13H-6ZM-1 2L3 6L12 -6',c);
   else if(k==='dcBackup')z=art('g721_sign_dc_alt',1.7,true,0,0)+trace('M-19 0H-10M10 0H19M-10 -10H10V10H-10ZM0 10V14M-6 14H6',c);
   else if(k==='external'||k==='out'||k==='signal'||k==='feedback'){
     z=trace(k==='feedback'?'M-14 6H10V-6H-14M-8 -12L-14 -6L-8 0':'M-16 0H13M-14 -6V6',c)+
       (k==='feedback'?'':tri(17,0,0,c))
   }else if(k==='and'||k==='or'||k==='not'){
     z=trace('M-15 0H-10M10 0H16M-10 -11H10V11H-10Z',c)+
        txt(0,4,k==='and'?'&':k==='or'?'≥1':'1','signText')+
        (k==='not'?'<circle cx="13" cy="0" r="3" stroke="'+c+'" stroke-width="1.5" fill="var(--paper)"/>':'')
   }
   return z?at(x,y,s,z,'data-role-sign="'+esc(k)+'"'):''
 }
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
     glyph(k,0,0,scale,false,live?hot:pen,draw)+'</g>'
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
 return {figure,branch,signal,duty,domain,swatch,contact,changeover,stencil,operator,port,boundary,supply,unit}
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
