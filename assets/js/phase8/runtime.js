(function (root) {
  "use strict";

  function entryBase() {
    const configured = globalThis.document?.documentElement?.dataset?.statsBase;
    const base = configured || "../../../";
    if (!/^(?:\.\/|\.\.\/)+$/.test(base)) {
      throw new Error(`Unsupported public data base path: ${base}`);
    }
    return base.endsWith("/") ? base : `${base}/`;
  }

  function publicPath(path) {
    if (
      typeof path !== "string"
      || (
        !path.startsWith("stats/")
        && path !== "assets/card-cache/v1/manifest.json"
        && path !== "assets/card-localization/cards.json"
      )
      || path.split("/").includes("..")
    ) {
      throw new Error(`Unsupported public data path: ${path}`);
    }
    return `${entryBase()}${path}`;
  }

  function dirname(path) {
    return path.split("/").slice(0, -1).join("/");
  }

  function joinPath(base, child) {
    if (child.startsWith("stats/")) return child;
    return `${base.replace(/\/$/, "")}/${child.replace(/^\//, "")}`;
  }

  class ResourceError extends Error {
    constructor(code, path, details = {}) {
      super(`${code}: ${path}`);
      this.name = "ResourceError";
      this.code = code;
      this.path = path;
      Object.assign(this, details);
    }
  }

  function fingerprint(text) {
    let hash = 2166136261;
    for (let index = 0; index < text.length; index += 1) {
      hash ^= text.charCodeAt(index);
      hash = Math.imul(hash, 16777619);
    }
    return `${text.length}:${(hash >>> 0).toString(16)}`;
  }

  function createJsonClient(scope, admit, options = {}) {
    const successful = new Map();
    const foregroundRequests = new Map();
    const refreshRequests = new Map();
    const retained = new Map();
    const maxEntries = options.maxEntries ?? 24;
    const maxBytes = options.maxBytes ?? 16 * 1024 * 1024;
    const foregroundTimeoutMs = options.foregroundTimeoutMs ?? 30_000;
    const refreshTimeoutMs = options.refreshTimeoutMs ?? 15_000;
    let successfulBytes = 0;

    function assertAdmitted(path) {
      if (!admit(path)) {
        throw new Error(`${scope} does not admit public path: ${path}`);
      }
    }

    function touch(path) {
      const entry = successful.get(path);
      if (!entry) return null;
      successful.delete(path);
      successful.set(path, entry);
      return entry;
    }

    function evict() {
      while (
        successful.size > 1
        && (successful.size > maxEntries || successfulBytes > maxBytes)
      ) {
        const oldestPath = [...successful.keys()].find(path => !retained.has(path));
        if (oldestPath === undefined) break;
        const oldest = successful.get(oldestPath);
        successful.delete(oldestPath);
        successfulBytes -= oldest.bytes;
      }
    }

    function commitEntries(entries) {
      entries.forEach(entry => {
        const previous = successful.get(entry.path);
        if (previous) successfulBytes -= previous.bytes;
        successful.delete(entry.path);
        successful.set(entry.path, entry);
        successfulBytes += entry.bytes;
      });
      evict();
    }

    async function requestEntry(path, { refresh = false, timeoutMs } = {}) {
      assertAdmitted(path);
      const controller = new AbortController();
      const limit = timeoutMs ?? (refresh ? refreshTimeoutMs : foregroundTimeoutMs);
      const timer = setTimeout(() => controller.abort(), limit);
      try {
        const response = await fetch(publicPath(path), {
          cache: refresh ? "no-cache" : "default",
          signal: controller.signal,
        });
        if (!response.ok) {
          throw new ResourceError("http", path, { status: response.status });
        }
        const text = await response.text();
        let value;
        try {
          value = JSON.parse(text);
        } catch (error) {
          throw new ResourceError("invalid", path, { cause: error });
        }
        return {
          bytes: new TextEncoder().encode(text).byteLength,
          fingerprint: fingerprint(text),
          loadedAt: Date.now(),
          path,
          value,
        };
      } catch (error) {
        if (error instanceof ResourceError) throw error;
        if (controller.signal.aborted) {
          throw new ResourceError("timeout", path, { cause: error });
        }
        throw new ResourceError("network", path, { cause: error });
      } finally {
        clearTimeout(timer);
      }
    }

    function sharedRequest(path, refresh) {
      const requests = refresh ? refreshRequests : foregroundRequests;
      if (!requests.has(path)) {
        const request = requestEntry(path, { refresh })
          .finally(() => requests.delete(path));
        requests.set(path, request);
      }
      return requests.get(path);
    }

    async function fetchJson(path) {
      assertAdmitted(path);
      const cached = touch(path);
      if (cached) return cached.value;
      const entry = await sharedRequest(path, false);
      commitEntries([entry]);
      return entry.value;
    }

    async function stage(paths) {
      const uniquePaths = [...new Set(paths)];
      uniquePaths.forEach(assertAdmitted);
      const entries = await Promise.all(
        uniquePaths.map(path => sharedRequest(path, true))
      );
      const changed = entries.some(entry => (
        successful.get(entry.path)?.fingerprint !== entry.fingerprint
      ));
      const values = Object.freeze(Object.fromEntries(
        entries.map(entry => [entry.path, entry.value])
      ));
      let committed = false;
      return Object.freeze({
        changed,
        get(path) {
          return values[path];
        },
        paths: Object.freeze([...uniquePaths]),
        values,
        commit() {
          if (committed) return;
          committed = true;
          commitEntries(entries);
        },
      });
    }

    return Object.freeze({
      retain(paths) {
        const unique = [...new Set(paths)];
        unique.forEach(assertAdmitted);
        unique.forEach(path => retained.set(path, (retained.get(path) || 0) + 1));
        let released = false;
        return () => {
          if (released) return;
          released = true;
          unique.forEach(path => {
            const count = retained.get(path) - 1;
            if (count) retained.set(path, count);
            else retained.delete(path);
          });
          evict();
        };
      },
      clear() {
        successful.clear();
        foregroundRequests.clear();
        refreshRequests.clear();
        successfulBytes = 0;
      },
      fetchJson,
      invalidate(path) {
        const entry = successful.get(path);
        if (!entry) return;
        successful.delete(path);
        successfulBytes -= entry.bytes;
      },
      snapshot() {
        return Object.freeze({
          inFlight: foregroundRequests.size + refreshRequests.size,
          successBytes: successfulBytes,
          successPaths: Object.freeze([...successful.keys()]),
          retainedPaths: Object.freeze([...retained.keys()]),
        });
      },
      scope,
      stage,
    });
  }

  const catalog = createJsonClient(
    "catalog",
    path => path === "stats/catalog.json",
    { maxBytes: 1024 * 1024, maxEntries: 1 }
  );

  root.P8Runtime = Object.freeze({
    catalog,
    createJsonClient,
    dirname,
    joinPath,
    publicPath,
    ResourceError,
  });
})(globalThis);

