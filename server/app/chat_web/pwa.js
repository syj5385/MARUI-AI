"use strict";

(() => {
  // A split pane shares the installation and update lifecycle of its host.
  if (window.frameElement?.id === "split-chat") {
    window.maruiPwa = parent.maruiPwa;
    return;
  }
  const standaloneQuery = window.matchMedia("(display-mode: standalone)");
  let deferredPrompt = null;
  let waitingWorker = null;
  let swRegistration = null;
  let applyingUpdate = false;
  let checkingBuild = false;
  let dismissedBuild = "";
  const pageBuild = document.querySelector('meta[name="marui-chat-build"]')?.content;

  function isStandalone() {
    return standaloneQuery.matches || window.navigator.standalone === true;
  }

  function isIos() {
    const ua = navigator.userAgent || "";
    const touchMac = navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1;
    return /iphone|ipad|ipod/i.test(ua) || touchMac;
  }

  function isAndroid() {
    return /android/i.test(navigator.userAgent || "");
  }

  function syncMode() {
    document.documentElement.dataset.pwaMode = isStandalone() ? "standalone" : "browser";
  }

  function emit(name, detail = {}) {
    window.dispatchEvent(new CustomEvent(name, { detail }));
  }

  function ensureBanner(id, className) {
    let banner = document.getElementById(id);
    if (!banner) {
      banner = document.createElement("div");
      banner.id = id;
      banner.className = className;
      banner.setAttribute("role", "status");
      banner.setAttribute("aria-live", "polite");
      banner.hidden = true;
      document.body.prepend(banner);
    }
    return banner;
  }

  function syncOfflineBanner() {
    if (!document.body) return;
    const banner = ensureBanner("pwa-offline-banner", "pwa-banner pwa-offline-banner");
    if (navigator.onLine === false) {
      banner.textContent = "오프라인 상태입니다. 네트워크 연결이 복구되면 다시 시도해 주세요.";
      banner.hidden = false;
    } else {
      banner.hidden = true;
    }
  }

  function showUpdateBanner(worker, build = "") {
    if (build && build === dismissedBuild) return;
    waitingWorker = worker;
    if (!document.body) return;
    const banner = ensureBanner("pwa-update-banner", "pwa-banner pwa-update-banner");
    banner.replaceChildren();
    const label = document.createElement("span");
    label.textContent = "새 버전이 준비되었습니다. 작성 중인 내용을 저장한 뒤 새로고침하세요.";
    const applyBtn = document.createElement("button");
    applyBtn.type = "button";
    applyBtn.className = "button primary pwa-banner-btn";
    applyBtn.textContent = "새로고침";
    applyBtn.addEventListener("click", () => {
      if (waitingWorker?.state === "installed") {
        applyingUpdate = true;
        waitingWorker.postMessage({ type: "SKIP_WAITING" });
      } else {
        window.location.reload();
      }
    });
    const dismissBtn = document.createElement("button");
    dismissBtn.type = "button";
    dismissBtn.className = "button quiet pwa-banner-btn";
    dismissBtn.textContent = "나중에";
    dismissBtn.addEventListener("click", () => {
      dismissedBuild = build;
      banner.hidden = true;
    });
    banner.append(label, applyBtn, dismissBtn);
    banner.hidden = false;
    emit("marui-pwa-update", { ready: true });
  }

  // Also works in WebViews where service workers are unavailable. Never replace a
  // running chat, approval, draft or file selection without a local user action.
  async function checkChatBuild(worker = null) {
    if (!pageBuild) {
      if (worker) showUpdateBanner(worker);
      return;
    }
    if (checkingBuild || document.hidden || navigator.onLine === false) return;
    checkingBuild = true;
    try {
      const response = await fetch("/conversions", { method:"HEAD", cache:"no-store", redirect:"error",
        signal:AbortSignal.timeout(10000) });
      const build = response.headers.get("X-Marui-Chat-Build");
      if (!response.ok || !build || build === pageBuild) return;
      const pending = swRegistration?.waiting || worker;
      if (document.getElementById("pwa-update-banner")?.hidden === false) {
        waitingWorker = pending;
      } else showUpdateBanner(pending, build);
    } catch {
      // Offline or older server. Retry on return without interrupting chat.
    } finally {
      checkingBuild = false;
    }
  }

  async function registerServiceWorker() {
    if (!("serviceWorker" in navigator) || !window.isSecureContext) return;
    try {
      const reg = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
      swRegistration = reg;
      if (reg.waiting && navigator.serviceWorker.controller) {
        void checkChatBuild(reg.waiting);
      }
      reg.addEventListener("updatefound", () => {
        const next = reg.installing;
        if (!next) return;
        next.addEventListener("statechange", () => {
          if (next.state === "installed" && navigator.serviceWorker.controller) {
            void checkChatBuild(next);
          }
        });
      });
      navigator.serviceWorker.addEventListener("controllerchange", () => {
        if (applyingUpdate) {
          applyingUpdate = false;
          window.location.reload();
        } else {
          // A different tab may have activated the worker. Preserve this tab's inputs.
          waitingWorker = null;
          void checkChatBuild();
        }
      });
    } catch {
      // Service Worker registration can fail on untrusted certs or private browsing.
    }
  }

  if (pageBuild) window.setInterval(checkChatBuild, 60000);

  function checkForUpdate() {
    void checkChatBuild();
    if (swRegistration) {
      swRegistration.update().catch(() => undefined);
    }
  }

  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    deferredPrompt = event;
    emit("marui-pwa-change");
  });

  window.addEventListener("appinstalled", () => {
    deferredPrompt = null;
    syncMode();
    emit("marui-pwa-change");
  });

  standaloneQuery.addEventListener("change", () => {
    syncMode();
    emit("marui-pwa-change");
  });

  window.addEventListener("online", () => {
    syncOfflineBanner();
    checkForUpdate();
    emit("marui-pwa-resume", { reason: "online" });
  });

  window.addEventListener("offline", () => {
    syncOfflineBanner();
  });

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      syncOfflineBanner();
      checkForUpdate();
      emit("marui-pwa-resume", { reason: "visibilitychange" });
    }
  });

  window.addEventListener("pageshow", (event) => {
    syncMode();
    syncOfflineBanner();
    if (event.persisted) {
      checkForUpdate();
      emit("marui-pwa-resume", { reason: "pageshow" });
    }
  });

  syncMode();
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      syncOfflineBanner();
      void registerServiceWorker();
    }, { once: true });
  } else {
    syncOfflineBanner();
    void registerServiceWorker();
  }

  window.maruiPwa = {
    isStandalone,
    isIos,
    isAndroid,
    canPromptInstall() {
      return Boolean(deferredPrompt) && !isStandalone();
    },
    async promptInstall() {
      if (!deferredPrompt) return { outcome: "unavailable" };
      const promptEvent = deferredPrompt;
      deferredPrompt = null;
      emit("marui-pwa-change");
      promptEvent.prompt();
      const result = await promptEvent.userChoice;
      emit("marui-pwa-change");
      return result;
    },
    supportsNotifications() {
      return "Notification" in window && "serviceWorker" in navigator;
    },
    supportsPush() {
      return "PushManager" in window && "serviceWorker" in navigator;
    },
    supportsBadge() {
      return "setAppBadge" in navigator;
    },
    checkForUpdate,
  };
})();
