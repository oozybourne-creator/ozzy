/* ==========================================================================
 * demos/mesh.js — Lesson 03「メッシュの正体」
 *
 * ① 分割数を変えると頂点・ポリゴンがどう増えるか
 * ② 分割が粗いと曲げたときに輪郭が折れる（これが割り方の理由）
 * ③ 頂点を 1 つドラッグすると、その周りのポリゴンだけが歪む
 * ========================================================================== */

import { ArtMesh } from "../l2d-lab.js";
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
} from "../ui.js";
import { boot, charTextures } from "./common.js";

const SUBJECTS = [
  { key: "hairSideL", label: "髪（横）", cols: 3, rows: 6 },
  { key: "head", label: "顔", cols: 5, rows: 5 },
  { key: "mouth", label: "口", cols: 4, rows: 3 },
];

boot("mesh", async ({ stage, side, note }) => {
  const tex = await charTextures();

  let subject = SUBJECTS[0];
  let mesh = null;
  /** 手でドラッグした頂点のずれ */
  let manual = [];

  /* 曲げても画面から出ないように、パーツを正方形の視野の中央に置く */
  const boundsOf = (rect) => {
    const size = Math.max(rect.w, rect.h) * 1.35;
    return {
      x: rect.x + rect.w / 2 - size / 2,
      y: rect.y + rect.h / 2 - size / 2,
      w: size,
      h: size,
    };
  };

  const { canvas, renderer, refit, onResize } = mountCanvas(
    stage,
    () => boundsOf(PART_DEFS[subject.key].rect),
    { maxHeight: 380 }
  );

  /* --- コントロール --- */
  sectionTitle(side, "パーツ");
  const subjectBtns = SUBJECTS.map((s) =>
    button(side, {
      label: s.label,
      pressed: s === subject,
      onClick: () => selectSubject(s),
    })
  );
  endButtonRow(side);

  sectionTitle(side, "メッシュの分割");
  const colsCtl = slider(side, {
    label: "横の分割",
    min: 2,
    max: 14,
    step: 1,
    value: subject.cols,
    format: (v) => `${v - 1} 分割`,
    onInput: () => rebuildDivision(),
  });
  const rowsCtl = slider(side, {
    label: "縦の分割",
    min: 2,
    max: 16,
    step: 1,
    value: subject.rows,
    format: (v) => `${v - 1} 分割`,
    onInput: () => rebuildDivision(),
  });

  sectionTitle(side, "確かめる");
  const bendCtl = slider(side, {
    label: "曲げてみる",
    min: -1,
    max: 1,
    step: 0.01,
    value: 0,
    format: (v) => v.toFixed(2),
    onInput: () => draw(),
  });

  let showTexture = true;
  let showWire = true;
  checkbox(side, {
    label: "テクスチャを表示",
    checked: showTexture,
    onChange: (v) => {
      showTexture = v;
      draw();
    },
  });
  checkbox(side, {
    label: "ワイヤーフレームを表示",
    checked: showWire,
    onChange: (v) => {
      showWire = v;
      draw();
    },
  });

  button(side, {
    label: "リセット",
    onClick: () => {
      bendCtl.set(0);
      manual = mesh.baseVerts.map(() => ({ x: 0, y: 0 }));
      draw();
    },
  });

  const info = readout(side);

  /* --- 頂点ドラッグ --- */
  dragHandles(canvas, renderer, () => mesh.verts, {
    radius: 12,
    onDrag(i, p) {
      /* 曲げ後の位置からの差分として持つ */
      const bent = bentPosition(i);
      manual[i] = { x: p.x - bent.x, y: p.y - bent.y };
      draw();
    },
  });

  /* --- 描画 --- */
  function bentPosition(k) {
    const base = mesh.baseVerts[k];
    const amount = Number(bendCtl.input.value);
    if (!amount) return base;
    const r = mesh.rect;
    const pivotX = r.x + r.w / 2;
    const pivotY = r.y + r.h;
    /* 下を固定して上に向かうほど大きく回す（髪や腕の曲がり方） */
    const t = 1 - (base.y - r.y) / r.h;
    const ang = amount * 1.1 * t * t;
    const dx = base.x - pivotX;
    const dy = base.y - pivotY;
    const c = Math.cos(ang);
    const s = Math.sin(ang);
    return {
      x: pivotX + dx * c - dy * s,
      y: pivotY + dx * s + dy * c,
    };
  }

  function applyShape() {
    for (let k = 0; k < mesh.verts.length; k++) {
      const p = bentPosition(k);
      mesh.verts[k].x = p.x + manual[k].x;
      mesh.verts[k].y = p.y + manual[k].y;
    }
  }

  function draw() {
    applyShape();
    renderer.clear();
    if (showTexture) renderer.drawMesh(mesh);
    if (showWire) {
      renderer.drawWireframe(mesh, {
        color: themeColor("--accent", "#0f8f96"),
        width: 1,
      });
    }
    const verts = mesh.verts.length;
    const tris = mesh.tris.length;
    const moved = manual.filter((m) => m.x || m.y).length;
    info.set(
      `頂点 ${verts} 個 / ポリゴン ${tris} 枚\n` +
        `分割 ${mesh.cols - 1} × ${mesh.rows - 1}\n` +
        `手で動かした頂点 ${moved} 個`
    );
    note.textContent =
      tris <= 8
        ? "ポリゴンが少なすぎます。曲げると輪郭が直線的に折れてしまうのが分かるはずです。"
        : tris >= 200
        ? "分割しすぎです。動作は重くなるのに見た目はほとんど変わりません。必要な場所にだけ割るのがコツ。"
        : "この辺りが実用的な分割数です。曲げたい方向に多く割るのがポイント。";
  }

  function rebuildDivision() {
    mesh.divide(Number(colsCtl.input.value), Number(rowsCtl.input.value));
    manual = mesh.baseVerts.map(() => ({ x: 0, y: 0 }));
    draw();
  }

  function selectSubject(s) {
    subject = s;
    subjectBtns.forEach((b, i) =>
      b.setAttribute("aria-pressed", String(SUBJECTS[i] === s))
    );
    colsCtl.set(s.cols);
    rowsCtl.set(s.rows);
    bendCtl.set(0);
    buildMesh();
    /* パーツが変わると収める範囲も変わるので、ビュー変換ごと作り直す */
    refit();
  }

  function buildMesh() {
    const def = PART_DEFS[subject.key];
    mesh = new ArtMesh({
      name: def.layer,
      rect: def.rect,
      texture: tex[subject.key],
      cols: Number(colsCtl.input.value),
      rows: Number(rowsCtl.input.value),
    });
    manual = mesh.baseVerts.map(() => ({ x: 0, y: 0 }));
  }

  onResize(draw);

  buildMesh();
  refit();
});
