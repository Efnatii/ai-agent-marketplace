// Use a single private copy of the normal Yandex chooser in an existing
// first-party page. No browser tab or popup and no access to cookies.
import { tabOperations } from "./tab-operations.mjs";

const origins = ["https://yandex.ru","https://id.yandex.ru","https://ya.ru","https://www.yandex.ru"];
const pause = ms => new Promise(resolve=>setTimeout(resolve,ms));

function mountReader(origin,key,deadline) {
  if (location.origin!==origin || !document.body || Date.now()>=deadline ||
      document.querySelector("#captcha-form, form[action*='/captcha'], [class*='CaptchaCheckbox']")) return false;
  const frame=document.createElement("iframe");
  frame.id=key;
  frame.tabIndex=-1;
  frame.setAttribute("aria-hidden","true");
  frame.setAttribute("sandbox","allow-scripts allow-same-origin allow-forms");
  frame.style.cssText="position:fixed;left:-6000px;top:0;width:440px;height:720px;pointer-events:none;opacity:0";
  frame.src="https://yandex.ru/user-id#"+key;
  document.body.append(frame);
  setTimeout(()=>frame.remove(),Math.max(1,deadline-Date.now()+500));
  return true;
}

async function readOnce(tab,login,io) {
  io.check();
  const key="codex-id-"+crypto.randomUUID();
  const until=Math.min(io.end-1000,Date.now()+8500);
  const target={tabId:tab.id};
  let timer,port,respond;
  const result=new Promise(resolve=>{respond=resolve;});
  const connect=client=>{
    const from=client.sender;
    if(port || client.name!==key || from?.id!==chrome.runtime.id || from.tab?.id!==tab.id ||
        !(from.frameId>0) || from.url!=="https://yandex.ru/user-id#"+key || Date.now()>=until)return;
    port=client;
    port.onMessage.addListener(respond);
    port.onDisconnect.addListener(()=>respond({reason:"profile_ui"}));
    port.postMessage({login,deadline:until});
  };
  chrome.runtime.onConnect.addListener(connect);
  try {
    const [mounted]=await io.execute({target,func:mountReader,args:[new URL(tab.url).origin,key,until]});
    if(!mounted?.result)return {reason:"profile_page"};
    timer=setTimeout(()=>respond({reason:"profile_ui"}),Math.max(0,until-Date.now()));
    const data=await result;
    if(data?.switching)await pause(2250);
    return data ?? {reason:"profile_ui"};
  } finally {
    clearTimeout(timer);
    chrome.runtime.onConnect.removeListener(connect);
    port?.disconnect();
    await tabOperations(900).execute({target,func:id=>document.getElementById(id)?.remove(),args:[key]}).catch(()=>{});
  }
}

export async function readEmbeddedAccounts(io,login) {
  const candidates=await io.query({url:origins.map(o=>o+"/*")});
  const tab=candidates.filter(t=>t.status==="complete" && t.url && origins.includes(new URL(t.url).origin))
    .sort((a,b)=>origins.indexOf(new URL(a.url).origin)-origins.indexOf(new URL(b.url).origin))[0];
  if(!tab)return {reason:"profile_page"};
  const result=await readOnce(tab,login,io);
  if(!result.switching)return result;
  // Never send the requested login again. Verify the actual account in a
  // separate document after the redirect before reporting success.
  for(let n=0;n<3;n++) {
    io.check();
    const seen=await readOnce(tab,null,io);
    if(seen.reason || seen.current===login || n===2)return seen;
    await pause(900);
  }
  return {reason:"switch_required"};
}
