/* ==========================================================================
 * demos/deformer.js — Lesson 04「デフォーマ 2 種と親子関係」
 *
 * ワープデフォーマの制御点を直接ドラッグして、
 *   ・自分の格子を動かすと中身が歪む
 *   ・親（外側）を動かすと、子（内側）の格子ごと運ばれる
 * を体で確認する。回転デフォーマは基準点の位置で結果が変わることを見る。
 * ========================================================================== */

import { ArtMesh, Model, RotationDeformer, WarpDeformer } from "../l2d-lab.js";
import { PART_DEFS } from "../character.js";
import {
  button,
  checkbox,
  dragHandles,
  endButtonRow,
  mountCanvas,
  readout,
  sectionTitle,
  slider,
  themeColor,
  tree,
} from "../ui.js";
import { boot, charTextures } from "./common.js";

const BOUNDS = { x: 60, y: 40, w: 300, h: 300 };

boot("deformer", async ({ stage, side, note }) => {
  const tex = await charTextures();

  /* 顔を 1 枚だけ使い、外側ワープ → 回転 → 内側ワープ → メッシュ に入れる */
  const model = new Model();
  const head = new ArtMesh({
    name: "顔_ベース",
    rect: PART_DEFS.head.rect,
    texture: tex.head,
    cols: 7,
    rows: 7,
  });

  const outer = new WarpDeformer({
    name: "ワープ_外側（親）",
    rect: { x: 96, y: 76, w: 228, h: 252 },
    cols: 4,
    rows: 4,
  });
  const rot = new RotationDeformer({
    name: "回転_中間",
    origin: { x: 210, y: 300 },
  });
  const inner = new WarpDeformer({
    name: "ワープ_内側（子）",
    rect: { x: 108, y: 90, w: 204, h: 224 },
    cols: 3,
    rows: 3,
  });

  model.root.add(outer);
  outer.add(rot);
  rot.add(inner);
  inner.add(head);
  model.register(model.root);

  const { canvas, renderer, refit, onResize } = mountCanvas(stage, BOUNDS, {
    maxHeight: 400,
  });

  /* --- 編集対象の選択 --- */
  const TARGETS = [
    { key: "outer", label: "外側（親）", warp: outer },
    { key: "inner", label: "内側（子）", warp: inner },
  ];
  let active = TARGETS[1];
  let hovered = -1;

  sectionTitle(side, "どちらを動かす？");
  const targetBtns = TARGETS.map((t) =>
    button(side, {
      label: t.label,
      pressed: t === active,
      onClick: () => {
        active = t;
        targetBtns.forEach((b, i) =>
          b.setAttribute("aria-pressed", String(TARGETS[i] === t))
        );
        draw();
      },
    })
  );
  endButtonRow(side);

  sectionTitle(side, "回転デフォーマ");
  const angleCtl = slider(side, {
    label: "角度",
    min: -40,
    max: 40,
    step: 1,
    value: 0,
    format: (v) => `${v}°`,
    onInput: (v) => {
      rot.base.angle = (v * Math.PI) / 180;
      draw();
    },
  });
  const scaleCtl = slider(side, {
    label: "拡縮",
    min: 0.6,
    max: 1.4,
    step: 0.01,
    value: 1,
    onInput: (v) => {
      rot.base.scale = v;
      draw();
    },
  });
  const originCtl = slider(side, {
    label: "基準点の高さ",
    min: 100,
    max: 340,
    step: 1,
    value: 300,
    format: (v) => `y=${v}`,
    onInput: (v) => {
      rot.origin.y = v;
      draw();
    },
  });

  sectionTitle(side, "表示");
  let showBase = true;
  let showBoth = true;
  checkbox(side, {
    label: "変形前の格子も表示",
    checked: showBase,
    onChange: (v) => {
      showBase = v;
      draw();
    },
  });
  checkbox(side, {
    label: "選んでいない方の格子も表示",
    checked: showBoth,
    onChange: (v) => {
      showBoth = v;
      draw();
    },
  });

  button(side, {
    label: "すべて元に戻す",
    onClick: () => {
      outer.reset();
      inner.reset();
      rot.base.angle = 0;
      rot.base.scale = 1;
      rot.origin.y = 300;
      angleCtl.set(0);
      scaleCtl.set(1);
      originCtl.set(300);
      draw();
    },
  });

  sectionTitle(side, "デフォーマ階層");
  const treeView = tree(side);
  const info = readout(side);

  /* --- ドラッグ --- */
  /* 制御点は「親の変形を通した位置」で表示されるので、
     ドラッグ結果も親の変形を逆にたどして戻す必要がある。
     ここでは親の変形をごく近い範囲で線形近似して解く。 */
  function modelToLocal(warp, target, index) {
    const cur = warp.points[index];
    const before = warp.toModel(cur);
    /* 数値微分で親のヤコビ行列を求める */
    const h = 0.5;
    const dx = warp.toModel({ x: cur.x + h, y: cur.y });
    const dy = warp.toModel({ x: cur.x, y: cur.y + h });
    const a = (dx.x - before.x) / h;
    const b = (dx.y - before.y) / h;
    const c = (dy.x - before.x) / h;
    const d = (dy.y - before.y) / h;
    const det = a * d - b * c;
    const ex = target.x - before.x;
    const ey = target.y - before.y;
    if (Math.abs(det) < 1e-6) return { x: cur.x + ex, y: cur.y + ey };
    return {
      x: cur.x + (ex * d - ey * c) / det,
      y: cur.y + (ey * a - ex * b) / det,
    };
  }

  dragHandles(canvas, renderer, () => active.warp.worldPoints(), {
    radius: 13,
    onDrag(i, p) {
      const local = modelToLocal(active.warp, p, i);
      active.warp.points[i].x = local.x;
      active.warp.points[i].y = local.y;
      draw();
    },
    onHover(i) {
      if (i === hovered) return;
      hovered = i;
      draw();
    },
  });

  /* --- 描画 --- */
  function draw() {
    model.update();
    renderer.clear().drawModel(model);

    const purple = themeColor("--purple", "#6b4ea8");
    const accent = themeColor("--accent", "#0f8f96");

    if (showBoth) {
      const other = active === TARGETS[0] ? TARGETS[1] : TARGETS[0];
      renderer.drawWarpGrid(other.warp, {
        color: accent,
        handle: 3,
        showBase: false,
      });
    }
    renderer.drawWarpGrid(active.warp, {
      color: purple,
      handle: 5,
      highlight: hovered,
      showBase,
    });
    renderer.drawRotationHandle(rot, {
      color: themeColor("--warn", "#b26a00"),
      radius: 34,
    });

    treeView.set(model.treeHtml());
    const moved = active.warp.points.filter(
      (p, i) =>
        Math.abs(p.x - active.warp.basePoints[i].x) > 0.01 ||
        Math.abs(p.y - active.warp.basePoints[i].y) > 0.01
    ).length;
    info.set(
      `編集中: ${active.warp.name}\n` +
        `制御点 ${active.warp.cols}×${active.warp.rows}\n` +
        `動かした点 ${moved} 個`
    );
  }

  onResize(draw);
  refit();

  note.textContent =
    "「外側（親）」を選んで制御点を動かすと、内側の格子ごと運ばれます。" +
    "デフォーマの入れ子は、この「まとめて運ぶ」ためにあります。";
});
