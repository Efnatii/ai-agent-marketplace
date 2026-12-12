void (async function runContent(window, document, frameKey) {
  const pending = globalThis.imagegenPendingFrame;
  if (pending && !frameKey) {
    delete globalThis.imagegenPendingFrame;
    if (new URL(pending.address).origin !== window.location.origin) return;
    const frame = document.createElement("iframe");
    frame.id = pending.key;
    frame.tabIndex = -1;
    frame.setAttribute("aria-hidden", "true");
    frame.style.cssText = "position:fixed;left:0;top:0;width:1280px;height:960px;opacity:0;pointer-events:none;z-index:-1";
    const fail = error => chrome.runtime.sendMessage({
      type: "AI_IMAGE_RESULT", frameKey: pending.key, data: { images: [], error },
    }).catch(() => {});
    frame.onload = () => {
      const doc = frame.contentDocument;
      if (!doc) return void fail("canvas_frame_unavailable");
      if (doc.location.pathname.startsWith("/sorry/")) return void fail("google_captcha");
      if (doc.location.pathname !== "/search") return void fail("canvas_frame_redirected");
      void runContent(frame.contentWindow, doc, pending.key).catch(() => fail("canvas_frame_failed"));
    };
    frame.src = pending.address;
    document.body.append(frame);
    setTimeout(() => frame.remove(), Math.max(0, pending.deadlineAt - Date.now()));
    return;
  }
  // The host runs this frame's capture, including after a navigation inside it.
  if (!frameKey && window.frameElement?.id?.startsWith("imagegen-")) return;
  const params = new URLSearchParams(window.location.search);

  async function waitForControl(find, timeout, error) {
    const deadline = Date.now() + timeout;
    do {
      const control = await find();
      if (control) return control;
      await new Promise((resolve) => setTimeout(resolve, 125));
    } while (Date.now() < deadline);
    throw new Error(error);
  }

  const imageLanding = window.location.hash === "#_img";
  const imageTab = Boolean(frameKey) || imageLanding || globalThis.imagegenAssignedTab === true;
  if (imageTab && !frameKey) {
    if (window.top !== window || globalThis.imagegenCaptureRunning) return;
    globalThis.imagegenCaptureRunning = true;
  }
  async function sendImageMessage(message) {
    try {
      return await chrome.runtime.sendMessage(frameKey ? { ...message, frameKey } : message);
    } catch {
      // Reload removes the runtime from older documents.
      return null;
    }
  }
  const claimImageTab = async () => {
    const response = await sendImageMessage({ type: "AI_IMAGE_PROMPT" });
    return response?.received ? response : null;
  };
  const resumedCanvasPage = window.top === window && params.get("udm") === "50" && params.has("mstk");
  let job = null;
  if (imageTab) {
    job = await waitForControl(claimImageTab, 3000, "image_tab_not_found").catch(() => null);
  } else if (resumedCanvasPage && !globalThis.imagegenCaptureRunning) {
    job = await claimImageTab();
    if (job && globalThis.imagegenCaptureRunning) return;
    if (job) globalThis.imagegenCaptureRunning = true;
  }
  if (imageTab && !job) {
    if (!frameKey) globalThis.imagegenCaptureRunning = false;
    return;
  }
  if (job) {
    const menuTrigger = 'button[aria-haspopup="menu"]';
    const menuOption = '[role="menuitemcheckbox"], [role="menuitem"], [role="option"]';
    const menuLabel = /^(Добавьте файлы|Add files)/i;
    const canvasLabel = /^(Холст|Canvas)$/i;
    const activeCanvasLabel = /^(Холст|Canvas)\s*\(/i;

    function isCanvasControlVisible(el) {
      return el.getClientRects().length > 0 && getComputedStyle(el).visibility === "visible";
    }

    function controlLabel(el) {
      return (el.getAttribute("aria-label") || el.textContent).trim();
    }

    function isEnabledControl(el) {
      return !el.matches(":disabled") && !el.closest('[inert], [aria-disabled="true"]');
    }

    function findButton(selector, label) {
      return Array.from(document.querySelectorAll(selector)).find((el) =>
        isCanvasControlVisible(el) && isEnabledControl(el) && label.test(controlLabel(el)));
    }

    function canvasMenuState(menu) {
      const options = [...document.querySelectorAll(menuOption)].filter((el) => canvasLabel.test(controlLabel(el)));
      const visibleOptions = options.filter(isCanvasControlVisible);
      return [
        `expanded=${menu?.getAttribute("aria-expanded") === "true"}`,
        `menus=${document.querySelectorAll('[role="menu"]').length}`,
        `canvas=${options.length}`,
        `visible=${visibleOptions.length}`,
        `enabled=${options.filter(isEnabledControl).length}`,
        `frame=${Boolean(frameKey)}`,
        `document=${document.visibilityState}`,
      ].join(", ");
    }

    function findCanvasOption(menu) {
      const visible = findButton(menuOption, canvasLabel);
      if (visible) return visible;
      if ((!frameKey && document.visibilityState !== "hidden") || menu.getAttribute("aria-expanded") !== "true") return null;

      // Google can mount an unpainted menu outside the aria-controls target.
      // Only accept an unambiguous Canvas command in the expanded popup.
      const controlledId = menu.getAttribute("aria-controls");
      const controlled = controlledId && document.getElementById(controlledId);
      const matches = [...document.querySelectorAll(menuOption)].filter(el => canvasLabel.test(controlLabel(el)));
      const local = controlled ? matches.filter(el => controlled.contains(el)) : [];
      const options = local.length ? local : matches;
      if (options.length !== 1 || !isEnabledControl(options[0])) return null;
      if (!local.length && document.querySelectorAll('[role="menu"]').length !== 1) return null;
      return options[0];
    }

    async function openCanvasMenu(menu) {
      const isOpen = () => menu.getAttribute("aria-expanded") === "true" || findButton(menuOption, canvasLabel);
      if (isOpen()) return;

      // Google attaches a pointerdown handler to its tools button. A plain click
      // can miss that path; only click if the pointer sequence did not open it.
      menu.focus({ preventScroll: true });
      if (typeof PointerEvent === "function" && menu.getAttribute("jsaction")?.includes("pointerdown:")) {
        const pointer = { pointerId: 1, pointerType: "mouse", isPrimary: true, button: 0,
          bubbles: true, cancelable: true, composed: true };
        menu.dispatchEvent(new PointerEvent("pointerdown", { ...pointer, buttons: 1 }));
        menu.dispatchEvent(new PointerEvent("pointerup", { ...pointer, buttons: 0 }));
        await waitForControl(isOpen, 250, "canvas_menu_pending").catch(() => null);
      }
      if (!isOpen()) menu.click();
    }

    async function enableCanvas() {
      const active = () => findButton("button", activeCanvasLabel);
      if (active()) return;

      const menu = await waitForControl(() => findButton(menuTrigger, menuLabel), 12000, "canvas_menu_not_found");
      await openCanvasMenu(menu);
      const item = await waitForControl(
        () => findCanvasOption(menu), 6000, "canvas_option_not_found"
      ).catch((error) => { throw new Error(`${error.message} (${canvasMenuState(menu)})`); });
      if (item.getAttribute("aria-checked") !== "true") item.click();
      await waitForControl(active, 5000, "canvas_not_active").catch((error) => {
        throw new Error(`${error.message} (${canvasMenuState(menu)})`);
      });
    }

    async function submitInCanvas(prompt) {
      await enableCanvas();
      const textbox = await waitForControl(
        () => findFollowUpInput(isCanvasControlVisible), 5000, "canvas_composer_not_found"
      );
      const previousFocus = frameKey && window.parent.document.activeElement;
      textbox.focus({ preventScroll: true });
      if (textbox.tagName === "TEXTAREA") {
        Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(textbox, prompt);
        textbox.dispatchEvent(new Event("input", { bubbles: true }));
      } else {
        document.execCommand("insertText", false, prompt);
      }
      if (previousFocus && window.parent.document.activeElement === window.frameElement) {
        previousFocus.focus({ preventScroll: true });
      }

      const send = await waitForControl(() => findButton(
        "button", /^(Отправить|Send|Submit)(?:\s|[.!]|$)/i
      ), 5000, "canvas_send_not_found");
      const baseline = [...imagegenCanvas.candidates(document).keys()];
      const claim = await sendImageMessage({ type: "AI_IMAGE_SUBMIT", baseline });
      if (claim?.error === "image_already_submitted") {
        const resumed = await claimImageTab();
        if (resumed) return resumed.baseline;
      }
      if (!claim?.received) throw new Error("canvas_submit_unconfirmed");
      send.click();
      void sendImageMessage({ type: "AI_IMAGE_SENT" });
      return baseline;
    }

    let data;
    try {
      const baseline = job.prompt ? await submitInCanvas(job.prompt) : job.baseline;
      data = await imagegenCanvas.waitForImage(document, baseline, job.deadlineAt - 4000, undefined,
        async (url) => {
          const response = await sendImageMessage({ type: "AI_IMAGE_ASSET", url });
          return response?.image ?? null;
        });
    } catch (error) {
      data = { images: [], error: error.message };
    }
    // A redirect starts a fresh watcher on the next document of this frame.
    if (frameKey && (!data || window.document !== document)) return;
    // Keep the result until the bridge acknowledges it.
    while (Date.now() < job.deadlineAt) {
      const result = await sendImageMessage({ type: "AI_IMAGE_RESULT", data });
      if (result?.received || result?.error === "image_tab_not_found") break;
      if (!chrome.runtime?.id) break;
      await new Promise((resolve) => setTimeout(resolve, 350));
    }
    return; // Don't run text extraction
  }

  // The text pipeline still only runs on AI Mode searches.
  if (params.get("udm") !== "50") return;

  // Hash flags set by background.js, read before Google rewrites the URL:
  // _resume reopens an earlier conversation only to ask a follow-up; _oq is
  // the query id of a search run in an offscreen-document iframe and _fq the
  // follow-up to ask there.
  const hashParams = new URLSearchParams(window.location.hash.slice(1));
  const isResumedThread = hashParams.has("_resume");
  const inOffscreenFrame = window.top !== window && hashParams.has("_oq");
  const offscreenKey = inOffscreenFrame ? hashParams.get("_oq") : null;

  const EXTRACTION_MAX_WAIT = 60000;
  const EXTRACTION_POLL_INTERVAL = 500;
  const EXTRACTION_STABILITY_DELAY = 3000;
  const FOLLOW_UP_INPUT_SETTLE_DELAY = 300;
  const RESUME_RENDER_TIMEOUT = 15000;
  const RESUME_STABLE_DELAY = 1000;

  let followUpInProgress = false;

  function findAIOverviewContainer() {
    // Strategy 1: data attributes
    const byAttr =
      document.querySelector('[data-subtree="aimc"]') ||
      document.querySelector('[data-attrid="ai_overview"]');
    if (byAttr) return byAttr;

    // Strategy 2: heading text walk-up
    const headings = document.querySelectorAll("h2, h3, [role='heading']");
    for (const h of headings) {
      if (/ai overview/i.test(h.textContent)) {
        // Walk up to find a content-rich ancestor
        let node = h.parentElement;
        for (let i = 0; i < 5 && node; i++) {
          if (node.querySelectorAll("p, li, span").length >= 3) return node;
          node = node.parentElement;
        }
        // Fallback: return direct parent
        return h.parentElement;
      }
    }

    // Strategy 3: TreeWalker text scan
    const walker = document.createTreeWalker(
      document.body,
      NodeFilter.SHOW_TEXT,
      {
        acceptNode: (n) =>
          /ai overview/i.test(n.textContent)
            ? NodeFilter.FILTER_ACCEPT
            : NodeFilter.FILTER_REJECT,
      }
    );
    const textNode = walker.nextNode();
    if (textNode) {
      let node = textNode.parentElement;
      for (let i = 0; i < 8 && node; i++) {
        if (node.querySelectorAll("p, li, span").length >= 3) return node;
        node = node.parentElement;
      }
    }

    return null;
  }

  function createTurndownService() {
    const td = new TurndownService({
      headingStyle: "atx",
      bulletListMarker: "-",
      codeBlockStyle: "fenced",
    });

    // Custom rule: convert [role="heading"] divs/spans to markdown headings
    td.addRule("roleHeadings", {
      filter: (node) =>
        node.getAttribute && node.getAttribute("role") === "heading",
      replacement: (content) => {
        const text = content.trim();
        if (!text) return "";
        return `\n\n### ${text}\n\n`;
      },
    });

    // Custom rule: skip base64/data images
    td.addRule("skipDataImages", {
      filter: (node) =>
        node.nodeName === "IMG" &&
        (node.getAttribute("src") || "").startsWith("data:"),
      replacement: () => "",
    });

    // Custom rule: clean Google redirect links
    td.addRule("googleLinks", {
      filter: (node) => node.nodeName === "A" && node.getAttribute("href"),
      replacement: (content, node) => {
        let href = node.getAttribute("href") || "";
        // Unwrap Google redirect
        if (href.startsWith("/url?")) {
          try {
            const u = new URL(href, "https://www.google.com");
            href = u.searchParams.get("q") || u.searchParams.get("url") || href;
          } catch {
            // keep as-is
          }
        }
        // Skip internal Google links with no useful href
        if (href.startsWith("/search") || href.startsWith("#")) {
          return content;
        }
        return `[${content}](${href})`;
      },
    });

    return td;
  }

  function extractCitations(container) {
    const links = container.querySelectorAll("a[href]");
    const seen = new Set();
    const citations = [];

    for (const a of links) {
      let href = a.getAttribute("href");
      if (!href) continue;
      // Unwrap Google redirect
      if (href.startsWith("/url?")) {
        try {
          const u = new URL(href, "https://www.google.com");
          href = u.searchParams.get("q") || u.searchParams.get("url") || href;
        } catch {
          continue;
        }
      }
      // Filter out internal/junk links
      if (
        !href ||
        href.startsWith("/") ||
        href.startsWith("#") ||
        href.includes("google.com/search") ||
        href.includes("accounts.google.com") ||
        href.includes("policies.google.com") ||
        href.includes("support.google.com") ||
        href.startsWith("data:") ||
        href.length < 10
      ) {
        continue;
      }
      // Strip Google text fragments for cleaner URLs
      const clean = href.replace(/#:~:text=.*$/, "");
      if (!seen.has(clean)) {
        seen.add(clean);
        citations.push(clean);
      }
    }

    return citations;
  }

  function stripNonContentElements(root) {
    root
      .querySelectorAll(
        'style, script, noscript, template, link[rel="stylesheet"]'
      )
      .forEach((el) => el.remove());
  }

  // Google renders the rating buttons (data-snt) under an answer only once it
  // has finished streaming, in every UI language.
  function isAnswerComplete(mainCol) {
    return Boolean(mainCol?.querySelector("[data-snt]"));
  }

  // Google draws formulas as an aria-hidden SVG of positioned glyphs: a raised
  // glyph (negative translate y) is a superscript, a lowered one a subscript.
  function mathSvgToText(svg) {
    let out = "";
    let level = 0;
    let run = "";
    const flush = () => {
      if (!run) return;
      if (level === 0) out += run;
      else if (level < 0 && /^[∘°]$/.test(run.normalize("NFKC"))) out += "°";
      else out += (level < 0 ? "^" : "_") + (/^[\p{L}\p{N}]+$/u.test(run.normalize("NFKC")) ? run : `(${run})`);
      run = "";
    };
    for (const glyph of svg.querySelectorAll("text")) {
      const shift = /translate\(\s*[-\d.]+\s*,\s*([-\d.]+)/.exec(glyph.getAttribute("transform") || "");
      const y = shift ? parseFloat(shift[1]) : 0;
      const glyphLevel = y < -0.1 ? -1 : y > 0.1 ? 1 : 0;
      if (glyphLevel !== level) {
        flush();
        level = glyphLevel;
      }
      run += glyph.textContent;
    }
    flush();
    return out.normalize("NFKC").replace(/∘(?=[_^(]*[CFK])/g, "°");
  }

  function mathHolderText(holder) {
    const svg = holder.querySelector("svg");
    if (svg && svg.querySelector("text")) return mathSvgToText(svg);
    const math = holder.querySelector("math");
    if (!math) return "";
    const copy = math.cloneNode(true);
    copy.querySelectorAll("annotation, annotation-xml").forEach((el) => el.remove());
    return copy.textContent.normalize("NFKC");
  }

  // The footer of an answer holds the rating buttons, the legal links and the
  // AI disclaimer. Answer text may cite Google's own help pages, so only the
  // rating buttons mark the footer; it is recognised on the live tree, before
  // hidden elements are dropped.
  function isAnswerFooter(el) {
    return Boolean(el.querySelector("[data-snt]"));
  }

  // The answer DOM carries hidden UI text (copy toasts, share dialog, feedback
  // form); computed style is only available on the live tree, so hidden
  // elements and the footer are tagged there and dropped from the clone.
  function cloneVisible(root) {
    // A formula can be split into nested holders; only the innermost ones carry
    // the drawing, outer ones are plain layout.
    const holders = [...root.querySelectorAll("[data-xpm-math-type]")].filter(
      (holder) => !holder.querySelector("[data-xpm-math-type]")
    );
    holders.forEach((holder, i) => holder.setAttribute("data-gas-math", String(i)));
    const mathTexts = holders.map(mathHolderText);

    const hidden = [];
    // Google wraps some names inside a sentence in divs laid out as inline;
    // Turndown treats every div as a block, so they become spans in the clone.
    const inlineDivs = [];
    const visit = (el, parentInline) => {
      if (el.hasAttribute("data-gas-math")) return;
      const style = getComputedStyle(el);
      if (
        style.display === "none" ||
        style.visibility === "hidden" ||
        el.getAttribute("aria-hidden") === "true"
      ) {
        hidden.push(el);
        return;
      }
      const inline =
        style.display.startsWith("inline") || (style.display === "contents" && parentInline);
      if (el.tagName === "DIV" && inline) inlineDivs.push(el);
      for (const child of el.children) visit(child, inline);
    };
    for (const child of root.children) visit(child, false);
    const wrapper =
      root.querySelector('[data-container-id="main-col"]')?.children[0] || root.children[0];
    hidden.push(...[...(wrapper?.children || [])].filter(isAnswerFooter));
    hidden.forEach((el) => el.setAttribute("data-gas-hidden", ""));
    inlineDivs.forEach((el) => el.setAttribute("data-gas-inline", ""));
    const clone = root.cloneNode(true);
    hidden.forEach((el) => el.removeAttribute("data-gas-hidden"));
    inlineDivs.forEach((el) => el.removeAttribute("data-gas-inline"));
    holders.forEach((holder) => holder.removeAttribute("data-gas-math"));
    clone.querySelectorAll("[data-gas-hidden]").forEach((el) => el.remove());
    clone.querySelectorAll("[data-gas-inline]").forEach((div) => {
      const span = document.createElement("span");
      span.append(...div.childNodes);
      div.replaceWith(span);
    });
    // Entity names in the answer are clickable chips (span role=button); keep
    // their text before the UI-button cleanup removes every role=button.
    clone.querySelectorAll('span[role="button"]').forEach((chip) => {
      chip.replaceWith(document.createTextNode(chip.textContent));
    });
    clone.querySelectorAll("[data-gas-math]").forEach((holder) => {
      const replacement = document.createElement("span");
      replacement.textContent = mathTexts[Number(holder.getAttribute("data-gas-math"))];
      holder.replaceWith(replacement);
    });
    return clone;
  }

  // A code block is a header row (language label, then the pre) followed by a
  // row with the copy button and a "use code with caution" caption.
  function convertCodeBlocks(root) {
    for (const pre of root.querySelectorAll("pre")) {
      const header = pre.parentElement?.parentElement;
      const isCodeHeader = header?.children.length === 2;
      const label = isCodeHeader ? [...header.children].find((child) => !child.contains(pre)) : null;
      const language = (label?.textContent || "").trim();
      const code = document.createElement("code");
      if (/^[\w#+.-]{1,20}$/.test(language)) {
        code.className = `language-${language.toLowerCase()}`;
        label.remove();
      }
      code.textContent = pre.textContent;
      pre.replaceChildren(code);
      const caption = isCodeHeader ? header.nextElementSibling : null;
      if (
        caption &&
        caption.querySelector("button") &&
        !caption.querySelector("pre") &&
        caption.textContent.trim().length < 120
      ) {
        caption.remove();
      }
    }
  }

  function echoKey(text) {
    return (text || "").toLowerCase().replace(/\s+/g, " ").replace(/[\s?!.¿¡]+$/u, "").trim();
  }

  // Turns a cloneVisible() copy of an answer into markdown. A heading that only
  // repeats the question is dropped; every other heading is a real section.
  function answerMarkdown(clone, question) {
    stripNonContentElements(clone);
    convertCodeBlocks(clone);
    clone
      .querySelectorAll('[data-dtype], button, [role="button"], svg, [data-subtree="aimba"]')
      .forEach((el) => el.remove());

    // Source card clusters: many links and images among the wrapper's children
    const wrapper =
      clone.querySelector('[data-container-id="main-col"]')?.children[0] || clone.children[0] || clone;
    for (const child of [...wrapper.children]) {
      if (child.querySelectorAll("a").length > 3 && child.querySelectorAll("img").length > 3) {
        child.remove();
      }
    }
    clone.querySelectorAll('img[src^="data:"]').forEach((el) => el.remove());

    const firstHeading = clone.querySelector('h2, h3, [role="heading"]');
    if (firstHeading && question && echoKey(firstHeading.textContent) === echoKey(question)) {
      firstHeading.remove();
    }

    // Adjacent bold runs come out as "**a****b**"
    return createTurndownService().turndown(clone.innerHTML).replace(/\*{4}/g, "").trim();
  }

  function extractContent(container) {
    // Use main-col for markdown (AI response only), fall back to full container
    const mainCol = container.querySelector('[data-container-id="main-col"]');
    const question = new URLSearchParams(window.location.search).get("q") || "";
    const markdown = answerMarkdown(cloneVisible(mainCol || container), question);
    const citations = extractCitations(container);

    return { markdown, citations, complete: isAnswerComplete(mainCol) };
  }

  function hasMeaningfulMarkdown(markdown) {
    const text = markdown
      .replace(/[`*_#[\]()>-]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();

    if (!text) return false;

    const lower = text.toLowerCase();
    if (
      lower === "loading" ||
      lower === "generating" ||
      lower === "searching" ||
      lower === "thinking"
    ) {
      return false;
    }

    const alnumLength = text.replace(/[^\p{L}\p{N}]/gu, "").length;
    return alnumLength >= 7;
  }

  function finalizeExtractionResult(markdown, citations, emptyError) {
    const cleanMarkdown = markdown.trim();
    if (!hasMeaningfulMarkdown(cleanMarkdown) && citations.length === 0) {
      return { markdown: "", citations: [], error: emptyError };
    }
    return { markdown: cleanMarkdown, citations, error: null };
  }

  function extractionSignature(markdown, citations) {
    return `${markdown.trim()}\n---\n${citations.join("\n")}`;
  }

  function sendResult({ complete, ...data }) {
    chrome.runtime.sendMessage({
      type: "AI_OVERVIEW_RESULT",
      data,
      offscreenKey,
      pageUrl: window.location.href,
    });
  }

  function isTerminalExtractionError(error) {
    return Boolean(
      error &&
      !error.startsWith("empty_") &&
      !error.startsWith("no_ai_overview")
    );
  }

  function buildQuotaExhaustedResult(query = "") {
    return {
      markdown: "",
      citations: [],
      error: "quota_exhausted_pro",
      _query: query,
    };
  }

  const QUOTA_EXHAUSTION_PATTERNS = [
    /\byou(?:['`\u2019]ve| have)\s+reached\s+(?:your\s+)?(?:daily\s+)?(?:usage\s+)?limit\b/i,
    /\b(?:daily\s+)?(?:usage\s+)?limit\s+(?:has\s+been\s+)?reached\b/i,
  ];

  function waitForExtraction(
    extractFn,
    onDone,
    fallbackError,
    maxWait = EXTRACTION_MAX_WAIT
  ) {
    let pollTimer = null;
    let maxTimer = null;
    let stableTimer = null;
    let obs = null;
    let finished = false;
    let lastResult = { markdown: "", citations: [], error: fallbackError };
    let lastMeaningfulSignature = null;

    function finish(result) {
      if (finished) return;
      finished = true;
      if (obs) obs.disconnect();
      clearInterval(pollTimer);
       clearTimeout(stableTimer);
      clearTimeout(maxTimer);
      onDone(result);
    }

    function attempt() {
      if (finished) return;
      try {
        const result = extractFn();
        if (!result) return;
        lastResult = result;

        if (isTerminalExtractionError(result.error)) {
          finish(result);
          return;
        }

        if (result.complete && !result.error) {
          finish(result);
          return;
        }

        if (result.markdown.trim() || result.citations.length > 0) {
          const signature = extractionSignature(
            result.markdown,
            result.citations
          );
          if (signature !== lastMeaningfulSignature) {
            lastMeaningfulSignature = signature;
            clearTimeout(stableTimer);
            stableTimer = setTimeout(
              () => finish(result),
              EXTRACTION_STABILITY_DELAY
            );
          }
        } else {
          lastMeaningfulSignature = null;
          clearTimeout(stableTimer);
        }
      } catch (err) {
        finish({
          markdown: "",
          citations: [],
          error: `extraction_error: ${err.message}`,
        });
      }
    }

    obs = new MutationObserver(() => {
      attempt();
    });

    obs.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true,
    });

    pollTimer = setInterval(attempt, EXTRACTION_POLL_INTERVAL);
    maxTimer = setTimeout(() => finish(lastResult), maxWait);
    attempt();
  }

  function detectQuotaExhaustion(container) {
    if (!container) return false;
    const text = container.textContent || "";
    return QUOTA_EXHAUSTION_PATTERNS.some((pattern) => pattern.test(text));
  }

  function tryExtractInitialOverview() {
    const container = findAIOverviewContainer();
    if (!container) {
      if (detectQuotaExhaustion(document.body)) {
        const q = new URLSearchParams(window.location.search).get("q") || "";
        return buildQuotaExhaustedResult(q);
      }
      return null;
    }

    if (detectQuotaExhaustion(container)) {
      const q = new URLSearchParams(window.location.search).get("q") || "";
      return buildQuotaExhaustedResult(q);
    }

    const { markdown, citations, complete } = extractContent(container);
    return {
      ...finalizeExtractionResult(markdown, citations, "empty_ai_overview_extraction"),
      complete,
    };
  }

  function extractFollowUpSnapshot() {
    const allMainCols = document.querySelectorAll(
      '[data-container-id="main-col"]'
    );
    if (allMainCols.length === 0) {
      return { markdown: "", citations: [] };
    }

    const lastMainCol = allMainCols[allMainCols.length - 1];
    const lastAimcContainer =
      lastMainCol.closest('[data-subtree="aimc"]') || findAIOverviewContainer();
    if (!lastAimcContainer) {
      return { markdown: "", citations: [] };
    }

    return extractContent(lastAimcContainer);
  }

  function tryExtractFollowUp(prevMainColCount, prevSignature, query) {
    const allMainCols = document.querySelectorAll(
      '[data-container-id="main-col"]'
    );

    if (allMainCols.length === 0) {
      const container = findAIOverviewContainer() || document.body;
      if (detectQuotaExhaustion(container)) {
        return buildQuotaExhaustedResult(query);
      }
      return null;
    }

    if (allMainCols.length > prevMainColCount) {
      // New main-col appeared — extract only from it
      const newMainCol = allMainCols[allMainCols.length - 1];
      const newAimc =
        newMainCol.closest('[data-subtree="aimc"]') || findAIOverviewContainer();
      if (detectQuotaExhaustion(newAimc || newMainCol)) {
        return buildQuotaExhaustedResult(query);
      }
      const markdown = answerMarkdown(cloneVisible(newMainCol), query);
      const allAimcs = document.querySelectorAll('[data-subtree="aimc"]');
      const lastAimc = allAimcs[allAimcs.length - 1];
      const citations = extractCitations(lastAimc || document.body);
      return {
        ...finalizeExtractionResult(markdown, citations, "empty_follow_up_extraction"),
        complete: isAnswerComplete(newMainCol),
      };
    }

    const currentAimc =
      allMainCols[allMainCols.length - 1]?.closest('[data-subtree="aimc"]') ||
      findAIOverviewContainer();
    if (detectQuotaExhaustion(currentAimc || document.body)) {
      return buildQuotaExhaustedResult(query);
    }

    const { markdown, citations } = extractFollowUpSnapshot();
    if (extractionSignature(markdown, citations) === prevSignature) {
      return null;
    }

    return finalizeExtractionResult(
      markdown,
      citations,
      "empty_follow_up_extraction"
    );
  }

  // --- Initial scrape ---
  if (!isResumedThread) {
    waitForExtraction(
      tryExtractInitialOverview,
      (result) => sendResult(result),
      "no_ai_overview"
    );
  }

  // --- Follow-up query handler ---
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message.type !== "FOLLOW_UP_QUERY") return;

    if (followUpInProgress) {
      sendResponse({ received: false, error: "follow_up_in_progress" });
      // Also send result so background.js can notify server immediately
      chrome.runtime.sendMessage({
        type: "AI_OVERVIEW_RESULT",
        data: { markdown: "", citations: [], error: "follow_up_in_progress" },
      });
      return;
    }

    followUpInProgress = true;
    handleFollowUp(message.query, message.queryId);
    sendResponse({ received: true });
  });

  if (inOffscreenFrame && isResumedThread && hashParams.has("_fq")) {
    followUpInProgress = true;
    handleFollowUp(hashParams.get("_fq"), offscreenKey);
  }

  async function handleFollowUp(query, queryId) {
    try {
      // 1. Find the follow-up input (textarea or contenteditable div)
      if (isResumedThread) {
        await waitForResumedConversation();
      }
      let textbox = findFollowUpInput();

      // If not visible, try clicking an expand/show-more button
      if (!textbox) {
        const buttons = document.querySelectorAll(
          'button, [role="button"], [tabindex="0"]'
        );
        for (const btn of buttons) {
          if (
            /follow.?up|ask.+question|show\s*more|ask\s*a/i.test(
              btn.textContent
            )
          ) {
            btn.click();
            await new Promise((r) => setTimeout(r, 1000));
            textbox = findFollowUpInput();
            break;
          }
        }
      }

      if (!textbox) {
        sendResult({ markdown: "", citations: [], error: "follow_up_textbox_not_found" });
        followUpInProgress = false;
        return;
      }

      // 2. Snapshot current main-col count and latest extracted content so we
      // can tell when Google has actually rendered a new answer.
      // Follow-ups may create a new aimc container (not just a new main-col
      // within the same container), so we search document-wide.
      const prevMainColCount = document.querySelectorAll(
        '[data-container-id="main-col"]'
      ).length;
      const prevSnapshot = extractFollowUpSnapshot();
      const prevSignature = extractionSignature(
        prevSnapshot.markdown,
        prevSnapshot.citations
      );

      // 3. Type query into input
      const usableButtonsBefore = new Set(
        [...followUpButtonScope(textbox).querySelectorAll("button")].filter(isUsableButton)
      );
      textbox.focus();
      if (textbox.tagName === "TEXTAREA" || textbox.tagName === "INPUT") {
        // Native input: set value and fire input event
        const nativeSetter = Object.getOwnPropertyDescriptor(
          window.HTMLTextAreaElement.prototype, "value"
        )?.set || Object.getOwnPropertyDescriptor(
          window.HTMLInputElement.prototype, "value"
        )?.set;
        if (nativeSetter) {
          nativeSetter.call(textbox, query);
        } else {
          textbox.value = query;
        }
        textbox.dispatchEvent(new Event("input", { bubbles: true }));
        textbox.dispatchEvent(new Event("change", { bubbles: true }));
      } else {
        // Contenteditable div
        textbox.innerHTML = "";
        document.execCommand("insertText", false, query);
      }

      // Small delay for UI to react (e.g. show submit button)
      await new Promise((r) => setTimeout(r, FOLLOW_UP_INPUT_SETTLE_DELAY));

      // 4. Submit: find nearby submit button or press Enter
      const submitted = await submitFollowUp(textbox, usableButtonsBefore);
      if (!submitted) {
        sendResult({ markdown: "", citations: [], error: "follow_up_submit_failed" });
        followUpInProgress = false;
        return;
      }

      // 5. Wait until the newly rendered follow-up is actually extractable.
      waitForExtraction(
        () => tryExtractFollowUp(prevMainColCount, prevSignature, query),
        (result) => {
          sendResult(result);
          followUpInProgress = false;
        },
        "no_ai_overview_after_follow_up"
      );
    } catch (err) {
      sendResult({ markdown: "", citations: [], error: `follow_up_error: ${err.message}` });
      followUpInProgress = false;
    }
  }

  async function waitForResumedConversation() {
    const deadline = Date.now() + RESUME_RENDER_TIMEOUT;
    let lastCount = -1;
    let stableSince = 0;
    while (Date.now() < deadline) {
      const count = document.querySelectorAll('[data-container-id="main-col"]').length;
      if (count > 0 && count === lastCount && findFollowUpInput()) {
        if (Date.now() - stableSince >= RESUME_STABLE_DELAY) return;
      } else {
        lastCount = count;
        stableSince = Date.now();
      }
      await new Promise((r) => setTimeout(r, 250));
    }
  }

  function findFollowUpInput(isVisible = isShown) {
    // Strategy 1: textarea with relevant placeholder/label
    const textarea = document.querySelector(
      'textarea[placeholder*="Ask" i], textarea[aria-label*="Ask" i], textarea[placeholder*="follow" i]'
    );
    if (textarea && isVisible(textarea)) return textarea;

    // Strategy 2: contenteditable div with textbox role
    const contentEditable = document.querySelector(
      'div[role="textbox"][contenteditable="true"]'
    );
    if (contentEditable && isVisible(contentEditable))
      return contentEditable;

    // Strategy 3: any visible textarea inside the AI overview area
    const container = findAIOverviewContainer();
    if (container) {
      const ta = container.querySelector("textarea");
      if (ta && isVisible(ta)) return ta;
    }

    // Strategy 4: labels are localized, so fall back to the last visible
    // textarea that is not the regular search box.
    const visible = [...document.querySelectorAll("textarea")].filter(
      (ta) => isVisible(ta) && ta.name !== "q"
    );
    return visible[visible.length - 1] || null;
  }

  // Offscreen-document frames are never laid out (zero viewport, no
  // offsetParent anywhere), so visibility falls back to computed styles there.
  function isShown(el) {
    if (window.innerWidth > 0) return el.offsetParent !== null;
    for (let node = el; node && node !== document.documentElement; node = node.parentElement) {
      const style = getComputedStyle(node);
      if (style.display === "none" || style.visibility === "hidden") return false;
    }
    return true;
  }

  function isUsableButton(btn) {
    return (
      isShown(btn) &&
      !btn.disabled &&
      btn.getAttribute("aria-disabled") !== "true"
    );
  }

  function followUpButtonScope(textbox) {
    let scope = textbox;
    for (let i = 0; i < 4 && scope.parentElement; i++) scope = scope.parentElement;
    return scope;
  }

  async function submitFollowUp(textbox, usableButtonsBefore) {
    // Strategy 0: the send button becomes usable only once there is text,
    // which identifies it without relying on localized labels.
    const appeared = [...followUpButtonScope(textbox).querySelectorAll("button")].filter(
      (btn) => isUsableButton(btn) && !usableButtonsBefore.has(btn)
    );
    if (appeared.length === 1) {
      appeared[0].click();
      return true;
    }

    // Strategy 1: find a Send/Submit button nearby (walk up a few levels)
    let parent = textbox.parentElement;
    for (let i = 0; i < 5 && parent; i++) {
      const sendBtn = parent.querySelector(
        'button[aria-label*="Send" i], button[aria-label*="Submit" i], button[type="submit"]'
      );
      if (sendBtn) {
        sendBtn.click();
        return true;
      }
      parent = parent.parentElement;
    }

    // Strategy 2: find a form and submit it
    const form = textbox.closest("form");
    if (form) {
      const formBtn = form.querySelector("button");
      if (formBtn) {
        formBtn.click();
        return true;
      }
    }

    // Strategy 3: dispatch Enter key
    textbox.dispatchEvent(
      new KeyboardEvent("keydown", {
        key: "Enter",
        code: "Enter",
        keyCode: 13,
        which: 13,
        bubbles: true,
      })
    );
    return true;
  }
})(window, globalThis.document).catch((error) => {
  if (!String(error?.message ?? error).includes("Extension context invalidated")) {
    console.error("Google AI Mode content script failed", error);
  }
});
