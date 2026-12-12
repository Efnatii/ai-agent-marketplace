// Only a reader created for an active extension request has a matching port.
if (self !== top && location.origin === "https://yandex.ru" && location.pathname === "/user-id" &&
    !location.search && /^#codex-id-[a-f0-9-]{36}$/u.test(location.hash)) {
  const key = location.hash.slice(1);
  const channel = chrome.runtime.connect({name:key});
  let connected = true;
  channel.onDisconnect.addListener(() => { connected = false; });
  const start = async ({login,deadline}) => {
    channel.onMessage.removeListener(start);
    try {
      const {inspectIDWidget} = await import(chrome.runtime.getURL("id-widget.mjs"));
      let last;
      for(let n=0;n<22 && connected && Date.now()<deadline;n++) {
        const profile = inspectIDWidget(null,null,false,deadline,key);
        if (profile?.reason) return channel.postMessage(profile);
        const snapshot = profile && JSON.stringify(profile);
        if (snapshot && snapshot===last && (profile.accounts.length>1 || n>=5)) {
          if (!login || profile.current===login) return channel.postMessage(profile);
          if (!profile.accounts.some(a=>a.login===login)) return channel.postMessage({reason:"switch_required"});
          if (!connected || Date.now()>=deadline) break;
          // Navigation can tear down the messaging context. The parent only
          // performs a fresh read afterwards, even when the reply is lost.
          channel.postMessage({switching:true});
          inspectIDWidget(login,profile.current,false,deadline,key);
          return;
        }
        last=snapshot;
        await new Promise(resolve=>setTimeout(resolve,240));
      }
      if(connected)channel.postMessage({reason:"profile_ui"});
    } catch { if(connected)channel.postMessage({reason:"profile_ui"}); }
  };
  channel.onMessage.addListener(start);
}
