// A read-only probe of an existing page never interacts with its menu.
export async function inspectProfiles(login, passive = false) {
  if (!/^https:\/\/(?:www\.)?(?:ya\.ru|yandex\.ru|yandex\.com)$/u.test(location.origin)) return { reason: "profile_page" };
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const shown = node => node?.getClientRects().length > 0;
  const byLogin = new Map();
  function profile(element) {
    if (!element) return;
    const label = [element.getAttribute("aria-label"), element.title, element.innerText].filter(Boolean).join("\n");
    const emails = new Set(label.match(/[\w.+-]+@[\w.-]+\.[a-z]{2,}/giu));
    if (emails.size > 1) return;
    const email = [...emails][0];
    const caption = element.querySelector(".UserID-Login, [class*='Account-Login'], [data-testid='user-login']");
    const handle = element.getAttribute("data-login") || element.getAttribute("data-user-login") ||
      email?.split("@")[0] || caption?.innerText?.trim() ||
      label.match(/(?:Яндекс ID|Yandex ID|Аккаунт|Профиль|пользователь)[: \t]+([a-z0-9._-]+)/iu)?.[1];
    if (!handle || !/^[a-z0-9._-]{1,80}$/iu.test(handle)) return;
    const name = element.querySelector("[class*='Name'], [class*='name']")?.innerText?.trim() || handle;
    return { login: handle.toLowerCase(), name: name.slice(0, 100), email: email || "" };
  }
  let avatar;
  for (let attempt = 0; attempt < (passive ? 1 : 12); attempt++) {
    if (document.querySelector("#captcha-form, form[action*='/captcha'], [class*='CaptchaCheckbox']")) {
      return { reason: "blocked" };
    }
    avatar = Array.from(document.querySelectorAll(
      "header [data-login], header [data-user-login], .legouser__current-account, .headline__personal-menu, .headline__personal-avatar, " +
      "[class*='UserPic'] a, [class*='UserPic'] button, a[aria-label*='Яндекс ID'], " +
      "button[aria-label*='Яндекс ID'], [data-testid='user-pic'], .user-pic, " +
      ".usermenu-portal [aria-label^='Профиль, вход выполнен'][aria-haspopup], button.UserID-Account"
    )).find(shown);
    if (avatar) break;
    await wait(200);
  }
  if (passive && !avatar) return { reason:"profile_ui" };
  if (/вход не выполнен|not signed in/iu.test(avatar?.getAttribute("aria-label") ?? "") ||
      [...document.querySelectorAll(".headline__personal-enter, a[href*='passport.yandex'][href*='auth']")].some(shown) && !profile(avatar)) {
    return { accounts: [] };
  }
  if (!avatar) return { reason: "profile_ui" };
  const primary = profile(avatar);
  if (primary) byLogin.set(primary.login, primary);
  const link = avatar.closest("a[href]");
  const menuEntries = () => Array.from(document.querySelectorAll(
    "[role=menu] [data-login], [role=dialog] [data-login], [class*='AccountSwitcher'] [data-login], " +
    ".legouser__account, .legouser__current-account, [class*='UserAccount'], [data-testid*='account-item'], " +
    "[class*='AccountSwitcher'] [data-user-login], [class*='UserMenu'] [data-login], [role=menuitem][data-login], " +
    ".usermenu-portal [data-login], .usermenu-portal [data-user-login], .UserID-Account[aria-current], " +
    ".UserID-Menu [role=menuitem], .UserID-Menu [aria-current], .usermenu-portal [role=menuitem], " +
    ".usermenu-portal [aria-current=true], [role=menu] [role=menuitem][aria-checked]"
  )).filter(shown);
  if (!passive && avatar.getAttribute("aria-expanded") !== "true" &&
      (!link || link.getAttribute("href")?.startsWith("#") || link.matches("[aria-haspopup=true], [aria-haspopup=menu]"))) {
    avatar.click();
    // The portal mounts asynchronously, sometimes after the avatar has finished loading.
    for (let attempt = 0; attempt < 20; attempt++) {
      await wait(200);
      const entries = menuEntries();
      if (entries.length && entries.some(e => profile(e) && (!login || profile(e).login === login))) {
        await wait(250);
        break;
      }
    }
  }
  const entries = menuEntries();
  let current = primary?.login;
  for (const entry of entries) {
    const item = profile(entry);
    if (!item) continue;
    byLogin.set(item.login, item);
    if (entry.matches("[aria-current=true], [aria-checked=true], .legouser__current-account, [data-current=true]")) {
      current = item.login;
    }
  }
  if (!passive && login && current !== login) {
    // A profile label alone is never permission to navigate an unrelated menu link.
    const target = entries.find(entry => profile(entry)?.login === login &&
      entry.matches("[data-login], [data-user-login], .legouser__account, [class*='UserAccount'], " +
        "[data-testid*='account-item'], [role=menuitem][aria-checked=false]"));
    const control = target?.closest("button, a, [role=menuitem]") ?? target?.querySelector("button, a");
    const href = control?.closest("a[href]")?.href;
    if (control && (!href || /^https:\/\/(?:passport\.yandex\.(?:ru|com)|(?:id\.)?yandex\.ru|ya\.ru)\//u.test(href))) {
      control.click();
      return { switching: true };
    }
  }
  return byLogin.size ? { accounts: [...byLogin.values()], current } : { reason: "profile_ui" };
}

export function resolveProfiles(previous, result, login) {
  if (result.reason) return { yandexRefreshStatus: result.reason, yandexAccount: null };
  const found = new Map(result.accounts.filter(item => item.login).map(item => [item.login, item]));
  const slots = new Map(previous.filter(row => found.has(row.login)).map(row => [row.login, row.index]));
  const used = new Set(slots.values());
  const yandexAccounts = [];
  for (const item of found.values()) {
    const index = slots.get(item.login) ?? Array.from({ length: 10 }, (_, n) => n).find(n => !used.has(n));
    if (index === undefined) continue;
    used.add(index);
    yandexAccounts.push({ ...item, index });
  }
  const selected = yandexAccounts.find(row => row.login === result.current);
  const status = !yandexAccounts.length ? "empty" :
    !selected || (login && selected.login !== login) ? "switch_required" : "ok";
  return { yandexAccounts, yandexAccount: selected?.index ?? null, yandexRefreshStatus: status };
}

async function readOpenProfile() {
  const tabs = await chrome.tabs.query({ url: ["https://ya.ru/*", "https://yandex.ru/*", "https://www.yandex.ru/*"] });
  for (const tab of tabs.filter(t => t.status === "complete").slice(0, 3)) {
    try {
      const [packet] = await chrome.scripting.executeScript({
        target: { tabId:tab.id }, func: inspectProfiles, args:[null, true],
      });
      if (packet?.result?.reason === "blocked" || packet?.result?.current) return packet.result;
    } catch { /* The page may have navigated since the query. */ }
  }
}

export async function refreshYandexAccounts(index) {
  const saved = await chrome.storage.local.get("yandexAccounts");
  const previous = saved.yandexAccounts ?? [];
  const login = previous.find(row => row.index === index)?.login;
  if (index !== undefined && !login) return false;
  await chrome.storage.local.set({ yandexRefreshStatus: "pending" });
  let tab;
  try {
    const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
    const inspect = async target => {
      let reason = "profile_page";
      for (let attempt = 0; attempt < 20; attempt++) {
        await pause(350);
        const view = await chrome.tabs.get(tab.id).catch(() => undefined);
        if (!view) {
          if (attempt < 4) continue;
          return { reason:"profile_page" };
        }
        if (/^https:\/\/passport\.yandex\.(ru|com)\//u.test(view.url)) return { accounts: [] };
        if (/^https:\/\/(?:www\.)?(?:ya\.ru|yandex\.ru|yandex\.com)\//u.test(view.url) &&
            (view.status === "complete" || attempt >= 10)) {
          // A new tab may briefly show a browser error document. Wait until it can
          // run a read-only probe before issuing the one allowed switch.
          if (target) {
            const ready = await chrome.scripting.executeScript({
              target: {tabId:tab.id}, func: () => document.readyState === "complete" && Boolean(document.body),
            }).catch(() => undefined);
            if (!ready?.[0]?.result) continue;
          }
          try {
            const [packet] = await chrome.scripting.executeScript({
              target: { tabId: tab.id }, func: inspectProfiles, args: [target ?? null],
            });
            if (packet?.result) return packet.result;
            if (target) return { switching:true };
            reason = "profile_ui";
          } catch {
            // A navigation can destroy the script context during a switch. Never click twice.
            if (target) return { switching: true };
          }
          if (attempt > 12) break;
        }
      }
      return { reason };
    };
    tab = await chrome.tabs.create({ url: "https://ya.ru/", active: true }).catch(() => undefined);
    let result = Number.isInteger(tab?.id) ? await inspect(login) : { reason:"profile_page" };
    if (result?.switching) {
      await pause(1300);
      await chrome.tabs.update(tab.id, { url: "https://ya.ru/" });
      result = await inspect();
    }
    if (!login && ["profile_page","profile_ui"].includes(result.reason)) {
      const profile = await readOpenProfile().catch(() => undefined);
      if (profile) result = profile;
    }
    await chrome.storage.local.set(resolveProfiles(previous, result, login));
  } catch {
    await chrome.storage.local.set({ yandexRefreshStatus: "failed", yandexAccount: null });
  } finally {
    if (Number.isInteger(tab?.id)) await chrome.tabs.remove(tab.id).catch(() => {});
  }
  return true;
}
