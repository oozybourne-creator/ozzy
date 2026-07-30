/* ==========================================================================
 * demos/showcase.js — 完成イメージのデモ（トップページ・Lesson 00）
 *
 * 呼吸・まばたき・物理演算をぜんぶ動かした状態。
 * キャンバスの上でポインタを動かすと視線と首がついてくる。
 * これがトラッキングで動いているときの「生きてる感」の正体。
 * ========================================================================== */

import { Loop, clamp, lerp } from "../l2d-lab.js";
import { CHAR_BOUNDS, buildCharacter } from "../character.js";
import { button, checkbox, mountCanvas, readout, sectionTitle } from "../ui.js";
import { boot, charTextures } from "./common.js";

boot("showcase", async ({ stage, side, note }) => {
  const tex = await charTextures();
  const { model, sync, auto, rig } = buildCharacter(tex);

  const { canvas, renderer, refit, onResize } = mountCanvas(stage, CHAR_BOUNDS, {
    maxHeight: 460,
  });

  /* 追いかける目標値。実際の値はここへ滑らかに近づける */
  const target = { x: 0, y: 0 };
  let follow = true;
  let useAuto = true;
  let usePhysics = true;

  sectionTitle(side, "動かす");
  checkbox(side, {
    label: "ポインタを追いかける",
    checked: follow,
    onChange: (v) => {
      follow = v;
      if (!v) {
        target.x = 0;
        target.y = 0;
      }
    },
  });
  checkbox(side, {
    label: "呼吸・まばたき（自動モーション）",
    checked: useAuto,
    onChange: (v) => {
      useAuto = v;
      if (!v) {
        model.setParam("ParamBreath", 0);
        model.setParam("ParamEyeLOpen", 1);
        model.setParam("ParamEyeROpen", 1);
      }
    },
  });
  checkbox(side, {
    label: "髪の物理演算",
    checked: usePhysics,
    onChange: (v) => {
      usePhysics = v;
      if (!v) {
        for (const id of ["ParamHairFront", "ParamHairSide", "ParamHairBack"]) {
          model.setParam(id, 0);
        }
        if (rig) rig.reset();
      }
    },
  });

  button(side, {
    label: "首を大きく振る",
    primary: true,
    onClick: () => {
      shakeT = 0;
    },
  });

  let shakeT = -1;

  sectionTitle(side, "パラメータの中身");
  const info = readout(side);

  /* --- ポインタ追従 --- */
  const onPointer = (ev) => {
    if (!follow) return;
    const r = canvas.getBoundingClientRect();
    target.x = clamp(((ev.clientX - r.left) / r.width) * 2 - 1, -1, 1);
    target.y = clamp(((ev.clientY - r.top) / r.height) * 2 - 1, -1, 1);
  };
  canvas.addEventListener("pointermove", onPointer);
  canvas.addEventListener("pointerleave", () => {
    target.x = 0;
    target.y = 0;
  });

  /* --- ループ --- */
  const loop = new Loop((dt) => {
    if (shakeT >= 0) {
      shakeT += dt;
      target.x = Math.sin(shakeT * 5.2) * Math.max(0, 1 - shakeT / 1.6);
      if (shakeT > 1.6) {
        shakeT = -1;
        target.x = 0;
      }
    }

    /* 目標へ滑らかに寄せる（トラッキングの平滑化と同じ考え方） */
    const k = 1 - Math.pow(0.001, dt || 0.016);
    const ax = model.param("ParamAngleX");
    const ay = model.param("ParamAngleY");
    const bz = model.param("ParamBodyAngleZ");
    ax.set(lerp(ax.value, target.x * 30, k));
    ay.set(lerp(ay.value, -target.y * 26, k));
    bz.set(lerp(bz.value, target.x * 5, k));
    model.setParam("ParamEyeBallX", target.x);
    model.setParam("ParamEyeBallY", -target.y);
    model.setParam("ParamAngleZ", ax.value * 0.35);

    if (useAuto) auto.update(dt, model.params);
    if (usePhysics) model.stepPhysics(dt);

    model.update();
    sync();
    renderer.clear().drawModel(model);

    info.set(
      `ParamAngleX  ${ax.value.toFixed(1).padStart(6)}\n` +
        `ParamAngleY  ${ay.value.toFixed(1).padStart(6)}\n` +
        `ParamHairSide ${model
          .param("ParamHairSide")
          .value.toFixed(2)
          .padStart(5)}`
    );
  });

  onResize(() => loop.request());
  refit();
  loop.play();

  /* 画面外では止めて、無駄に回さない */
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) loop.play();
          else loop.pause();
        }
      },
      { rootMargin: "80px" }
    ).observe(canvas);
  }

  note.textContent =
    "キャンバスの上でポインタを動かしてみてください。首・視線・体の傾き・髪の揺れが" +
    "連動します。この講座のゴールは、これを自分の絵で作って書き出すことです。";
});
