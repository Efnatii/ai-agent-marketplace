import { defaultPort, localEndpoint } from "./bridge-contract.mjs";

const el = id => document.getElementById(id);
const enabled = el("enabled");
const refresh = el("refresh");
const notice = el("notice");
const accountList = el("accounts");
const form = el("preferences");
const settings = el("settings");
const providers = { google: "Google", yandex: "Яндекс" };
const hints = {
  auto: "Обычный поиск идёт без вкладки. Ответы ИИ, чаты, Карты Google, Покупки и Lens открываются на экране.",
  visible: "Страница откроется в активной вкладке. После получения ответа мост закроет её.",
  hidden: "Новых вкладок не будет. Если ответ ИИ не загрузился, откройте страницу сервиса в этом профиле.",
  direct: "Плагин запросит публичную страницу без моста и входа. Для AI Mode, Gemini и Алисы нужен мост.",
};
let provider = "google";
let connectionId = 0;
let renderId = 0;

function create(tag, className, value) {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = value ?? "";
  return node;
}

function details(account) {
  const name = account.name || account.email || account.login;
  return { name, email: account.email || account.login || "", initial: Array.from(name)[0].toUpperCase() };
}

function showMessage(message, error = false) {
  notice.dataset.error = String(error);
  notice.textContent = message;
}

async function renderAccounts() {
  const id = ++renderId;
  const keys = ["Accounts", "Account", "RefreshStatus"].map(key => provider + key);
  const state = await chrome.storage.local.get(keys);
  if (id !== renderId) return;
  const accounts = state[keys[0]] ?? [];
  const status = state[keys[2]];
  const stale = ["blocked","failed","profile_ui","profile_page"].includes(status);
  const selected = !stale && accounts.find(account => account.index === state[keys[1]]);
  const focused = accountList.contains(document.activeElement) ? document.activeElement.dataset.index : null;
  for (const button of document.querySelectorAll("[data-provider]")) {
    button.setAttribute("aria-pressed", String(button.dataset.provider === provider));
  }
  el("accounts-title").textContent = "Аккаунты " + (provider === "google" ? "Google" : "Яндекса");
  el("account-count").textContent = String(accounts.length);
  el("summary").hidden = !selected;
  if (selected) {
    const { initial, name, email } = details(selected);
    el("selected-avatar").textContent = initial;
    el("selected-name").textContent = name;
    el("selected-email").textContent = email === name ? "" : email;
    el("selected-slot").textContent = "#" + selected.index;
    el("summary").title = name + " · " + email;
  }
  el("login").textContent = provider === "google" ? "Войти в другой аккаунт Google" : "Открыть Яндекс ID";
  refresh.disabled = status === "pending";
  refresh.setAttribute("aria-busy", String(refresh.disabled));
  refresh.title = "Обновить аккаунты " + providers[provider];
  refresh.setAttribute("aria-label", refresh.title);
  const messages = {
    pending: "Проверяю аккаунты…",
    empty: "Войдите в аккаунт и обновите список.",
    failed: provider === "google" ? "Не удалось обновить список. Откройте Google в этом браузере и нажмите «Обновить»." :
      "Не удалось обновить список. Проверьте вход в Яндекс ID и повторите попытку.",
    blocked: provider === "google" ? "Пройдите проверку на странице Google и нажмите «Обновить»." :
      "Яндекс просит пройти проверку. Откройте ya.ru и обновите список после проверки.",
    profile_page: "Откройте Яндекс ID в этом профиле и обновите список. В скрытом режиме мост не открывает вкладку сам.",
    profile_ui: "Откройте Яндекс ID и обновите аккаунты. Если это не поможет, выберите активную вкладку в настройках.",
    switch_required: "Смените профиль в Яндекс ID и обновите список.",
  };
  showMessage((stale && accounts.length ? "Показан сохранённый список. " : "") +
    (messages[status] ?? (accounts.length ? "" : "Чтобы найти аккаунты, нажмите кнопку обновления.")),
    ["failed", "profile_page", "profile_ui", "blocked"].includes(status));
  accountList.replaceChildren(...accounts.map(account => {
    const row = create("button", "account-button");
    const { initial, name, email } = details(account);
    const active = selected === account;
    row.type = "button";
    row.disabled = status === "pending" || stale;
    row.title = name + " · " + email;
    row.dataset.index = String(account.index);
    row.setAttribute("aria-pressed", String(active));
    row.setAttribute("aria-label", name + ", аккаунт №" + account.index +
      (active ? ", выбран" : provider === "yandex" ? ", выбрать в Яндекс ID" : ", выбрать"));
    const copy = create("span", "grow");
    copy.append(create("strong", "", name), create("span", "secondary", email === name ? "" : email));
    row.append(create("span", "avatar", initial), copy, create("span", "slot", active ? "✓" : "#" + account.index));
    row.addEventListener("click", async () => {
      if (active) return;
      if (provider === "google") await chrome.storage.local.set({ googleAccount: account.index });
      else await request("select-yandex-account", account.index);
    });
    return row;
  }));
  if (focused !== null) accountList.querySelector('[data-index="' + focused + '"]')?.focus();
}

async function health(endpoint) {
  const response = await fetch(endpoint + "/extension/health", {
    method: "POST", signal: AbortSignal.timeout(1600), redirect: "error",
  });
  const result = await response.json();
  if (!response.ok || result.protocol !== 1 || typeof result.extension_connected !== "boolean" ||
      String(result.port) !== new URL(endpoint).port) throw new Error("bridge");
  return result;
}

function bounded(send, ms) {
  let timer;
  return Promise.race([
    Promise.resolve().then(send).catch(() => undefined),
    new Promise(resolve => { timer = setTimeout(resolve, ms); }),
  ]).finally(() => clearTimeout(timer));
}

