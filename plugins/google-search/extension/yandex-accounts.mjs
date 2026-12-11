// Runs only in the temporary Yandex window opened by an explicit account action.
async function inspectProfiles(login) {
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const shown = node => node?.getClientRects().length > 0;
  const byLogin = new Map();
  function profile(element) {
    if (!element) return;
    const label = element.getAttribute("aria-label") || element.title || element.innerText || "";
    const email = label.match(/[\w.+-]+@[\w.-]+\.[a-z]{2,}/iu)?.[0];
    const handle = element.dataset.login || element.getAttribute("data-user-login") ||
      email?.split("@")[0] || label.match(/(?:Яндекс ID|Аккаунт|Профиль|пользователь)[:\s]+([a-z0-9._-]+)/iu)?.[1];
    if (!handle || !/^[a-z0-9._-]{1,80}$/iu.test(handle)) return;
    const name = element.querySelector("[class*='Name'], [class*='name']")?.innerText?.trim() || handle;
    return { login: handle.toLowerCase(), name: name.slice(0, 100), email: email || "" };
  }
  let avatar;
  for (let attempt = 0; attempt < 12; attempt++) {
    if (document.querySelector("#captcha-form, form[action*='/captcha'], [class*='CaptchaCheckbox']")) {
      return { reason: "blocked" };
    }
    avatar = Array.from(document.querySelectorAll(
      "header [data-login], .legouser__current-account, .headline__personal-menu, .headline__personal-avatar, " +
      "[class*='UserPic'] a, [class*='UserPic'] button, a[aria-label*='Яндекс ID'], " +
      "button[aria-label*='Яндекс ID'], [data-testid='user-pic'], .user-pic"
    )).find(shown);
    if (avatar) break;
    await wait(200);
  }
  if (/вход не выполнен|not signed in/iu.test(avatar?.getAttribute("aria-label") ?? "") ||
      [...document.querySelectorAll(".headline__personal-enter, a[href*='passport.yandex'][href*='auth']")].some(shown) && !profile(avatar)) {
    return { accounts: [] };
  }
  if (!avatar) return { reason: "profile_ui" };
  const primary = profile(avatar);
  if (primary) byLogin.set(primary.login, primary);
  const link = avatar.closest("a[href]");
  if (!link || link.getAttribute("href")?.startsWith("#") || link.matches("[aria-haspopup=true], [aria-haspopup=menu]")) {
    avatar.click();
    await wait(850);
  }
  const entries = Array.from(document.querySelectorAll(
    "[role=menu] [data-login], [role=dialog] [data-login], [class*='AccountSwitcher'] [data-login], " +
    ".legouser__account, .legouser__current-account, [class*='UserAccount'], [data-testid*='account-item'], " +
    "[class*='AccountSwitcher'] [data-user-login], [class*='UserMenu'] [data-login], [role=menuitem][data-login]"
  )).filter(shown);
  let current = primary?.login;
  for (const entry of entries) {
    const item = profile(entry);
    if (!item) continue;
    byLogin.set(item.login, item);
    if (entry.matches("[aria-current=true], [aria-checked=true], .legouser__current-account, [data-current=true]")) {
      current = item.login;
    }
  }
  if (login && current !== login) {
    const target = entries.find(entry => profile(entry)?.login === login);
    const control = target?.closest("button, a, [role=menuitem]") ?? target?.querySelector("button, a");
    if (control) {
      control.click();
      return { switching: true };
    }
  }
  return byLogin.size ? { accounts: [...byLogin.values()], current } : { reason: "profile_ui" };
}

export async function refreshYandexAccounts(index) {
  const saved = await chrome.storage.local.get("yandexAccounts");
  const previous = saved.yandexAccounts ?? [];
  const login = previous.find(row => row.index === index)?.login;
  if (index !== undefined && !login) return;
  await chrome.storage.local.set({ yandexRefreshStatus: "pending" });
  let tab;
  try {
    tab = await chrome.tabs.create({ url: "https://ya.ru/", active: true });
    const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
    const inspect = async target => {
      let reason = "profile_page";
      for (let attempt = 0; attempt < 33; attempt++) {
        const view = await chrome.tabs.get(tab.id);
        if (/^https:\/\/passport\.yandex\.(ru|com)\//u.test(view.url)) return { accounts: [] };
        if (/^https:\/\/(?:www\.)?(?:ya\.ru|yandex\.ru|yandex\.com)\//u.test(view.url) &&
            (view.status === "complete" || attempt >= 10)) {
          reason = "profile_ui";
          try {
            const [packet] = await chrome.scripting.executeScript({
              target: { tabId: tab.id }, func: inspectProfiles, args: [target ?? null],
            });
            if (packet?.result) return packet.result;
          } catch {
            // A navigation can destroy the script context during a switch. Never click twice.
            if (target) return { switching: true };
          }
          if (attempt > 14) break;
        }
        await pause(350);
      }
      return { reason };
    };
    let result = await inspect(login);
    if (result.switching) {
      await pause(1300);
      await chrome.tabs.update(tab.id, { url: "https://ya.ru/" });
      await pause(500);
      result = await inspect();
    }
    if (result.reason) {
      await chrome.storage.local.set({ yandexRefreshStatus: result.reason, yandexAccount: null });
      return;
    }
    const used = new Set(previous.filter(row => result.accounts.some(item => item.login === row.login)).map(row => row.index));
    const yandexAccounts = [];
    for (const item of result.accounts) {
      const known = previous.find(row => row.login === item.login);
      const slot = known?.index ?? Array.from({ length: 10 }, (_, n) => n).find(n => !used.has(n));
      if (slot === undefined) continue;
      used.add(slot);
      yandexAccounts.push({ ...item, index: slot });
    }
    const selected = yandexAccounts.find(row => row.login === result.current);
    const status = !yandexAccounts.length ? "empty" :
      !selected || (login && selected.login !== login) ? "switch_required" : "ok";
    await chrome.storage.local.set({ yandexAccounts, yandexAccount: selected?.index ?? null,
      yandexRefreshStatus: status });
  } catch {
    await chrome.storage.local.set({ yandexRefreshStatus: "failed", yandexAccount: null });
  } finally {
    if (tab) await chrome.tabs.remove(tab.id).catch(() => {});
  }
}
