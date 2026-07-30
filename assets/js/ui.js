/* ==========================================================================
 * ui.js — デモ用の UI 部品
 *
 * スライダー・チェックボックス・ボタン・キャンバスの配置とドラッグ操作を
 * まとめておく。各レッスンのデモはこれと l2d-lab.js だけで組み立てる。
 * ========================================================================== */

import { Renderer, clamp } from "./l2d-lab.js";

/* --- 小さな DOM ヘルパ --------------------------------------------------- */

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k === "html") node.innerHTML = v;
    else if (k.startsWith("on") && typeof v === "function") {
      node.addEventListener(k.slice(2).toLowerCase(), v);
    } else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

/** デモ枠の中の要素を取り出す。data-* 属性で目印を付けておく。 */
export function parts(root) {
  return {
    root,
    stage: root.querySelector("[data-stage]"),
    side: root.querySelector("[data-side]"),
    note: root.querySelector("[data-note]"),
  };
}

export function sectionTitle(container, text) {
  container.append(el("h4", { text }));
  return container;
}

/* --- スライダー ---------------------------------------------------------- */

/**
 * ラベル付きスライダーを作る。
 * @returns {{input:HTMLInputElement, set:(v:number)=>void, sync:()=>void}}
 */
export function slider(
  container,
  { label, min, max, step = 0.01, value = 0, format, onInput, id, sub }
) {
  const out = el("output");
  const input = el("input", {
    type: "range",
    min: String(min),
    max: String(max),
    step: String(step),
    value: String(value),
    "aria-label": stripTags(label),
  });
  if (id) input.id = id;

  const fmt = format || ((v) => (Number.isInteger(step) ? String(v) : v.toFixed(2)));
  const sync = () => {
    out.textContent = fmt(Number(input.value));
  };

  input.addEventListener("input", () => {
    sync();
    if (onInput) onInput(Number(input.value));
  });

  container.append(
    el(
      "div",
      { class: "ctl" },
      el(
        "div",
        { class: "ctl-label" },
        el("span", { class: "ctl-name", html: label }),
        out
      ),
      input,
      sub ? el("code", { class: "ctl-id", text: sub }) : null
    )
  );
  sync();

  return {
    input,
    sync,
    set(v) {
      input.value = String(v);
      sync();
    },
  };
}

/**
 * モデルのパラメータに直結したスライダー。
 * ラベルにはパラメータ ID を出して、Cubism 側の名前と対応づけて覚えられるように。
 */
export function paramSlider(container, model, paramId, { label, onInput } = {}) {
  const p = model.param(paramId);
  if (!p) throw new Error(`パラメータが未登録です: ${paramId}`);
  const name = label || p.label;
  const ctl = slider(container, {
    label: escapeHtml(name),
    /* パラメータ ID は Cubism 側と対応づけて覚えてほしいので必ず出す。
       名前と同じ行に入れると省略されてしまうため、スライダーの下に置く。 */
    sub: paramId,
    min: p.min,
    max: p.max,
    step: p.step,
    value: p.value,
    format: (v) => v.toFixed(p.step >= 1 ? 0 : 2),
    onInput(v) {
      p.set(v);
      if (onInput) onInput(v);
    },
  });
  /* 物理演算や自動モーションがパラメータを書き換えたときに表示を追従させる */
  return {
    ...ctl,
    follow() {
      ctl.set(p.value);
    },
  };
}

/* --- チェックボックス・ボタン ------------------------------------------- */

export function checkbox(container, { label, checked = false, onChange }) {
  const input = el("input", { type: "checkbox" });
  input.checked = checked;
  if (onChange) {
    input.addEventListener("change", () => onChange(input.checked));
  }
  container.append(
    el("label", { class: "ctl-check" }, input, el("span", { html: label }))
  );
  return input;
}

export function button(container, { label, onClick, primary = false, pressed }) {
  const btn = el("button", {
    type: "button",
    class: "btn" + (primary ? " primary" : ""),
    html: label,
  });
  if (pressed !== undefined) btn.setAttribute("aria-pressed", String(pressed));
  if (onClick) btn.addEventListener("click", () => onClick(btn));
  let row = container.querySelector(":scope > .btn-row:last-child");
  if (!row || row.dataset.closed) {
    row = el("div", { class: "btn-row" });
    container.append(row);
  }
  row.append(btn);
  return btn;
}