async function workerMessage(message) {
  const channel = new BroadcastChannel("search-popup-" + chrome.runtime.getManifest().version);
  const requestId = crypto.randomUUID();
  try {
    const response = new Promise(resolve => {
      channel.onmessage = event => {
        if (event.origin === location.origin && event.data?.requestId === requestId && event.data.reply) resolve(event.data.reply);
      };
    });
    channel.postMessage({ requestId, message });
    return await bounded(() => response, 900);
  } finally {
    channel.close();
  }
}

// Probe with a read-only request. Never resend a command on a second channel.
async function readerConnection() {
  const ping = { type: "profile-reader-version" };
  const send = message => chrome.runtime.sendMessage(message);
  const reader = await bounded(() => send(ping), 700);
  if (reader?.readerVersion) return { reader, send };
  return { reader: await bounded(() => workerMessage(ping), 1050), send: workerMessage };
}

async function renderConnection() {
  const id = ++connectionId;
  const saved = await chrome.storage.local.get(["enabled", "endpoint", "visibility"]);
  if (id !== connectionId) return;
  enabled.checked = saved.enabled !== false;
  const choice = Array.from(el("visibility").options).find(option => option.value === (saved.visibility ?? "auto"));
  el("mode-label").textContent = choice?.textContent.split(" · ")[0] ?? "";
  let state = "off";
  let label = "Приём запросов выключен";
  if (enabled.checked) {
    try {
      const result = await health(localEndpoint(saved.endpoint));
      state = result.status;
      label = ({ ready: "Подключено к Codex", multiple_extensions: "Активно несколько профилей",
        extension_disconnected: "Ожидаю подключения" })[state] ?? "Проверьте адрес моста";
    } catch {
      state = "disconnected";
      label = "Мост недоступен. Проверьте настройки";
    }
  }
  const version = chrome.runtime.getManifest().version;
  const { reader } = await readerConnection();
  if (id !== connectionId) return;
  if (reader?.readerVersion !== version) {
    state = "disconnected";
    label = "Перезагрузите расширение";
  }
  el("version").title = "Меню " + version + " · Модуль Яндекс ID " + (reader?.readerVersion ?? "не ответил");
  el("dot").dataset.state = state;
  if (el("connection-text").textContent !== label) el("connection-text").textContent = label;
}

async function request(type, index) {
  const current = provider;
  try {
    const { reader, send } = await readerConnection();
    if (provider !== current) return;
    if (reader?.readerVersion !== chrome.runtime.getManifest().version) {
      showMessage("Перезагрузите расширение в списке расширений браузера.", true);
      return;
    }
    const reply = await bounded(() => send({ type, index }), 1800);
    if (provider !== current) return;
    if (!reply) showMessage("Нет подтверждения. Сверьте выбранный аккаунт перед повтором.", true);
    else if (!reply.accepted) showMessage("Дождитесь окончания текущего запроса.");
  } catch {
    if (provider === current) showMessage("Расширение недоступно. Откройте меню заново.", true);
  }
}

function describeVisibility() {
  el("visibility-description").textContent = hints[el("visibility").value];
}

async function preferences(open) {
  if (open) {
    const state = await chrome.storage.local.get(["endpoint", "visibility"]);
    el("endpoint").value = state.endpoint ?? "http://127.0.0.1:" + defaultPort;
    el("visibility").value = state.visibility ?? "auto";
    describeVisibility();
    el("settings-status").textContent = "";
  }
  form.hidden = !open;
  el("profiles").hidden = open;
  refresh.hidden = open;
  settings.setAttribute("aria-expanded", String(open));
  (open ? el("endpoint") : settings).focus();
}

for (const button of document.querySelectorAll("[data-provider]")) {
  button.addEventListener("click", async () => {
    provider = button.dataset.provider;
    await chrome.storage.local.set({ popupProvider: provider });
    await renderAccounts();
  });
}
el("login").addEventListener("click", () => chrome.tabs.create({ active: true,
  url: provider === "google" ? "https://accounts.google.com/AddSession" : "https://id.yandex.ru/" }));
refresh.addEventListener("click", () => request("refresh-" + provider + "-accounts"));
enabled.addEventListener("change", async () => {
  await chrome.storage.local.set({ enabled: enabled.checked });
  await renderConnection();
});
settings.addEventListener("click", () => preferences(form.hidden));
el("cancel").addEventListener("click", () => preferences(false));
el("visibility").addEventListener("change", describeVisibility);
form.addEventListener("submit", async event => {
  event.preventDefault();
  const endpoint = localEndpoint(el("endpoint").value.trim());
  const status = el("settings-status");
  if (!endpoint) {
    status.textContent = "Укажите адрес вида http://127.0.0.1:15552 с портом от 1024 до 65535.";
    el("endpoint").focus();
    return;
  }
  const saved = await chrome.storage.local.get("endpoint");
  if (endpoint !== localEndpoint(saved.endpoint)) {
    try { await health(endpoint); }
    catch {
      status.textContent = "Мост по этому адресу не ответил. Сохранён прежний адрес.";
      return;
    }
  }
  if (form.hidden) return;
  await chrome.storage.local.set({ endpoint, visibility: el("visibility").value });
  await preferences(false);
  await renderConnection();
});
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && Object.keys(changes).some(key => key.startsWith(provider))) void renderAccounts();
});
if ((await chrome.storage.local.get("popupProvider")).popupProvider === "yandex") provider = "yandex";
el("version").textContent = chrome.runtime.getManifest().version;
await Promise.all([renderAccounts(), renderConnection()]);
setInterval(renderConnection, 2200);