// Optional P0 only. No SDK, profiles, cookies or interaction records.
;(() => {
  "use strict";
  const enabled = true;
  const projectToken = "phc_zMSamc2XLgeAz9WkmQ6DvJyhAmCawqjcMkNwjxzo28Zn";
  const release = "2026-12-30T08:05:00.000Z"; // approved UTC ISO instant, also used in the private report
  const origin = "https://jacelber.github.io";
  const endpoint = "https://eu.i.posthog.com/i/v0/e/";
  if (!enabled || !/^phc_[A-Za-z0-9_-]+$/.test(projectToken) ||
      !(Date.parse(release) <= Date.now())) return;
  try {
    const paths = new Map([
      ["/mtgo-data/", "mtgo"], ["/mtgo-data/index.html", "mtgo"],
      ["/mtgo-data/melee/", "tabletop"], ["/mtgo-data/melee/index.html", "tabletop"]
    ]);
    if (location.origin !== origin || window !== window.top || window.mtgoTraffic ||
        paths.get(location.pathname) !== document.documentElement.dataset.surface ||
        !paths.has(location.pathname) || navigator.webdriver) return;
    // Explicitly exclude the reviewer tab across document changes.
    const skip = new URLSearchParams(location.search).has("t1_exclude");
    try {
      if (skip) sessionStorage.setItem("mtgo-data.exclude", "1");
      if (sessionStorage.getItem("mtgo-data.exclude") === "1") return;
    } catch { if (skip) return; }

    const pref = "mtgo-data.analytics.v1";
    const key = "mtgo-data.t1.production";
    const ttl = 1800000;
    const box = document.createElement("section");
    box.id = "traffic-choice";
    box.style.cssText = "margin:8px auto;padding:10px 14px;background:#eef5fa;color:#18334b;border:1px solid #b6cddd;border-radius:12px;font:14px/1.55 system-ui;text-align:left;max-width:70rem";
    const manage = document.createElement("button");
    manage.type = "button";
    document.querySelector(".site-footer").append(manage);
    const view = document.querySelector("#view");
    view.before(box);
    let timer, active = false, counted = false, last = 0, editing = false, failed = false;
    function choice() {
      try { return localStorage.getItem(pref); } catch { return null; }
    }
    function allowed() { return !failed && choice() === "allow"; }
    function render() {
      const en = document.documentElement.lang.startsWith("en");
      const value = choice();
      manage.textContent = en ? "Traffic privacy settings" : "流量统计隐私设置";
      box.hidden = !editing && !failed && ["allow","deny"].includes(value);
      if (box.hidden) return;
      box.replaceChildren();
      const title = document.createElement("strong");
      title.textContent = failed ? (en ? "Settings unavailable. Analytics off here." : "无法保存设置，本页统计已停用。") :
        value === "allow" ? (en ? "Traffic analytics on" : "流量统计已开启") :
        (en ? "Allow optional traffic analytics?" : "允许可选的流量统计吗？");
      const text = document.createElement("div");
      text.textContent = en ? "Count page loads and visits with PostHog EU. Off until you allow it. Reading is unaffected." :
        "通过 PostHog EU 统计打开次数与访问会话。默认关闭，拒绝不影响阅读。";
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = en ? "Data and withdrawal" : "数据说明与撤销";
      summary.style.cursor = "pointer";
      details.append(summary, en ?
        "This browser remembers your choice until changed or cleared. Allowing counts this page now. A random local session ID expires after 30 minutes idle. We send event and session IDs, times and availability, without page URLs or ad tracking. PostHog receives network IP, site origin and browser headers. IP discard is on and geolocation is off. Service logs may remain. Events are retained for up to one year. Withdraw for future activity in the footer. Contact DJac via X below." :
        "本地保存选择至修改或清除。允许时计入当前页，本地随机会话标识闲置 30 分钟失效。发送事件与会话标识、时间及会话是否可用，不传页面网址，不用于广告。服务端接收网络 IP、站点来源和浏览器请求头，已启用 IP 丢弃并关闭地理解析，服务日志可能保留。事件保留最长一年。可从页脚撤销，停止后续统计。联系 DJac 见页脚 X。");
      box.append(title, text, details);
      function button(label, action) {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = label;
        b.style.cssText = "font:inherit;color:#18334b;border:1px solid #63849e;background:white;border-radius:8px;padding:8px 16px;margin:6px 8px 0 0;cursor:pointer";
        b.onclick = e => { if (e.isTrusted) action(); };
        box.append(b);
      }
      if (value !== "allow") button(en ? "Allow" : "允许", () => set("allow"));
      button(value === "allow" ? (en ? "Withdraw" : "撤销同意") : (en ? "Decline" : "拒绝"), () => set("deny"));
      if (editing) button(en ? "Close" : "关闭", () => { editing = false; render(); manage.focus(); });
    }
    manage.onclick = () => {
      editing = true;
      render();
      box.scrollIntoView({block:"center"});
      box.querySelector("button").focus({preventScroll:true});
    };
    function set(value) {
      active = false;
      try {
        localStorage.setItem(pref, value);
        if (value === "deny") localStorage.removeItem(key);
        failed = false;
      } catch { failed = true; }
      const returnFocus = editing;
      editing = false;
      sync();
      if (returnFocus && !failed) manage.focus();
    }
    function send(event, at, session) {
      try {
        if (!allowed() || !active) return;
        const id = crypto.randomUUID();
        const properties = {$process_person_profile:false, $geoip_disable:true,
          t1_source:"production", t1_release:release, t1_known:!!session, t1_id:id};
        if (session) properties.t1_start = new Date(session.start).toISOString();
        const body = JSON.stringify({api_key:projectToken, distinct_id:session?.id || id,
          event, properties, timestamp:new Date(at).toISOString(), uuid:id});
        fetch(endpoint, {method:"POST", body, headers:{"Content-Type":"application/json"},
          credentials:"omit", referrerPolicy:"no-referrer", redirect:"error",
          cache:"no-store", priority:"low", keepalive:true}).catch(() => {});
      } catch {}
    }
    function expire() {
      try {
        navigator.locks.request(key, () => {
          if (!allowed()) return;
          const s = JSON.parse(localStorage.getItem(key));
          if (s && Date.now()-s.at >= ttl) localStorage.removeItem(key);
        }).catch(() => {});
      } catch {}
    }
    async function observe(pv) {
      if (!active || !allowed()) return;
      const at = Date.now();
      let session = null, fresh = false;
      try {
        const abort = new AbortController();
        const timeout = setTimeout(() => abort.abort(), 1500);
        try {
          await navigator.locks.request(key, {signal:abort.signal}, () => {
            if (!active || !allowed()) return;
            let s;
            try { s = JSON.parse(localStorage.getItem(key)); } catch {}
            fresh = !s || s.release !== release || !/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(s.id)
              || !Number.isSafeInteger(s.start) || !Number.isSafeInteger(s.at)
              || s.start < Date.parse(release) || s.start > s.at || at-s.at >= ttl || s.at > at+2000;
            const next = fresh ? {release,id:crypto.randomUUID(),start:at,at} : {...s,at:Math.max(at,s.at)};
            localStorage.setItem(key,JSON.stringify(next));
            session = next;
            clearTimeout(timer);
            timer = setTimeout(expire, ttl+100);
          });
        } finally { clearTimeout(timeout); }
      } catch {}
      if (pv) send("t1_pv",at,session);
      else if (fresh && session) send("t1_resume",at,session);
    }
    function sync() {
      render();
      active = allowed() && !document.prerendering;
      if (active && !counted) { counted = true; observe(true); }
    }
    function touch(e) {
      if (!active || !e.isTrusted || document.hidden || box.contains(e.target) || e.target === manage) return;
      if (e.type === "scroll" && Date.now()-last < 1000) return;
      last = Date.now();
      observe(false);
    }
    window.mtgoTraffic = Object.freeze({present() { if (!document.hidden) observe(false); }});
    new MutationObserver(render).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});
    window.addEventListener("storage", e => { if (!e.key || e.key === pref) {
      // Never backfill documents opened in other tabs before consent.
      if (!allowed()) active = false;
      render();
    } });
    document.addEventListener("prerenderingchange",sync,{once:true});
    for (const name of ["pointerdown","keydown","scroll","visibilitychange"])
      document.addEventListener(name,touch,{passive:true,capture:true});
    window.addEventListener("pageshow", e => { if (e.persisted) { sync(); touch(e); } });
    sync();
  } catch {}
})();