/** 以降の button() を新しい行に置く */
export function endButtonRow(container) {
  const row = container.querySelector(":scope > .btn-row:last-child");
  if (row) row.dataset.closed = "1";
}

export function readout(container) {
  const pre = el("p", { class: "demo-readout" });
  container.append(pre);
  return {
    el: pre,
    set(text) {
      pre.textContent = text;
    },
    html(markup) {
      pre.innerHTML = markup;
    },
  };
}

export function tree(container) {
  const ul = el("ul", { class: "tree" });
  container.append(ul);
  return {
    el: ul,
    set(html) {
      ul.innerHTML = html;
    },
  };
}

/* --- キャンバスの配置とリサイズ ----------------------------------------- */

/**
 * ステージにキャンバスを置き、モデル矩形が収まるように追従させる。
 *
 * @param {HTMLElement} stageEl
 * @param {{x,y,w,h}|(()=>{x,y,w,h})} modelRect
 *        収めたいモデル矩形。デモ中に変わる場合は関数で渡す。
 * @param {object} [o]
 * @param {number} [o.maxHeight=440] キャンバスの高さ上限 [CSS px]
 * @param {number} [o.pad=10]
 * @returns {{canvas:HTMLCanvasElement, renderer:Renderer, refit:()=>void,
 *            onResize:(cb:()=>void)=>void}}
 */
export function mountCanvas(stageEl, modelRect, { maxHeight = 440, pad = 10 } = {}) {
  const canvas = el("canvas");
  /* キャンバス自身を測るとサイズ変更がまた測定に跳ね返って縮み続けるので、
     幅 100% の入れ物を挟み、そちらの幅を基準にする */
  const holder = el("div", { class: "canvas-holder" }, canvas);
  stageEl.append(holder);
  const renderer = new Renderer(canvas);
  const listeners = [];
  const rectOf = typeof modelRect === "function" ? modelRect : () => modelRect;

  const refit = () => {
    const rect = rectOf();
    const avail = (holder.clientWidth || stageEl.clientWidth) - 2 * pad;
    const cssW = Math.max(200, Math.min(avail, 720));
    const cssH = Math.min(maxHeight, Math.round((cssW * rect.h) / rect.w));
    const fitW = Math.min(cssW, Math.round((cssH * rect.w) / rect.h));
    renderer.fit(fitW, cssH, rect, pad);
    for (const cb of listeners) cb();
  };

  if ("ResizeObserver" in window) {
    let last = -1;
    new ResizeObserver(() => {
      /* 幅が変わったときだけ作り直す */
      if (holder.clientWidth === last) return;
      last = holder.clientWidth;
      refit();
    }).observe(holder);
  } else {
    window.addEventListener("resize", refit);
  }

  /* テーマ切り替え時は色を作り直したいので再描画の合図を流す */
  window.addEventListener("l2d:themechange", () => {
    for (const cb of listeners) cb();
  });

  refit();

  return {
    canvas,
    renderer,
    refit,
    onResize(cb) {
      listeners.push(cb);
    },
  };
}

/** キャンバス上のイベント座標を CSS ピクセルへ */
function eventPos(canvas, ev) {
  const r = canvas.getBoundingClientRect();
  return {
    x: ((ev.clientX - r.left) / r.width) * parseFloat(canvas.style.width || r.width),
    y: ((ev.clientY - r.top) / r.height) * parseFloat(canvas.style.height || r.height),
  };
}

/**
 * モデル座標のハンドルをドラッグできるようにする。
 *
 * @param {HTMLCanvasElement} canvas
 * @param {Renderer} renderer
 * @param {()=>Array<{x,y}>} getHandles ハンドル位置（モデル座標）
 * @param {object} cb
 * @param {(i:number, p:{x,y})=>void} cb.onDrag
 * @param {(i:number)=>void} [cb.onHover]
 * @param {()=>void} [cb.onEnd]
 * @param {number} [cb.radius=14] 掴める距離 [CSS px]
 */
