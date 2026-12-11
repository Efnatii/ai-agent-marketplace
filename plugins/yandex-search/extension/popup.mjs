import { defaultPort } from "./bridge-contract.mjs";

const element = id => document.getElementById(id);
const enabled = element("enabled");
const refresh = element("refresh");
const notice = element("notice");
const accountList = element("accounts");
const initials = name => Array.from(name.trim())[0]?.toUpperCase() ?? "G";
const messages = {
  pending: "Проверяю аккаунты текущего профиля…",
  empty: "Аккаунты не обнаружены. Проверьте вход в Google и обновите список.",
  failed: "Список не обновился. Попробуйте ещё раз.",
};

function create(tag, className, value) {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = value ?? "";
  return node;
}

async function renderAccounts() {
  const { googleAccounts = [], googleAccount, googleRefreshStatus } =
    await chrome.storage.local.get(["googleAccounts", "googleAccount", "googleRefreshStatus"]);
  const selected = googleAccounts.find(account => account.index === googleAccount);
  element("selected-avatar").textContent = selected ? initials(selected.name) : "G";
  element("selected-name").textContent = selected?.name ?? "Аккаунт по умолчанию";
  element("selected-email").textContent = selected?.email ?? "";
  element("account-count").textContent = String(googleAccounts.length);
  refresh.disabled = googleRefreshStatus === "pending";
  notice.textContent = messages[googleRefreshStatus] ?? (googleAccounts.length ? "" : "Нажмите ↻ для поиска аккаунтов.");
  accountList.replaceChildren(...googleAccounts.map(account => {
    const row = create("button", "account-button");
    const active = account.index === googleAccount;
    row.type = "button";
    row.setAttribute("aria-pressed", String(active));
    const copy = create("span", "account-copy");
    copy.append(create("strong", "", account.name), create("span", "secondary", account.email));
    copy.lastElementChild.style.display = "block";
    row.append(create("span", "avatar", initials(account.name)), copy,
      create("span", "slot", active ? "Выбран" : `#${account.index}`));
    row.addEventListener("click", () => chrome.storage.local.set({ googleAccount: account.index }));
    return row;
  }));
}

async function renderConnection() {
  const { enabled: saved } = await chrome.storage.local.get("enabled");
  enabled.checked = saved !== false;
  let state = "off";
  let label = "Приём запросов выключен";
  if (enabled.checked) {
    state = "disconnected";
    label = "Локальный мост недоступен";
    try {
      const response = await fetch(`http://127.0.0.1:${defaultPort}/health`, { signal: AbortSignal.timeout(1500) });
      const { status } = await response.json();
      state = status;
      label = ({ ready: "Подключено к Codex", multiple_extensions: "Активно несколько профилей",
        extension_disconnected: "Ожидаю подключения" })[status] ?? label;
    } catch {}
  }
  element("dot").dataset.state = state;
  element("connection-text").textContent = label;
}

refresh.addEventListener("click", async () => {
  try {
    const reply = await chrome.runtime.sendMessage({ type: "refresh-google-accounts" });
    if (!reply?.accepted) notice.textContent = "Дождитесь окончания поискового запроса.";
  } catch {
    notice.textContent = messages.failed;
  }
});
enabled.addEventListener("change", async () => {
  await chrome.storage.local.set({ enabled: enabled.checked });
  await renderConnection();
});
chrome.storage.onChanged.addListener(changes => {
  if (changes.googleAccounts || changes.googleAccount || changes.googleRefreshStatus) void renderAccounts();
});
element("version").textContent = chrome.runtime.getManifest().version;
await Promise.all([renderAccounts(), renderConnection()]);
setInterval(renderConnection, 1800);
