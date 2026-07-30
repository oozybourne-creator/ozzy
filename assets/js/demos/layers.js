/* ==========================================================================
 * demos/layers.js — Lesson 06「レイヤー分けの設計」
 *
 * PSD のレイヤーを奥行き方向に展開して見せる。
 * 「どこで分けるか」＝「どこを別々に動かしたいか」だと分かるのが目的。
 * 一覧をホバーすると、そのレイヤーだけが浮き上がる。
 * ========================================================================== */

import { Loop } from "../l2d-lab.js";
import { CHAR_BOUNDS, PART_DEFS, buildCharacter } from "../character.js";
import {
  button,
  checkbox,
  el,
  mountCanvas,
  readout,
  sectionTitle,
  slider,
  themeColor,
} from "../ui.js";
import { boot, charTextures } from "./common.js";

const GROUPS = ["髪", "顔", "目", "体"];

boot("layers", async ({ stage, side, note }) => {
  const tex = await charTextures();
  const { model } = buildCharacter(tex, { physics: false });
  model.update();

  /* 奥から手前の順（描画順）に並べる */
  const stack = model.meshes
    .slice()
    .sort((a, b) => a.z - b.z)
    .map((mesh) => {
      const entry = Object.entries(PART_DEFS).find(
        ([, d]) => d.layer === mesh.name
      );
      const key = entry ? entry[0] : mesh.name;
      return { mesh, key, def: PART_DEFS[key] };
    });

  let spread = 0;
  let hovered = null;
  const enabled = new Set(GROUPS);

  /* 展開したぶんだけ視野を広げる */
  const boundsOf = () => {
    const n = stack.length;
    const dx = spread * n * STEP_X;
    const dy = spread * n * STEP_Y;
    return {
      x: CHAR_BOUNDS.x - 10,
      y: CHAR_BOUNDS.y - dy - 10,
      w: CHAR_BOUNDS.w + dx + 20,
      h: CHAR_BOUNDS.h + dy + 20,
    };
  };
  const STEP_X = 15;
  const STEP_Y = 8;

  const { renderer, refit, onResize } = mountCanvas(stage, boundsOf, {
    maxHeight: 440,
  });

  /* --- コントロール --- */
  sectionTitle(side, "レイヤーを分解する");
  const spreadCtl = slider(side, {
    label: "分解",
    min: 0,
    max: 1,
    step: 0.01,
    value: 0,
    format: (v) => `${Math.round(v * 100)}%`,
    onInput: (v) => {
      spread = v;
      refit();
    },
  });

  button(side, {
    label: "▶ ゆっくり分解",
    primary: true,
    onClick: () => {
      animT = 0;
      loop.play();
    },
  });
  button(side, {
    label: "重ねる",
    onClick: () => {
      loop.pause();
      animT = -1;
      spread = 0;
      spreadCtl.set(0);
      refit();
    },
  });

  sectionTitle(side, "グループ");
  for (const g of GROUPS) {
    checkbox(side, {
      label: g,
      checked: true,
      onChange: (v) => {
        if (v) enabled.add(g);
        else enabled.delete(g);
        draw();
      },
    });
  }

  sectionTitle(side, "レイヤー（手前が上）");
  const list = el("ul", { class: "layer-list" });
  side.append(list);
  const rows = stack
    .slice()
    .reverse()
    .map((item) => {
      const li = el(
        "li",
        { class: "layer-row" },
        el("span", { class: "lr-group", text: item.def.group }),
        el("span", { class: "lr-name", text: item.def.layer })
      );
      li.addEventListener("pointerenter", () => {
        hovered = item;
        draw();
      });
      li.addEventListener("pointerleave", () => {
        hovered = null;
        draw();
      });
      list.append(li);
      return { li, item };
    });

  const info = readout(side);

  /* --- 描画 --- */
  let animT = -1;
  const loop = new Loop((dt) => {
    if (animT >= 0 && dt > 0) {
      animT += dt;
      spread = Math.min(1, animT / 1.8);
      spreadCtl.set(spread);
      if (spread >= 1) {
        animT = -1;
        loop.pause();
      }
      refit();
      return;
    }
    draw();
  });

  function draw() {
    const baseTx = renderer.view.tx;
    const baseTy = renderer.view.ty;
    renderer.clear();

    stack.forEach((item, i) => {
      const on = enabled.has(item.def.group);
      const dim = hovered && hovered !== item;
      item.mesh.opacity = on ? (dim ? 0.16 : 1) : 0;
      if (!on) return;

      /* ビュー変換をずらして「積み重なり」を見せる */
      renderer.view.tx = baseTx + spread * i * STEP_X * renderer.view.scale;
      renderer.view.ty = baseTy - spread * i * STEP_Y * renderer.view.scale;
      renderer.drawMesh(item.mesh);

      /* 展開したらレイヤーの範囲を薄い枠で示す（どこまでが 1 枚か） */
      if (spread > 0.15) {
        const r = item.mesh.rect;
        const a = renderer.toScreen({ x: r.x, y: r.y });
        const b = renderer.toScreen({ x: r.x + r.w, y: r.y + r.h });
        const g = renderer.ctx;
        g.save();
        g.strokeStyle =
          hovered === item
            ? themeColor("--accent", "#0f8f96")
            : themeColor("--border-strong", "#bbb");
        g.globalAlpha = hovered === item ? 1 : 0.4 * spread;
        g.lineWidth = hovered === item ? 1.6 : 0.8;
        g.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y);
        g.restore();

        /* ラベルは重なって読めなくなるので、選んだ 1 枚だけに出す */
        if (hovered === item) {
          renderer.label({ x: r.x + r.w, y: r.y }, item.def.layer, {
            color: themeColor("--accent", "#0f8f96"),
            dx: 6,
            dy: -6,
          });
        }
      }
    });

    renderer.view.tx = baseTx;
    renderer.view.ty = baseTy;

    for (const r of rows) {
      r.li.classList.toggle("is-hover", hovered === r.item);
      r.li.classList.toggle("is-off", !enabled.has(r.item.def.group));
    }

    info.set(
      hovered
        ? `${hovered.def.layer}\n${hovered.def.note}`
        : `レイヤー ${stack.length} 枚\n一覧にカーソルを乗せると、そのレイヤーだけが残ります。`
    );
  }

  onResize(draw);
  refit();

  note.textContent =
    "レイヤーを分ける基準は「別々に動かしたいかどうか」。" +
    "左右の目を分ければ片目つぶりができ、まとめてしまうとできません。";
});