export function dragHandles(
  canvas,
  renderer,
  getHandles,
  { onDrag, onHover, onEnd, radius = 14 } = {}
) {
  let active = -1;

  const pick = (pos) => {
    const handles = getHandles();
    let best = -1;
    let bestD = radius;
    for (let i = 0; i < handles.length; i++) {
      const s = renderer.toScreen(handles[i]);
      const d = Math.hypot(s.x - pos.x, s.y - pos.y);
      if (d <= bestD) {
        bestD = d;
        best = i;
      }
    }
    return best;
  };

  canvas.addEventListener("pointerdown", (ev) => {
    const pos = eventPos(canvas, ev);
    active = pick(pos);
    if (active < 0) return;
    ev.preventDefault();
    canvas.setPointerCapture(ev.pointerId);
    canvas.classList.add("is-dragging");
    onDrag(active, renderer.toModel(pos));
  });

  canvas.addEventListener("pointermove", (ev) => {
    const pos = eventPos(canvas, ev);
    if (active < 0) {
      if (onHover) onHover(pick(pos));
      return;
    }
    ev.preventDefault();
    onDrag(active, renderer.toModel(pos));
  });

  const finish = (ev) => {
    if (active < 0) return;
    active = -1;
    canvas.classList.remove("is-dragging");
    if (ev && canvas.hasPointerCapture(ev.pointerId)) {
      canvas.releasePointerCapture(ev.pointerId);
    }
    if (onEnd) onEnd();
  };

  canvas.addEventListener("pointerup", finish);
  canvas.addEventListener("pointercancel", finish);

  return {
    get active() {
      return active;
    },
  };
}

/* --- 折れ線グラフ（物理演算の入力／出力比較） --------------------------- */

/**
 * @param {CanvasRenderingContext2D} ctx
 * @param {{x,y,w,h}} box  CSS ピクセルでの描画範囲
 * @param {Array<{data:number[], color:string, label:string}>} series -1..1 の値
 */
export function drawHistoryGraph(ctx, box, series, { grid = true } = {}) {
  const style = getComputedStyle(document.documentElement);
  const border = style.getPropertyValue("--border").trim() || "#ccc";
  const faint = style.getPropertyValue("--text-faint").trim() || "#999";

  ctx.save();
  ctx.beginPath();
  ctx.rect(box.x, box.y, box.w, box.h);
  ctx.clip();

  if (grid) {
    ctx.strokeStyle = border;
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (const f of [0, 0.25, 0.5, 0.75, 1]) {
      const y = box.y + box.h * f;
      ctx.moveTo(box.x, y);
      ctx.lineTo(box.x + box.w, y);
    }
    ctx.stroke();

    ctx.strokeStyle = faint;
    ctx.setLineDash([2, 3]);
    ctx.beginPath();
    ctx.moveTo(box.x, box.y + box.h / 2);
    ctx.lineTo(box.x + box.w, box.y + box.h / 2);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  for (const s of series) {
    const n = s.data.length;
    if (n < 2) continue;
    ctx.strokeStyle = s.color;
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    for (let i = 0; i < n; i++) {
      const x = box.x + (box.w * i) / (s.capacity || n - 1);
      const y = box.y + box.h / 2 - clamp(s.data[i], -1.2, 1.2) * (box.h / 2.6);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }

  /* 凡例 */
  ctx.font = '600 10px "Hiragino Kaku Gothic ProN", "Noto Sans JP", sans-serif';
  ctx.textBaseline = "top";
  let lx = box.x + 6;
  for (const s of series) {
    ctx.fillStyle = s.color;
    ctx.fillRect(lx, box.y + 6, 14, 3);
    lx += 18;
    const w = ctx.measureText(s.label).width;
    ctx.fillText(s.label, lx, box.y + 3);
    lx += w + 12;
  }

  ctx.restore();
}

/* --- テーマ色の取得 ------------------------------------------------------ */

/** CSS 変数を読む（デモの線の色をテーマに合わせるため） */
export function themeColor(name, fallback = "#888") {
  const v = getComputedStyle(document.documentElement)
    .getPropertyValue(name)
    .trim();
  return v || fallback;
}

/* --- 文字列 -------------------------------------------------------------- */

export function escapeHtml(s) {
  return String(s).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

function stripTags(s) {
  return String(s).replace(/<[^>]*>/g, "");
}
