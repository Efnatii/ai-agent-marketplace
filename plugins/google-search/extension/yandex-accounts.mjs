import { tabOperations, closeTemporary } from "./tab-operations.mjs";

// Report the running reader independently of the manifest supplied by the host.
export const readerVersion = "1.7.2";
const accountPage = "https://yandex.ru/user-id";

// Serialized by Chrome. A top-level widget is only actionable on its own
// dedicated page. The embedded fallback must run in a child frame.
export function inspectIDWidget(login, expected, standalone = false, deadline) {
  if ((self === top) !== standalone || location.origin !== "https://yandex.ru" || location.pathname !== "/user-id") return;
  if (standalone && (location.search || location.hash)) return;
  if (document.querySelector("#captcha-form, form[action*='/captcha'], [class*='CaptchaCheckbox']")) return {reason:"blocked"};
  function readWidget(body) {
    const clean = value => String(value ?? "").replace(/[\u200b\u200e\u200f\ufeff]/gu, "").trim();
    const handle = value => {
      const raw = clean(value).split(/[•·]/u).at(-1).trim().toLowerCase();
      const id = raw.replace(/@(?:ya\.ru|yandex\.(?:ru|com))$/u, "");
      return /^(?=.*[a-z])[a-z0-9._-]{1,80}$/u.test(id) ? id : undefined;
    };
    const picture = img => {
      try {
        const url = new URL(img.src);
        const match = url.pathname.match(/^\/get-yapic\/([1-9]\d*\/[a-z0-9_-]+)\//iu);
        return url.hostname === "avatars.mds.yandex.net" && url.protocol === "https:" ? match?.[1] : undefined;
      } catch { return undefined; }
    };
    const shown = el => el?.getClientRects().length > 0 && !el.closest("[hidden],[aria-hidden=true]");
    const root = body?.querySelector("[data-testid=auth]");
    const label = root?.querySelector("[data-testid=user-login]");
    const current = shown(label) && handle(label.innerText);
    if (!current) return;
    const primary = [...root.querySelectorAll("img[data-testid=avatar]")].find(el => !el.closest("a.UserItem"));
    const accounts = [{ login:current, name:clean(root.querySelector(".UserId-FirstLine")?.innerText).slice(0,100) || current,
      avatar:picture(primary) }];
    const controls = new Map();
    for (const link of root.querySelectorAll("a.UserItem[data-testid=user-item]")) {
      if (!shown(link) || link.getAttribute("aria-disabled") === "true" || !link.href) continue;
      const url = new URL(link.href);
      if (url.origin !== "https://passport.yandex.ru" || url.pathname !== "/passport" || url.username || url.password ||
          url.searchParams.get("mode") !== "embeddedauth" || url.searchParams.get("action") !== "change_default" ||
          !/^\d+$/u.test(url.searchParams.get("uid") ?? "") || link.target !== "_parent") continue;
      const parts = link.innerText.split(/\n/u).map(clean).filter(Boolean);
      const login = handle(parts.at(-1));
      if (!login || login === current || controls.has(login)) return;
      controls.set(login, link);
      accounts.push({login, name:parts.length > 1 ? parts[0].slice(0,100) : login,
        avatar:picture(link.querySelector("img[data-testid=avatar]"))});
    }
    return {current, accounts, controls};
  }
  const data = readWidget(document.body);
  if (!data) return;
  const { current, accounts, controls } = data;
  if (login && current !== login) {
    if (expected !== current || !controls.has(login)) return { reason: "switch_required" };
    if (Date.now() >= deadline) return {reason:"switch_required"};
    controls.get(login).click();
    return { switching: true };
  }
  return { current, accounts };
}

// Some hosts only expose the main document to scripting. Use the same
// account chooser there without requesting access to all frames or cookies.
async function standaloneProfiles(io, tabId, login) {
  const run = async (target, expected) => {
    const [packet] = await io.execute({
      target: { tabId }, func: inspectIDWidget, args:[target, expected, true, io.end],
    });
    return packet?.result;
  };
  let prior;
  for (let attempt=0; attempt<16; attempt++) {
    io.check();
    const result = await run(null, null).catch(error =>
      /showing error page/iu.test(error?.message ?? "") ? {reason:"profile_page"} : undefined);
    if (result?.reason) return result;
    if (result?.current) {
      const signature = JSON.stringify([result.current, result.accounts.map(a=>[a.login,a.avatar])]);
      if (signature === prior && (result.accounts.length > 1 || attempt >= 5)) {
        if (!login || result.current === login) return result;
        if (!result.accounts.some(row => row.login === login)) return {reason:"switch_required"};
        // Never repeat the activation, even if navigation destroys the reply.
        return (await run(login, result.current).catch(() => undefined)) ?? {switching:true};
      }
      prior = signature;
    } else prior = undefined;
    await new Promise(resolve=>setTimeout(resolve,250));
  }
  return {reason:"profile_ui"};
}

async function widgetProfiles(io, tabId, login) {
  for (let attempt = 0; attempt < 18; attempt++) {
    io.check();
    const packets = await io.execute({
      target: { tabId, allFrames:true }, func: inspectIDWidget, args:[null,null],
    }).catch(() => []);
    const candidates = packets.filter(row => row.frameId > 0 && row.result?.current);
    if (candidates.length > 1) return { reason: "profile_ui" };
    const widget = candidates[0];
    if (widget && (widget.result.accounts.length > 1 || attempt >= 6)) {
      if (!login || widget.result.current === login) return widget.result;
      if (!widget.documentId || !widget.result.accounts.some(row => row.login === login)) return {reason:"switch_required"};
      // Act exactly once in the document we just inspected. A change can destroy
      // its execution context. Verify on a fresh page even if no reply survived.
      const [packet] = await io.execute({
        target: { tabId, documentIds:[widget.documentId] }, func: inspectIDWidget,
        args:[login, widget.result.current, false, io.end],
      }).catch(() => []);
      return packet?.result ?? { switching:true };
    }
    await new Promise(resolve=>setTimeout(resolve,250));
  }
  return {reason:"profile_ui"};
}

// A read-only probe of an existing page never interacts with its menu.
export async function inspectProfiles(login, passive = false, deadline) {
  const identity = location.origin === "https://id.yandex.ru";
  if (!identity && !/^https:\/\/(?:www\.)?(?:ya\.ru|yandex\.ru|yandex\.com)$/u.test(location.origin)) return { reason: "profile_page" };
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
    avatar = Array.from(document.querySelectorAll(identity ? "button.UserID-Account[aria-haspopup]" :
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
  if (identity) {
    if (!passive && avatar.getAttribute("aria-expanded") !== "true") avatar.click();
    return { widget:true };
  }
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
      if (document.querySelector("iframe.UserWidget-Iframe, iframe[src^='https://yandex.ru/user-id']")) return {widget:true};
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
      if (Date.now() >= deadline) return {reason:"switch_required"};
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

async function readOpenProfile(io) {
  const tabs = await io.query({ url: ["https://ya.ru/*", "https://yandex.ru/*", "https://www.yandex.ru/*"] });
  for (const tab of tabs.filter(t => t.status === "complete").slice(0, 3)) {
    io.check();
    try {
      if (tab.url === accountPage) {
        const profile = await standaloneProfiles(io, tab.id);
        if (profile?.reason === "blocked" || profile?.current) return profile;
        continue;
      }
      const [packet] = await io.execute({
        target: { tabId:tab.id }, func: inspectProfiles, args:[null, true],
      });
      if (packet?.result?.reason === "blocked" || packet?.result?.current) return packet.result;
    } catch { /* The page may have navigated since the query. */ }
  }
}

export async function refreshYandexAccounts(index, io = tabOperations()) {
  const saved = await chrome.storage.local.get("yandexAccounts");
  const previous = saved.yandexAccounts ?? [];
  const login = previous.find(row => row.index === index)?.login;
  if (index !== undefined && !login) return false;
  await chrome.storage.local.set({ yandexRefreshStatus: "pending" });
  let tab;
  try {
    const pause = async ms => {
      io.check();
      await new Promise(resolve => setTimeout(resolve, ms));
      io.check();
    };
    const inspect = async target => {
      let reason = "profile_page";
      for (let attempt = 0; attempt < 20; attempt++) {
        await pause(350);
        const view = await io.get(tab.id).catch(() => undefined);
        if (!view) {
          if (attempt < 4) continue;
          return { reason:"profile_page" };
        }
        if (/^https:\/\/passport\.yandex\.(ru|com)\//u.test(view.url)) return { accounts: [] };
        if (view.url === accountPage && (view.status === "complete" || attempt >= 4)) {
          return standaloneProfiles(io, tab.id, target);
        }
        if (/^https:\/\/(?:(?:www\.)?(?:ya\.ru|yandex\.ru|yandex\.com)|id\.yandex\.ru)\//u.test(view.url) &&
            (view.status === "complete" || attempt >= 10)) {
          // A new tab may briefly show a browser error document. Wait until it can
          // run a read-only probe before issuing the one allowed switch.
          if (target) {
            const ready = await io.execute({
              target: {tabId:tab.id}, func: () => document.readyState === "complete" && Boolean(document.body),
            }).catch(() => undefined);
            if (!ready?.[0]?.result) continue;
          }
          try {
            const [packet] = await io.execute({
              target: { tabId: tab.id }, func: inspectProfiles, args: target ? [target, false, io.end] : [null],
            });
            if (packet?.result?.widget) return await widgetProfiles(io, tab.id, target);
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
    let profilePage = accountPage;
    tab = await io.create({ url: profilePage, active: true }).catch(() => undefined);
    let result = Number.isInteger(tab?.id) ? await inspect(login) : { reason:"profile_page" };
    // Only the read-only phase can be retried. Never repeat an activation,
    // a challenge or a signed-out response. Do not refresh a user's page.
    if (["profile_page","profile_ui"].includes(result.reason)) {
      const current = Number.isInteger(tab?.id) ? await io.get(tab.id).catch(()=>null) : null;
      if (current?.url === accountPage) {
        const ready = await io.update(tab.id, { url:accountPage }).catch(()=>null);
        if (ready) result = await inspect(login);
      } else if (!current) {
        tab = await io.create({url:accountPage,active:true}).catch(()=>undefined);
        if (Number.isInteger(tab?.id)) result = await inspect(login);
      }
    }
    if (tab?.id && ["profile_page","profile_ui"].includes(result.reason)) {
      profilePage = "https://id.yandex.ru/";
      const updated = await io.update(tab.id, { url:profilePage }).catch(()=>null);
      if (updated) result = await inspect(login);
    }
    if (result?.switching) {
      // Do not cancel a slow Passport redirect by reloading the chooser too soon.
      // Re-read on a new document even when the action was declined.
      for (let i=0; i<20; i++) {
        await pause(350);
        const view = await io.get(tab.id);
        if (view.url !== profilePage && view.status === "complete" &&
            /^https:\/\/(?:ya\.ru|(?:www\.|id\.)?yandex\.ru)\//u.test(view.url)) break;
      }
      await io.update(tab.id, { url:profilePage });
      result = await inspect();
    }
    if (!login && ["profile_page","profile_ui"].includes(result.reason)) {
      const profile = await readOpenProfile(io).catch(() => undefined);
      if (profile?.reason === "blocked" || (profile?.current && profile.accounts?.length >= previous.length)) result = profile;
    }
    await chrome.storage.local.set(resolveProfiles(previous, result, login));
  } catch {
    const profile = !login && await readOpenProfile(io).catch(()=>undefined);
    await chrome.storage.local.set(profile?.current && profile.accounts?.length >= previous.length ?
      resolveProfiles(previous,profile) : { yandexRefreshStatus: "failed", yandexAccount: null });
  } finally {
    await closeTemporary(tab?.id);
  }
  return true;
}
