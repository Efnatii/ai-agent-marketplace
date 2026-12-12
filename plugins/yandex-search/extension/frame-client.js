// Only a directly embedded child of this extension may request work.
// Nothing is exchanged with page scripts, including via window.postMessage.
if (window !== top && location.ancestorOrigins.length === 1 &&
    location.ancestorOrigins[0] === "chrome-extension://" + chrome.runtime.id) {
  const port = chrome.runtime.connect({name:"search-offscreen-child"});
  const run = async ({job, address}) => {
    port.onMessage.removeListener(run);
    try {
      if (new URL(address).origin !== location.origin) throw Error("wrong origin");
      const {runRendered} = await import(chrome.runtime.getURL("rendered.mjs?v=1.8.0"));
      const result = await runRendered(async (fn,args)=>fn(...args), job, address, null, true);
      port.postMessage(result);
    } catch {
      port.postMessage({status:"hidden_render_unavailable",results:[]});
    }
  };
  port.onMessage.addListener(run);
}
