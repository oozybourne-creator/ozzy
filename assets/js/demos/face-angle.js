/* ==========================================================================
 * demos/face-angle.js — Lesson 08「顔の角度 XYZ」
 *
 * 顔の角度がいちばん難しいのは「輪郭とパーツの動き量が違う」から。
 * ガイド線とゴースト（正面の形）を重ねて、ズレの正体を見せる。
 * ========================================================================== */

import { Loop } from "../l2d-lab.js";
import { FACE_BOUNDS, buildCharacter } from "../character.js";
import {
  button,
  checkbox,
  mountCanvas,
  paramSlider,
  readout,
  sectionTitle,
  themeColor,
} from "../ui.js";
import { boot, charTextures } from "./common.js";

boot("face-angle", async ({ stage, side, note }) => {
  const tex = await charTextures();
  const { model, nodes, sync } = buildCharacter(tex, { physics: false });

  const { renderer, refit, onResize } = mountCanvas(stage, FACE_BOUNDS, {
    maxHeight: 400,
  });

  let showGuides = true;
  let showGhost = false;
  let showDeformers = false;
  let t = 0;
  let mode = null; /* 'x' | 'y' | 'z' | 'round' | null */

  sectionTitle(side, "パラメータ");
  const sliders = ["ParamAngleX", "ParamAngleY", "ParamAngleZ"].map((id) =>
    paramSlider(side, model, id, {
      onInput: () => {
        mode = null;
        loop.request();
      },
    })
  );

  sectionTitle(side, "自動で振る");
  const autoBtns = [
    ["x", "X（左右）"],
    ["y", "Y（上下）"],
    ["z", "Z（かしげ）"],
    ["round", "ぐるっと"],
  ].map(([key, label]) =>
    button(side, {
      label,
      pressed: false,
      onClick: () => {
        mode = mode === key ? null : key;
        t = 0;
        autoBtns.forEach((b, i) =>
          b.setAttribute("aria-pressed", String(["x", "y", "z", "round"][i] === mode))
        );
        if (mode) loop.play();
        else {
          loop.pause();
          model.resetParams();
          for (const s of sliders) s.follow();
          loop.request();
        }
      },
    })
  );

  sectionTitle(side, "確かめる");
  checkbox(side, {
    label: "ガイド線（顔の中心・目の高さ）",
    checked: showGuides,
    onChange: (v) => {
      showGuides = v;
      loop.request();
    },
  });
  checkbox(side, {
    label: "正面の形をゴーストで重ねる",
    checked: showGhost,
    onChange: (v) => {
      showGhost = v;
      loop.request();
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

  const info = readout(side);

  const loop = new Loop((dt) => {
    if (mode && dt > 0) {
      t += dt;
      if (mode === "x") model.setParam("ParamAngleX", Math.sin(t * 1.1) * 30);
      if (mode === "y") model.setParam("ParamAngleY", Math.sin(t * 1.1) * 30);
      if (mode === "z") model.setParam("ParamAngleZ", Math.sin(t * 1.1) * 30);
      if (mode === "round") {
        model.setParam("ParamAngleX", Math.cos(t * 0.9) * 28);
        model.setParam("ParamAngleY", Math.sin(t * 0.9) * 24);
        model.setParam("ParamAngleZ", Math.sin(t * 0.45) * 16);
      }
      for (const s of sliders) s.follow();
    }

    model.update();
    sync();
    renderer.clear();

    if (showGhost) {
      const saved = ["ParamAngleX", "ParamAngleY", "ParamAngleZ"].map(
        (id) => model.param(id).value
      );
      model.resetParams();
      model.update();
      for (const m of model.meshes) {
        const keep = m.opacity;
        m.opacity = 0.16;
        renderer.drawMesh(m);
        m.opacity = keep;
      }
      ["ParamAngleX", "ParamAngleY", "ParamAngleZ"].forEach((id, i) =>
        model.setParam(id, saved[i])
      );
      model.update();
      sync();
    }

    renderer.drawModel(model);

    if (showGuides) {
      const faint = themeColor("--text-faint", "#999");
      const accent = themeColor("--accent", "#0f8f96");
      /* 顔の中心線：鼻と口の中心を通る線。左右のパーツが均等に離れているか */
      const nose = model.meshes.find((m) => m.name === "顔_鼻");
      if (nose) {
        /* 顔面デフォーマの矩形内におさまる範囲で線を引く */
        const top = nose.toModel({ x: 210, y: 160 });
        const bottom = nose.toModel({ x: 210, y: 276 });
        renderer.guideLine(top, bottom, { color: accent, dash: [5, 4] });
      }
      /* 目の高さ：左右の瞳の中心を結ぶ線。傾きが顔の傾きと合っているか */
      const irisL = model.meshes.find((m) => m.name === "目_瞳_左");
      const irisR = model.meshes.find((m) => m.name === "目_瞳_右");
      if (irisL && irisR) {
        const a = irisL.toModel({ x: 174, y: 205 });
        const b = irisR.toModel({ x: 246, y: 205 });
        renderer.guideLine(a, b, { color: faint, dash: [4, 4] });
      }
    }

    if (showDeformers) {
      renderer.drawWarpGrid(nodes.headWarp, {
        color: themeColor("--purple", "#6b4ea8"),
        handle: 4,
        showBase: true,
      });
      renderer.drawWarpGrid(nodes.faceWarp, {
        color: themeColor("--accent", "#0f8f96"),
        handle: 3.5,
      });
      renderer.drawRotationHandle(nodes.headRot, {
        color: themeColor("--warn", "#b26a00"),
        radius: 36,
      });
    }

    const x = model.param("ParamAngleX").value;
    const y = model.param("ParamAngleY").value;
    const z = model.param("ParamAngleZ").value;
    info.set(
      `ParamAngleX ${x.toFixed(0).padStart(4)}\n` +
        `ParamAngleY ${y.toFixed(0).padStart(4)}\n` +
        `ParamAngleZ ${z.toFixed(0).padStart(4)}\n` +
        `\n輪郭より顔パーツを大きく動かすと\n立体的に見えます`
    );
  });

  onResize(() => loop.request());
  refit();

  note.textContent =
    "「デフォーマを重ねて表示」を入れてから X を動かしてください。紫（頭全体）より" +
    "緑（顔面）のほうが大きく動いています。この差が立体感の正体です。";
});
