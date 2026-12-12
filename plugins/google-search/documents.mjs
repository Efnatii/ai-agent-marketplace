// Optional verification of public search results. The browser's profile,
// cookies and proxy credentials are never forwarded to document hosts.
import { lookup } from "node:dns";
import { get } from "node:https";
import { BlockList, isIP } from "node:net";
import { DOMParser } from "./extension/vendor/linkedom.mjs";

const excluded = new BlockList();
for (const range of ["0.0.0.0/8","10.0.0.0/8","100.64.0.0/10","127.0.0.0/8","169.254.0.0/16",
  "172.16.0.0/12","192.0.0.0/24","192.0.2.0/24","192.88.99.0/24","192.168.0.0/16","198.18.0.0/15",
  "198.51.100.0/24","203.0.113.0/24","224.0.0.0/3"]) {
  const [addr,len]=range.split("/");
  excluded.addSubnet(addr,Number(len));
}

export function publicResult(address) {
  const url = new URL(address);
  if (url.protocol!=="https:" || url.port || url.username || url.password ||
      isIP(url.hostname) || url.hostname.startsWith("[") || !url.hostname.includes(".") ||
      /\.(?:internal|local|localhost|home|lan|onion)\.?$/iu.test(url.hostname)) throw Error("unsafe_target");
  url.hash="";
  return url;
}

function publicLookup(host,options,done) {
  // Check the exact address used for this connection, including redirects.
  lookup(host,{family:4,all:true},(error,rows)=>{
    if (error || !rows?.length || rows.some(r=>r.family!==4 || excluded.check(r.address))) {
      done(new Error("not_public"));
      return;
    }
    done(null,rows[0].address,4);
  });
}

async function download(address, signal, pdf,scope) {
  for(let i=0;i<4;i++) {
    const target=publicResult(address);
    if(scope && target.hostname!==scope && !target.hostname.endsWith("."+scope))return;
    const res=await new Promise((resolve,reject)=>{
      get(target,{agent:false,signal,family:4,lookup:publicLookup,headers:pdf?{Range:"bytes=0-31"}:
        {Accept:"text/html, text/plain;q=0.8"}}, resolve).on("error",reject);
    });
    try {
      if ([301,302,303,307,308].includes(res.statusCode) && res.headers.location) {
        address=new URL(res.headers.location,target).href;
        continue;
      }
      if (![200,206].includes(res.statusCode) || (!pdf && res.statusCode!==200))return;
      const type=res.headers["content-type"]??"";
      if(!pdf&&!/^text\/(plain|html)\b/iu.test(type))return;
      let size=0;
      const chunks=[];
      for await(const buf of res) {
        chunks.push(buf);
        size+=buf.length;
        if(pdf && size>=5)break;
        if(size>2500000)return;
      }
      const bytes=Buffer.concat(chunks);
      if(pdf)return bytes.subarray(0,5).toString()==="%PDF-"?"PDF":undefined;
      const page=new TextDecoder(type.match(/charset=["']?([\w-]+)/iu)?.[1]??"utf-8",{fatal:true}).decode(bytes);
      if(/^text\/plain\b/iu.test(type))return page;
      return mainText(page);
    } finally {res.destroy();}
  }
}

export function mainText(html) {
  const doc=new DOMParser().parseFromString(html,"text/html");
  if (doc.querySelector("#captcha-form, form[action*='/captcha'], [class*='CaptchaCheckbox']"))return;
  for(const n of doc.querySelectorAll("script,style,noscript,nav,footer,aside,template,[hidden],[aria-hidden=true]"))n.remove();
  const root=doc.querySelector("main,[role=main],.mw-parser-output,article")??doc.body;
  if(!root)return;
  for(const n of root.querySelectorAll("p,br,li,h1,h2,h3,h4,div,section,tr"))n.after(" ");
  return root.textContent;
}

const normalize=s=>s.normalize("NFKC").replace(/\s+/gu," ").trim().toLowerCase();
export function matchesBody(body,args) {
  if(!body?.trim())return false;
  if(args.file_type==="pdf")return body==="PDF";
  const text=normalize(body);
  const match=term=>{
    const token=normalize(term).replace(/[.*+?^$()|[\]\\{}]/gu,"\\$&");
    return new RegExp("(^|[^\\p{L}\\p{M}\\p{N}])"+token+"(?=$|[^\\p{L}\\p{M}\\p{N}])","u").test(text);
  };
  return (!args.exact||match(args.exact)) && (!args.exclude||!match(args.exclude)) &&
    (!args.any_of||args.any_of.some(match)) && [...args.word_forms??[],...args.required_words??[]].every(match);
}

export function withDocumentDefaults(args) {
  const scope=args.host || args.site || args.domain;
  if(args.verify_content!==undefined || args.mode!=="web" || !scope || !args.exact || args.file_type)return args;
  return {...args,verify_content:true,verify_scope:scope.toLowerCase()};
}

export function checkBodyArgs(args) {
  if(!args.verify_content)return;
  const terms=args.exact||args.exclude||args.any_of||args.word_forms||args.required_words;
  if(args.mode!=="web" || (args.file_type ? args.file_type!=="pdf" || terms : !terms)) {
    throw new TypeError("В режиме сайтов задайте слова для проверки текста или отдельно тип файла pdf для проверки сигнатуры.");
  }
}

export async function verifyResults(output,args,read=download) {
  if(!args.verify_content||output.status!=="ok")return output;
  const unique=new Map();
  for(const row of output.results) {
    try {const url=publicResult(row.url).href;if(!unique.has(url))unique.set(url,row);} catch {}
  }
  const deadline=AbortSignal.timeout(11500);
  const pending=[...unique];
  const results=[];
  let checked=0;
  while(pending.length && results.length<args.limit && !deadline.aborted) {
    const group=pending.splice(0,3);
    const pages=await Promise.allSettled(group.map(([url])=>read(url,
      AbortSignal.any([deadline,AbortSignal.timeout(4800)]),args.file_type==="pdf",args.verify_scope)));
    for(const [i,page] of pages.entries()) {
      if(page.status!=="fulfilled" || !page.value)continue;
      checked++;
      if(matchesBody(page.value,args))results.push(group[i][1]);
    }
  }
  return {...output,results:results.slice(0,args.limit),status:results.length?"ok":"document_filter_unconfirmed",
    content_check:args.file_type==="pdf"?"pdf":"body",checked_documents:checked};
}
