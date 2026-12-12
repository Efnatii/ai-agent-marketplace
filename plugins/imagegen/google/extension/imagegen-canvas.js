// Collect the result of the current Canvas request from its dedicated tab.
globalThis.imagegenCanvas = (() => {
  const generatedLabel = /(?:\bai[-\s]+generated(?:\s+image)?\b|\bimage\s+generated\s+by\s+ai\b|(?:сгенерирован\p{L}*|создан\p{L}*)[\s\p{P}]+(?:с помощью\s+)?(?:ии|искусственн\p{L}* интеллект\p{L}*))/iu;
  const imageTypes = /^image\/(?:png|jpe?g|webp|gif|avif)$/i;

  function parseSource(value, base) {
    try {
      const url = new URL(value, base);
      if (url.protocol === "https:" || url.protocol === "blob:") return url;
    } catch {}
    return null;
  }

  function isGeneratedAsset(url) {
    if (url.protocol !== "https:") return false;
    if (isLensImage(url)) return true;
    return /^lh\d+\.googleusercontent\.com$/.test(url.hostname) &&
      /^\/(?:gg(?:-dl|ms)?|rd-gg)\/[^/]/.test(url.pathname);
  }

  function isLensImage(url) {
    return url.origin === "https://lens.usercontent.google.com" && /^\/banana(?:\/|$)/.test(url.pathname);
  }

  function sourceKey(url) {
    if (!isGeneratedAsset(url)) return url.href;
    // A thumbnail and an expanded image can point to the same asset.
    if (isLensImage(url)) return url.href;
    return url.origin + url.pathname.replace(/=[a-z0-9_-]+$/i, "");
  }

  function candidates(doc) {
    const found = new Map();
    const scan = (root) => {
      for (const img of root.querySelectorAll("img")) {
        const labeled = generatedLabel.test(img.getAttribute("alt") || "") ||
          generatedLabel.test(img.getAttribute("aria-label") || "") ||
          generatedLabel.test(img.closest("[aria-label]:not(img)")?.getAttribute("aria-label") || "") ||
          Boolean(img.closest('[id^="opener-aim-img-"]'));
        const sources = [img.currentSrc, img.getAttribute("src"), img.getAttribute("data-src")];
        for (const value of sources) {
          if (!value) continue;
          const url = parseSource(value, img.baseURI);
          if (!url || (!labeled && !isGeneratedAsset(url))) continue;
          if (url.protocol === "blob:" && url.origin !== img.ownerDocument.location.origin) continue;
          const key = sourceKey(url);
          const candidate = { key, url: url.href, loaded: img.naturalWidth >= 64 && img.naturalHeight >= 64 };
          if (!found.has(key) || (candidate.loaded && !found.get(key).loaded)) found.set(key, candidate);
        }
      }
      for (const frame of root.querySelectorAll("iframe")) {
        try {
          if (frame.contentDocument) scan(frame.contentDocument);
        } catch {
          // Cross-origin frames cannot be inspected by the page.
        }
      }
    };
    scan(doc);
    return found;
  }

  async function fetchImage(candidate, deadline) {
    const signal = AbortSignal.timeout(Math.max(1, Math.min(8000, deadline - Date.now())));
    const response = await fetch(candidate.url, { credentials: "same-origin", signal });
    if (!response.ok) return null;
    const blob = await response.blob();
    if (!blob.size || !imageTypes.test(blob.type)) return null;
    const bitmap = await createImageBitmap(blob);
    try {
      if (bitmap.width < 64 || bitmap.height < 64) return null;
    } finally {
      bitmap.close();
    }
    return new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = reader.onabort = () => resolve(null);
      reader.readAsDataURL(blob);
    });
  }

  function waitForImageChange(doc, delay) {
    if (typeof MutationObserver !== "function" || !doc.documentElement) {
      return new Promise((resolve) => setTimeout(resolve, delay));
    }
    return new Promise((resolve) => {
      const finish = () => {
        observer.disconnect();
        clearTimeout(timer);
        resolve();
      };
      const observer = new MutationObserver(finish);
      observer.observe(doc.documentElement, {
        subtree: true, childList: true, attributes: true,
        attributeFilter: ["src", "srcset", "data-src", "alt", "aria-label"],
      });
      const timer = setTimeout(finish, delay);
    });
  }

  async function waitForImage(doc, baseline, deadline, readImage = fetchImage, readLensImage) {
    const known = new Set(baseline);
    const attempted = new Map();
    let sawCandidate = false;
    while (Date.now() < deadline) {
      if (doc.defaultView === null || (doc.defaultView && doc.defaultView.document !== doc)) return null;
      const images = [...candidates(doc).values()].filter((item) => !known.has(item.key));
      sawCandidate ||= images.length > 0;
      images.sort((a, b) => Number(b.loaded) - Number(a.loaded));
      for (const candidate of images) {
        const now = Date.now();
        if (now >= deadline) break;
        if (now - (attempted.get(candidate.url) ?? -Infinity) < 1500) continue;
        attempted.set(candidate.url, now);
        let image = null;
        try { image = await readImage(candidate, deadline); } catch {}
        if (!image && readLensImage && isLensImage(new URL(candidate.url)) && Date.now() < deadline) {
          // The extension can read the original Google asset if page fetch fails.
          try { image = await readLensImage(candidate.url); } catch {}
        }
        if (image) return { images: [image], error: null };
      }
      const delay = Math.min(350, deadline - Date.now());
      if (delay > 0) await waitForImageChange(doc, delay);
    }
    return { images: [], error: sawCandidate ? "canvas_image_fetch_failed" : "canvas_image_not_found" };
  }

  return { candidates, waitForImage };
})();
