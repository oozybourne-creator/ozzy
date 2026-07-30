/* ==========================================================================
 * Live2D モデリング講座 — 共通ページ挙動
 *
 *  - テーマ切り替え（ライト／ダーク、localStorage に保存）
 *  - 見出しからの目次自動生成＋スクロール連動
 *  - 学習進捗・チェックリストの保存
 *  - 公式動画の遅延読み込み（クリックで iframe を挿入）
 *
 * 素の <script defer> で読み込む前提。ES モジュールではない。
 * ========================================================================== */
(function () {
  "use strict";

  /* レッスン総数。lessons/ にページを追加したらここも更新する。 */
  var TOTAL_LESSONS = 15;

  var KEY_THEME = "l2d-course-theme";
  var KEY_PROGRESS = "l2d-course-progress";
  var KEY_CHECKS = "l2d-course-checks";

  /* --- localStorage ラッパ（プライベートモード等で例外が出ても落ちない） --- */
  function readStore(key) {
    try {
      var raw = window.localStorage.getItem(key);
      return raw ? JSON.parse(raw) : {};
    } catch (e) {
      return {};
    }
  }

  function writeStore(key, value) {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch (e) {
      /* 保存できない環境では黙って諦める（表示は動く） */
    }
  }

  /* --- テーマ ------------------------------------------------------------ */
  function currentTheme() {
    var stored = null;
    try {
      stored = window.localStorage.getItem(KEY_THEME);
    } catch (e) {
      /* noop */
    }
    if (stored === "light" || stored === "dark") return stored;
    return window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    var btn = document.querySelector("[data-theme-toggle]");
    if (btn) {
      btn.textContent = theme === "dark" ? "☀" : "☾";
      btn.setAttribute(
        "aria-label",
        theme === "dark" ? "ライトテーマに切り替える" : "ダークテーマに切り替える"
      );
    }
  }

  function initTheme() {
    applyTheme(currentTheme());
    var btn = document.querySelector("[data-theme-toggle]");
    if (!btn) return;
    btn.addEventListener("click", function () {
      var next =
        document.documentElement.getAttribute("data-theme") === "dark"
          ? "light"
          : "dark";
      try {
        window.localStorage.setItem(KEY_THEME, next);
      } catch (e) {
        /* noop */
      }
      applyTheme(next);
      /* キャンバス系デモに再描画の機会を与える */
      window.dispatchEvent(new CustomEvent("l2d:themechange", { detail: next }));
    });
  }

  /* --- 見出しID・アンカー・目次 ------------------------------------------ */
  function slugify(text, fallback) {
    var slug = text
      .trim()
      .toLowerCase()
      .replace(/[\s　]+/g, "-")
      .replace(/[^\w぀-ヿ㐀-鿿-]/g, "");
    return slug || fallback;
  }

  function initHeadings() {
    var main = document.querySelector("main");
    if (!main) return [];

    var headings = Array.prototype.slice.call(
      main.querySelectorAll("h2, h3")
    ).filter(function (h) {
      return !h.closest(".goals, .assignment, .demo, .callout");
    });

    headings.forEach(function (h, i) {
      if (!h.id) h.id = slugify(h.textContent, "sec-" + (i + 1));
      if (h.querySelector(".anchor")) return;
      var a = document.createElement("a");
      a.className = "anchor";
      a.href = "#" + h.id;
      a.textContent = "#";
      a.setAttribute("aria-label", "この見出しへのリンク");
      h.appendChild(a);
    });

    return headings;
  }

  function buildToc(headings) {
    var nav = document.querySelector("[data-toc]");
    if (!nav || !headings.length) return;

    var list = document.createElement("ol");
    headings.forEach(function (h) {
      var li = document.createElement("li");
      if (h.tagName === "H3") li.className = "lv3";
      var a = document.createElement("a");
      a.href = "#" + h.id;
      /* アンカー記号 "#" を目次に含めない */
      a.textContent = (h.firstChild && h.firstChild.nodeType === 3
        ? h.firstChild.textContent
        : h.textContent
      )
        .replace(/#$/, "")
        .trim();
      li.appendChild(a);
      list.appendChild(li);
    });
    nav.appendChild(list);

    highlightOnScroll(headings, nav);
  }

  function highlightOnScroll(headings, nav) {
    if (!("IntersectionObserver" in window)) return;

    var links = {};
    Array.prototype.forEach.call(nav.querySelectorAll("a"), function (a) {
      links[a.getAttribute("href").slice(1)] = a;
    });

    var visible = Object.create(null);

    function refresh() {
      var currentId = null;
      /* 表示中の見出しのうち最も上のものを現在地とする */
      for (var i = 0; i < headings.length; i++) {
        if (visible[headings[i].id]) {
          currentId = headings[i].id;
          break;
        }
      }
      /* どれも交差していなければ、画面上端を通過済みの最後の見出し */
      if (!currentId) {
        for (var j = 0; j < headings.length; j++) {
          if (headings[j].getBoundingClientRect().top < 120) {
            currentId = headings[j].id;
          }
        }
      }
      Object.keys(links).forEach(function (id) {
        links[id].classList.toggle("is-current", id === currentId);
      });
    }

    var io = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          visible[entry.target.id] = entry.isIntersecting;
        });
        refresh();
      },
      { rootMargin: "-100px 0px -65% 0px" }
    );

    headings.forEach(function (h) {
      io.observe(h);
    });
    refresh();
  }

  /* --- 進捗（レッスン完了トグル） ---------------------------------------- */
  function countDone(progress) {
    return Object.keys(progress).filter(function (k) {
      return progress[k];
    }).length;
  }

  function renderHeaderProgress(progress) {
    var el = document.querySelector("[data-progress-readout]");
    if (!el) return;
    el.textContent = countDone(progress) + " / " + TOTAL_LESSONS + " レッスン完了";
  }

  function renderProgressBar(progress) {
    var bar = document.querySelector("[data-progress-bar] > span");
    var label = document.querySelector("[data-progress-label]");
    var done = countDone(progress);
    var pct = Math.round((done / TOTAL_LESSONS) * 100);
    if (bar) bar.style.width = pct + "%";
    if (label) {
      label.textContent = done + " / " + TOTAL_LESSONS + " 完了（" + pct + "%）";
    }
  }

  function markCards(progress) {
    Array.prototype.forEach.call(
      document.querySelectorAll(".lesson-card[data-lesson-id]"),
      function (card) {
        var id = card.getAttribute("data-lesson-id");
        card.setAttribute("data-done", progress[id] ? "1" : "0");
      }
    );
  }

  function initProgress() {
    var progress = readStore(KEY_PROGRESS);
    var pageId = document.body.getAttribute("data-lesson-id");

    var toggle = document.querySelector("[data-lesson-done]");
    if (toggle && pageId) {
      toggle.checked = !!progress[pageId];
      toggle.addEventListener("change", function () {
        progress = readStore(KEY_PROGRESS);
        if (toggle.checked) {
          progress[pageId] = true;
        } else {
          delete progress[pageId];
        }
        writeStore(KEY_PROGRESS, progress);
        renderHeaderProgress(progress);
        renderProgressBar(progress);
      });
    }

    var reset = document.querySelector("[data-progress-reset]");
    if (reset) {
      reset.addEventListener("click", function () {
        if (!window.confirm("学習の進捗とチェックをすべて消します。よろしいですか？")) {
          return;
        }
        writeStore(KEY_PROGRESS, {});
        writeStore(KEY_CHECKS, {});
        window.location.reload();
      });
    }

    renderHeaderProgress(progress);
    renderProgressBar(progress);
    markCards(progress);
  }

  /* --- チェックリスト ---------------------------------------------------- */
  function initChecklists() {
    var pageId = document.body.getAttribute("data-lesson-id") || "page";
    var checks = readStore(KEY_CHECKS);

    Array.prototype.forEach.call(
      document.querySelectorAll(".checklist input[type=checkbox]"),
      function (box, i) {
        var id = box.id || pageId + ":chk" + i;
        if (!box.id) {
          box.id = id;
          var label = box.nextElementSibling;
          if (label && label.tagName === "LABEL" && !label.htmlFor) {
            label.htmlFor = id;
          }
        }
        var key = pageId + "/" + id;
        box.checked = !!checks[key];
        box.addEventListener("change", function () {
          var store = readStore(KEY_CHECKS);
          if (box.checked) {
            store[key] = true;
          } else {
            delete store[key];
          }
          writeStore(KEY_CHECKS, store);
        });
      }
    );
  }

  /* --- 公式動画の遅延読み込み -------------------------------------------- */
  /* クリックされるまで YouTube を呼ばない（プライバシーと初期表示速度のため）。
     data-video-id は「実在を確認できた動画」だけを埋め込むこと。 */
  function initVideoFacades() {
    Array.prototype.forEach.call(
      document.querySelectorAll("[data-video-id]"),
      function (holder) {
        holder.addEventListener("click", function () {
          if (holder.getAttribute("data-loaded") === "1") return;
          holder.setAttribute("data-loaded", "1");
          var id = holder.getAttribute("data-video-id");
          var iframe = document.createElement("iframe");
          iframe.src =
            "https://www.youtube-nocookie.com/embed/" +
            encodeURIComponent(id) +
            "?autoplay=1&rel=0";
          iframe.title = holder.getAttribute("data-video-title") || "解説動画";
          iframe.allow =
            "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture";
          iframe.allowFullscreen = true;
          iframe.loading = "lazy";
          holder.innerHTML = "";
          holder.appendChild(iframe);
        });
      }
    );
  }

  /* --- 外部リンクを新しいタブで開く -------------------------------------- */
  function initExternalLinks() {
    Array.prototype.forEach.call(
      document.querySelectorAll('a[href^="http"]'),
      function (a) {
        if (a.hostname === window.location.hostname) return;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
      }
    );
  }

  /* --- 起動 -------------------------------------------------------------- */
  function boot() {
    initTheme();
    buildToc(initHeadings());
    initProgress();
    initChecklists();
    initVideoFacades();
    initExternalLinks();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
