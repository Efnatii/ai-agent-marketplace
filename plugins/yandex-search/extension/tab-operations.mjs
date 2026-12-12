// A host can leave tabs.create/get or scripting.executeScript unresolved
// long after the relay has returned. Stop *before* starting another action.
export function tabOperations(budget = 29000) {
  const end = Date.now() + budget;
  let expired = false;
  function check() {
    if (expired || Date.now() >= end) {
      expired = true;
      throw new Error("tab_timeout");
    }
  }
  async function run(start, late) {
    check();
    let timer;
    try {
      const task = Promise.resolve(start()).then(value => {
        if (expired || Date.now() >= end) late?.(value);
        check();
        return value;
      });
      return await Promise.race([task, new Promise((_, reject) => {
        timer = setTimeout(() => {
          expired = true;
          reject(new Error("tab_timeout"));
        }, Math.max(0, end - Date.now()));
      })]);
    } finally { clearTimeout(timer); }
  }
  return {
    end, check, run,
    get: id => run(() => chrome.tabs.get(id)),
    query: options => run(() => chrome.tabs.query(options)),
    update: (id, options) => run(() => chrome.tabs.update(id, options)),
    execute: options => run(() => chrome.scripting.executeScript(options)),
    create: options => run(() => chrome.tabs.create(options), tab => {
      // Only a tab returned by this create, still on our requested URL.
      if (!Number.isInteger(tab?.id)) return;
      void chrome.tabs.get(tab.id).then(view => {
        if (view?.url === options.url && (!view.pendingUrl || view.pendingUrl === options.url)) {
          return chrome.tabs.remove(tab.id);
        }
      }).catch(() => {});
    }),
  };
}

// A close acknowledgement can also go missing. Do not retry the close.
export async function closeTemporary(id) {
  if (!Number.isInteger(id)) return;
  await tabOperations(1200).run(() => chrome.tabs.remove(id)).catch(() => {});
}
