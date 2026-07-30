/* ==========================================================================
 * demos/keyform.js — Lesson 05「パラメータとキーフォーム」
 *
 * 同じ「顔を左右に振る」動きを、キー 3 点と 2 点で作り比べる。
 * 2 点だけだと真ん中（0）が両端の平均になり、顔が平たく潰れる。
 * これが「3 点キーで作れ」と言われる理由。
 * ========================================================================== */

import { ArtMesh, Loop, Model, WarpDeformer } from "../l2d-lab.js";
import { PART_DEFS } from "../character.js";
import {
  button,
  checkbox,
  el,
  endButtonRow,
  mountCanvas,
  paramSlider,
  readout,
  sectionTitle,
  themeColor,
} from "../ui.js";
import { boot, charTextures } from "./common.js";

const BOUNDS = { x: 80, y: 60, w: 260, h: 270 };

boot("keyform", async ({ stage, side, note }) => {
  const tex = await charTextures();

  const model = new Model();
  model.addParam({
    id: "ParamAngleX",
    label: "顔を左右に振る",
    min: -30,
    max: 30,
    def: 0,
    step: 1,
  });

  const head = new ArtMesh({
    name: "顔_ベース",
    rect: PART_DEFS.head.rect,
    texture: tex.head,
    cols: 7,
    rows: 7,
  });
  const warp = new WarpDeformer({
    name: "ワープ_頭",
    rect: { x: 104, y: 88, w: 212, h: 228 },
    cols: 4,
    rows: 4,
  });
  model.root.add(warp);
  warp.add(head);
  model.register(model.root);

  /* 左右に振ったときの形（本番のリグと同じ考え方） */
  const turn = (dir) => (p, c) => {
    const wY = Math.pow(1 - c.v, 0.85);
    return { x: 210 + (p.x - 210) * (1 - 0.1 * wY) + 24 * dir * wY, y: p.y };
  };

  const KEY_SETS = {
    three: {
      label: "キー 3 点",
      keys: [{ v: -30, fn: turn(-1) }, { v: 0 }, { v: 30, fn: turn(1) }],
      values: [-30, 0, 30],
    },
    two: {
      label: "キー 2 点",
      keys: [
        { v: -30, fn: turn(-1) },
        { v: 30, fn: turn(1) },
      ],
      values: [-30, 30],
    },
  };

  let mode = "three";

  function applyKeySet(which = mode) {
    warp.bindings.length = 0;
    /* fn から作った形はキーに焼き付けられるので、切り替えのたびに作り直す */
    warp.bind(
      "ParamAngleX",
      KEY_SETS[which].keys.map((k) => ({ v: k.v, fn: k.fn }))
    );
  }
  applyKeySet();

  const { renderer, refit, onResize } = mountCanvas(stage, BOUNDS, {
    maxHeight: 340,
  });

  /* --- コントロール --- */
  sectionTitle(side, "キーの置き方");
  const modeBtns = Object.entries(KEY_SETS).map(([key, set]) =>
    button(side, {
      label: set.label,
      pressed: key === mode,
      onClick: () => {
        mode = key;
        modeBtns.forEach((b, i) =>
          b.setAttribute(
            "aria-pressed",
            String(Object.keys(KEY_SETS)[i] === mode)
          )
        );
        applyKeySet();
        draw();
      },
    })
  );
  endButtonRow(side);

  sectionTitle(side, "パラメータ");
  const paramCtl = paramSlider(side, model, "ParamAngleX", {
    onInput: () => loop.request(),
  });

  /* キーの位置と現在値を示す帯 */
  const strip = el("canvas", { class: "keyform-strip" });
  strip.style.width = "100%";
  strip.style.height = "44px";
  side.append(strip);

  sectionTitle(side, "表示");
  let showGhost = true;
  checkbox(side, {
    label: "正しい形（3 点キー）を薄く重ねる",
    checked: showGhost,
    onChange: (v) => {
      showGhost = v;
      draw();
    },
  });

  let t = 0;
  const playBtn = button(side, {
    label: "▶ 往復させる",
    primary: true,
    onClick: (btn) => {
      const playing = loop.toggle();
      btn.innerHTML = playing ? "⏸ 止める" : "▶ 往復させる";
    },
  });

  const info = readout(side);

  /* --- 描画 --- */
  const loop = new Loop((dt) => {
    if (dt > 0) {
      t += dt;
      model.setParam("ParamAngleX", Math.sin(t * 1.3) * 30);
      paramCtl.follow();
    }
    draw();
  });

  function draw() {
    const param = model.param("ParamAngleX");
    const set = KEY_SETS[mode];

    renderer.clear();

    /* 2 点キーのときは「3 点キーならこうなるはず」の形を薄く重ねる。
       ズレがそのまま「2 点キーで失われる情報」になる。 */
    if (showGhost && mode === "two") {
      applyKeySet("three");
      model.update();
      head.opacity = 0.22;
      renderer.drawMesh(head);
      head.opacity = 1;
      applyKeySet("two");
    }

    model.update();
    renderer.drawModel(model);
    renderer.drawWarpGrid(warp, {
      color: themeColor("--purple", "#6b4ea8"),
      handle: 4,
    });

    drawStrip(set, param);

    const between =
      set.values.length === 2
        ? "−30 と +30 のちょうど平均"
        : param.value === 0
        ? "0 のキーそのまま"
        : "隣り合う 2 つのキーの間";
    info.set(
      `キー ${set.values.length} 点: ${set.values.join(" / ")}\n` +
        `現在値 ${param.value.toFixed(0)}\n` +
        `いまの形 = ${between}`
    );
    note.textContent =
      mode === "two"
        ? "スライダーを 0 に戻してください。顔が横に潰れています。両端の平均をとっただけなので、正面の形がどこにも定義されていないからです。"
        : "0 のキーに「正面の形」を置いてあるので、どこを通っても顔の形が保たれます。";
  }

  /* キーフォーム帯の描画 */
  function drawStrip(set, param) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = strip.clientWidth || 200;
    const h = 44;
    strip.width = Math.round(w * dpr);
    strip.height = Math.round(h * dpr);
    const g = strip.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);

    const pad = 10;
    const xOf = (v) => pad + ((v - param.min) / (param.max - param.min)) * (w - pad * 2);
    const midY = 24;

    g.strokeStyle = themeColor("--border-strong", "#bbb");
    g.lineWidth = 2;
    g.beginPath();
    g.moveTo(pad, midY);
    g.lineTo(w - pad, midY);
    g.stroke();

    /* キー（ひし形） */
    for (const v of set.values) {
      const x = xOf(v);
      g.fillStyle = themeColor("--purple", "#6b4ea8");
      g.beginPath();
      g.moveTo(x, midY - 7);
      g.lineTo(x + 6, midY);
      g.lineTo(x, midY + 7);
      g.lineTo(x - 6, midY);
      g.closePath();
      g.fill();
      g.fillStyle = themeColor("--text-muted", "#777");
      g.font = '600 10px "Hiragino Kaku Gothic ProN", "Noto Sans JP", sans-serif';
      g.textAlign = "center";
      g.fillText(String(v), x, midY + 20);
    }

    /* 現在位置 */
    const cx = xOf(param.value);
    g.strokeStyle = themeColor("--accent", "#0f8f96");
    g.lineWidth = 2;
    g.beginPath();
    g.moveTo(cx, 4);
    g.lineTo(cx, midY + 8);
    g.stroke();
    g.fillStyle = themeColor("--accent", "#0f8f96");
    g.beginPath();
    g.arc(cx, 5, 3.5, 0, Math.PI * 2);
    g.fill();
  }

  onResize(draw);
  refit();
});
