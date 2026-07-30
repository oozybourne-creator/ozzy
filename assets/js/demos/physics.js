/* ==========================================================================
 * demos/physics.js — Lesson 10「物理演算（揺れもの）」
 *
 * 物理演算は魔法ではなく「入力パラメータ → 振り子 → 出力パラメータ」。
 * 入力（首の角度）と出力（髪）を時系列グラフで並べると、
 *   ・遅れて追いかける
 *   ・行き過ぎて揺り戻す
 *   ・減衰を上げると素直になり、下げると暴れる
 * が一目で分かる。
 * ========================================================================== */

import { Loop, PendulumRig } from "../l2d-lab.js";
import { CHAR_BOUNDS, buildCharacter } from "../character.js";
import {
  button,
  checkbox,
  drawHistoryGraph,
  el,
  endButtonRow,
  mountCanvas,
  paramSlider,
  readout,
  sectionTitle,
  slider,
  themeColor,
} from "../ui.js";
import { boot, charTextures } from "./common.js";

const OUT_PARAMS = ["ParamHairFront", "ParamHairSide", "ParamHairBack"];

boot("physics", async ({ stage, side, note }) => {
  const tex = await charTextures();
  const { model, sync } = buildCharacter(tex, { physics: false });

  const { renderer, refit, onResize } = mountCanvas(stage, CHAR_BOUNDS, {
    maxHeight: 440,
  });

  /* このデモでは入力を首の角度 X だけに絞って、因果関係を分かりやすくする */
  let rig = null;
  let segments = 2;
  let freq = 1.25;
  let zeta = 0.3;
  let strength = 0.95;

  function rebuildRig() {
    model.physics.length = 0;
    for (const id of OUT_PARAMS) model.setParam(id, 0);
    rig = model.addPhysics(
      new PendulumRig({
        input: "ParamAngleX",
        outputs: OUT_PARAMS.slice(0, segments),
        freq,
        zeta,
        strength,
      })
    );
  }
  rebuildRig();

  let driving = true;
  let t = 0;

  /* --- コントロール --- */
  sectionTitle(side, "入力（首を振る）");
  const angleCtl = paramSlider(side, model, "ParamAngleX", {
    onInput: () => {
      driving = false;
      autoBox.checked = false;
    },
  });
  const autoBox = checkbox(side, {
    label: "自動で首を振る",
    checked: true,
    onChange: (v) => {
      driving = v;
      if (v) t = 0;
    },
  });

  sectionTitle(side, "物理演算の設定");
  const freqCtl = slider(side, {
    label: "揺れの速さ（freq）",
    min: 0.3,
    max: 3,
    step: 0.05,
    value: freq,
    format: (v) => `${v.toFixed(2)} Hz`,
    onInput: (v) => {
      freq = v;
      rig.freq = v;
    },
  });
  const zetaCtl = slider(side, {
    label: "減衰（zeta）",
    min: 0.05,
    max: 1.2,
    step: 0.01,
    value: zeta,
    format: (v) => v.toFixed(2),
    onInput: (v) => {
      zeta = v;
      rig.zeta = v;
    },
  });
  const strengthCtl = slider(side, {
    label: "揺れの大きさ",
    min: 0,
    max: 1.6,
    step: 0.01,
    value: strength,
    format: (v) => v.toFixed(2),
    onInput: (v) => {
      strength = v;
      rig.strength = v;
    },
  });
  const segCtl = slider(side, {
    label: "振り子の段数",
    min: 1,
    max: 3,
    step: 1,
    value: segments,
    format: (v) => `${v} 段`,
    onInput: (v) => {
      segments = v;
      rebuildRig();
    },
  });

  sectionTitle(side, "プリセット");
  const PRESETS = {
    自然: { freq: 1.25, zeta: 0.3, strength: 0.95, segments: 2 },
    暴れすぎ: { freq: 2.2, zeta: 0.06, strength: 1.5, segments: 3 },
    硬すぎ: { freq: 2.8, zeta: 1.1, strength: 0.4, segments: 1 },
    重すぎ: { freq: 0.45, zeta: 0.5, strength: 1.2, segments: 2 },
  };
  for (const [name, p] of Object.entries(PRESETS)) {
    button(side, {
      label: name,
      onClick: () => {
        ({ freq, zeta, strength, segments } = p);
        freqCtl.set(freq);
        zetaCtl.set(zeta);
        strengthCtl.set(strength);
        segCtl.set(segments);
        rebuildRig();
      },
    });
  }
  endButtonRow(side);

  /* --- グラフ --- */
  const graph = el("canvas");
  graph.style.width = "100%";
  graph.style.height = "90px";
  sectionTitle(side, "入力と出力の時間変化");
  side.append(graph);

  const info = readout(side);

  /* --- ループ --- */
  const loop = new Loop((dt) => {
    if (driving && dt > 0) {
      t += dt;
      /* 一定周期で首を振り、たまに急に止める（揺り戻しが見えるように） */
      const phase = t % 6;
      const v = phase < 4 ? Math.sin(t * 1.6) * 30 : 0;
      model.setParam("ParamAngleX", v);
      angleCtl.follow();
    }

    model.stepPhysics(dt);
    model.setParam("ParamAngleZ", model.param("ParamAngleX").value * 0.3);
    model.update();
    sync();
    renderer.clear().drawModel(model);

    drawGraph();

    const outs = OUT_PARAMS.slice(0, segments)
      .map((id) => `${id.replace("Param", "")} ${model.param(id).value.toFixed(2)}`)
      .join("\n");
    info.set(
      `入力 ParamAngleX ${model.param("ParamAngleX").value.toFixed(0)}\n` +
        `↓ 振り子 ${segments} 段\n${outs}\n\n` +
        (zeta < 0.15
          ? "減衰が小さすぎます。いつまでも揺れ続けます。"
          : zeta > 0.9
          ? "減衰が大きすぎます。揺れものらしさが消えます。"
          : "この辺りが自然な範囲です。")
    );
  });

  function drawGraph() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = graph.clientWidth || 200;
    const h = 90;
    graph.width = Math.round(w * dpr);
    graph.height = Math.round(h * dpr);
    const g = graph.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    if (!rig) return;
    drawHistoryGraph(
      g,
      { x: 0, y: 0, w, h },
      [
        {
          data: rig.history.map((p) => p[0]),
          capacity: rig.historyMax,
          color: themeColor("--text-muted", "#777"),
          label: "入力（首）",
        },
        {
          data: rig.history.map((p) => p[1]),
          capacity: rig.historyMax,
          color: themeColor("--accent", "#0f8f96"),
          label: "出力（髪）",
        },
      ]
    );
  }

  onResize(() => loop.request());
  refit();
  loop.play();

  note.textContent =
    "グレーが入力（首の角度）、緑が出力（髪の揺れ）。緑が遅れて追いかけ、" +
    "行き過ぎて戻ってくるのが分かります。「暴れすぎ」プリセットも試してください。";
});
