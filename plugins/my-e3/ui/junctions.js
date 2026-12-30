/* A point is a junction only where at least three different arms meet.
   A duplicate branch, elbow, or feed ending at a turn contributes no extra arm. */
function junctionYs(taps, feed=null, ends=[]){
 const outgoing=new Set(taps),incoming=feed==null?new Set():new Set([feed]);
 const all=[...new Set([...outgoing,...incoming,...ends])];
 if(!all.length)return [];
 const a=Math.min(...all),b=Math.max(...all);
 return all.filter(y=>(y>a)+(y<b)+incoming.has(y)+outgoing.has(y)>=3);
}
