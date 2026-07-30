/* ==========================================================================
 * demos/face-parts.js — Lesson 07「目のパチパチ・眉・口」
 *
 * まばたきと口の開閉は、パラメータ 1 つに対してデフォーマ 1 つ。
 * プリセットボタンで「表情はパラメータの組み合わせでできている」ことを見せる。
 * ========================================================================== */

import { Loop } from "../l2d-lab.js";
import { FACE_BOUNDS, buildCharacter } from "../character.js";
import {
  button,
  checkbox,
  endButtonRow,
  mountCanvas,
  paramSlider,
  sectionTitle,
  themeColor,
} from "../ui.js";
import { boot, charTextures } from "./common.js";

/* 表情は「どのパラメータをいくつにするか」の組み合わせでしかない */
const PRESETS = {
  ふつう: {},
  笑顔: { ParamEyeLOpen: 0.35, ParamEyeROpen: 0.35, ParamMouthOpenY: 0.45, ParamMouthForm: 1, ParamBrowLY: 0.3, ParamBrowRY: 0.3 },
  驚き: { ParamEyeLOpen: 1, ParamEyeROpen: 1, ParamMouthOpenY: 0.9, ParamMouthForm: 0, ParamBrowLY: 1, ParamBrowRY: 1 },
  怒り: { ParamEyeLOpen: 0.8, ParamEyeROpen: 0.8, ParamMouthOpenY: 0.15, ParamMouthForm: -1, ParamBrowLY: -1, ParamBrowRY: -1 },
  "困り顔": { ParamEyeLOpen: 0.7, ParamEyeROpen: 0.7, ParamMouthOpenY: 0.1, ParamMouthForm: -0.7, ParamBrowLY: 0.8, ParamBrowRY: -0.2 },
  ウインク: { ParamEyeLOpen: 0, ParamEyeROpen: 1, ParamMouthOpenY: 0.3, ParamMouthForm: 1, ParamBrowLY: 0.4 },
};

const CONTROLS = [
  "ParamEyeLOpen",
  "ParamEyeROpen",
  "ParamEyeBallX",
  "ParamEyeBallY",
  "ParamBrowLY",
  "ParamBrowRY",
  "ParamMouthOpenY",
  "ParamMouthForm",
];

boot("face-parts", async ({ stage, side, note }) => {
  const tex = await charTextures();
  const { model, nodes, sync, auto } = buildCharacter(tex, { physics: false });

  const { renderer, refit, onResize } = mountCanvas(stage, FACE_BOUNDS, {
    maxHeight: 400,
  });

  let showDeformers = false;
  let autoBlink = false;

  sectionTitle(side, "表情プリセット");
  for (const [name, preset] of Object.entries(PRESETS)) {
    button(side, {
      label: name,
      onClick: () => {
        model.resetParams();
        for (const [id, v] of Object.entries(preset)) model.setParam(id, v);
        for (const s of sliders) s.follow();
        loop.request();
      },
    });
  }
  endButtonRow(side);

  sectionTitle(side, "パラメータ");
  const sliders = CONTROLS.map((id) =>
    paramSlider(side, model, id, { onInput: () => loop.request() })
  );

  sectionTitle(side, "表示・自動");
  checkbox(side, {
    label: "まばたきを自動で入れる",
    checked: autoBlink,
    onChange: (v) => {
      autoBlink = v;
      if (v) loop.play();
      else {
        loop.pause();
        model.setParam("ParamEyeLOpen", 1);
        model.setParam("ParamEyeROpen", 1);
        for (const s of sliders) s.follow();
        loop.request();
      }
    },
  });
  checkbox(side, {
    label: "デフォーマを重ねて表示",
    checked: showDeformers,
    onChange: (v) => {
      showDeformers = v;
      loop.request();
    },
  });

  const loop = new Loop((dt) => {
    if (autoBlink && dt > 0) {
      auto.update(dt, model.params);
      sliders[0].follow();
      sliders[1].follow();
    }
    model.update();
    sync();
    renderer.clear().drawModel(model);

    if (showDeformers) {
      const purple = themeColor("--purple", "#6b4ea8");
      for (const key of [
        "eyeLWarp",
        "eyeRWarp",
        "irisLWarp",
        "irisRWarp",
        "browLWarp",
        "browRWarp",
        "mouthWarp",
      ]) {
        renderer.drawWarpGrid(nodes[key], { color: purple, handle: 3 });
      }
    }
  });

  onResize(() => loop.request());
  refit();

  note.textContent =
    "「表情」という機能はありません。目・眉・口のパラメータを組み合わせた結果が" +
    "表情に見えるだけです。プリセットを押して、どのスライダーが動いたか見てください。";
});
