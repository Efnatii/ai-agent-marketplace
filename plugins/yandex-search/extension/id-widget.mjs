// Serialized by Chrome. A top-level widget is only actionable on its own
// dedicated page. The embedded fallback must run in a child frame.
export function inspectIDWidget(login, expected, standalone = false, deadline, key) {
  if ((self === top) !== standalone || location.origin !== "https://yandex.ru" || location.pathname !== "/user-id") return;
  if (key && (standalone || location.search || location.hash !== "#" + key || !Number.isFinite(deadline))) return;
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
    // The provider link normally targets the parent. Inside a private reader
    // only the sandboxed child may navigate, never the existing browser page.
    if (key) location.assign(controls.get(login).href);
    else controls.get(login).click();
    return { switching: true };
  }
  return { current, accounts };
}
