import { maxGoogleAccount } from "./bridge-contract.mjs";

async function probeAccounts(maxIndex) {
  const accounts = new Map();
  for (let index = 0; index <= maxIndex; index++) {
    try {
      // Reading the account menu must not issue searches or populate history.
      const url = new URL("/", location.origin);
      url.searchParams.set("authuser", String(index));
      const response = await fetch(url, { credentials: "same-origin", redirect:"manual",
        cache:"no-store", signal: AbortSignal.timeout(3500) });
      if (response.type === "opaqueredirect" && accounts.size) break;
      if ([403,429].includes(response.status)) return {status:"blocked"};
      if (!response.ok || new URL(response.url).origin !== location.origin) return {status:"failed"};
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      if (page.querySelector("#captcha-form, form[action*='/sorry/']") ||
          /unusual traffic|подозрительн.+трафик/iu.test(page.body?.textContent ?? "")) return {status:"blocked"};
      const account = Array.from(page.querySelectorAll('a[aria-label], button[aria-label]')).find(el =>
        /^(?:Google Account|Аккаунт Google)\s*:/iu.test(el.getAttribute("aria-label") ?? ""));
      if (!account) {
        const signedOut = page.querySelector('a[href^="https://accounts.google.com/ServiceLogin"], a[href^="https://accounts.google.com/v3/signin"]');
        if (signedOut) break;
        return {status:"failed"};
      }
      const label = account.getAttribute("aria-label");
      const email = label.match(/[\w.+-]+@[\w.-]+\.[a-z]{2,}/iu)?.[0];
      if (!email) return {status:"failed"};
      // Google numbers signed-in users consecutively. Out-of-range positions
      // can point back to the default user instead of showing the login page.
      if (accounts.has(email.toLowerCase())) break;
      const name = label.replace(/^[^:]+:\s*/u, "").replace(email, "").replace(/[()]/gu, "").trim();
      accounts.set(email.toLowerCase(), { index, email, name: name || email });
    } catch {
      return {status:"failed"};
    }
  }
  return [...accounts.values()];
}

export async function scanGoogleAccounts(tabId) {
  const [packet] = await chrome.scripting.executeScript({
    target: { tabId }, func: probeAccounts, args: [maxGoogleAccount],
  });
  return packet?.result ?? {status:"failed"};
}
