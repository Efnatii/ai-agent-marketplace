'use strict';
/* Shared drawing primitives for equipment in both viewers.
 * Rendering is read-only. Local coordinates are those of the source stencil. */
const cadInk=(stencil,esc,label)=>{
 const pen='var(--ink)';
 function tri(x,y,ang=0,c='var(--ink)'){return '<path d="M0 0L-9 -4V4Z" transform="translate('+x+' '+y+')rotate('+ang+')" fill="'+c+'"/>'}
 function glyph(k,x,y,scale=2,vertical=false,col='var(--ink)',strokes=null){
  const g=stencil(k); if(!g?.draw?.length)return '';
  const xy=(x,y)=>x.join?x.join(','):[x,y].join(' ');
  let yy='<g data-glyph="'+esc(k)+'" transform="translate('+x+' '+y+') scale('+scale+') '+(vertical?'scale(1 -1)':'matrix(0 1 -1 0 0 0)')+'" fill="none" stroke="'+col+'" stroke-width="'+1.65/scale+'" stroke-linecap="round" stroke-linejoin="round">';
  for(const [op,...z] of strokes||g.draw){
    if(op==='L')yy+='<polyline stroke-width="'+(z[0]===2?1.03:1.65)/scale+'" points="'+z[1].map(v=>xy(v)).join(' ')+'"/>';
    else if(op==='F')yy+='<path stroke="none" fill-rule="evenodd" fill="'+col+'" d="'+z.map(p=>'M'+p.map(v=>xy(v)).join('L')+'Z').join('')+'"/>';
    else if(op==='T')yy+='<text transform="translate('+xy(z[0],z[1])+') rotate('+z[3]+') scale(1 -1)" stroke="none" style="font-size:'+(z[2]*1.17)+'px;fill:'+col+'">'+esc(z[4])+'</text>';
    else if(['W','D','C'].includes(op)){
      const [cx,cy,r,inner]=z;
      if(inner>0){
        const ring=d=>'M'+(cx-d)+' '+cy+'a'+d+' '+d+' 0 1 1 '+(2*d)+' 0a'+d+' '+d+' 0 1 1 '+(-2*d)+' 0Z';
        yy+='<path fill="'+col+'" stroke="none" fill-rule="evenodd" d="'+ring(r)+ring(inner)+'"/>';
      }else yy+='<circle cx="'+cx+'" cy="'+cy+'" r="'+r+'"'+(op==='C'?'':' stroke="none" fill="'+(op==='W'?'var(--paper, var(--canvas))':col)+'"')+'/>';
    }
  }
  return yy+'</g>'
 }
 const at=(x,y,s,g,props='')=>'<g transform="translate('+x+' '+y+') scale('+s+')" '+props+'>'+g+'</g>';
 function trace(d,c=pen,w=1.7){
   return '<path fill="none" stroke="'+c+'" stroke-width="'+w+'" d="'+d+'"/>';
 }
 // Check the emitted glyph family, independently of article resolution or energized state.
 function validate(role,svg){
   const keys={open:['g755_no'],closed:['g755_nc'],changeover:['g755_co'],
     onDelay:['g756_slow_on'],offDelay:['g756_slow_off'],rcd:['g755_switch','g767_q_diff'],
     breaker:['breaker'],rcd_sensor:['g767_diff'],contactor:['g755_contactor_no']};
   if(!Object.hasOwn(keys,role))return svg;
   const got=[...svg.matchAll(/data-glyph="([^"]+)"/g)].map(v=>v[1]);
   if(!keys[role].every(k=>got.includes(k))||got.some(k=>!keys[role].includes(k)))
     throw Error('УГО · '+role+' · ожидается '+keys[role].join(' + ')+', получено '+(got.join(' + ')||'—'));
   return svg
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
   else if(k==='rcd')z=art('g755_switch',2.25)+art('g767_q_diff',5.0,true,9,10);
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
        label(0,4,k==='and'?'&':k==='or'?'≥1':'1','signText')+
        (k==='not'?'<circle cx="13" cy="0" r="3" stroke="'+c+'" stroke-width="1.5" fill="var(--paper, var(--canvas))"/>':'')
   }
   validate(k,z);
   return z?at(x,y,s,z,'data-role-sign="'+esc(k)+'"'):''
 }
 return {figure,glyph,tri,trace,validate}
};
