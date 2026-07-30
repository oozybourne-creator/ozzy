/* ==========================================================================
 * demos/shapes.js — Lesson 02「図形だけで動かす」
 *
 * 丸と四角しかないモデルでも、回転デフォーマ 1 つとワープデフォーマ 1 つで
 * 「首をかしげる・顔を振る・口を開ける」が成立する。
 * ここで覚えることは、そのまま本番のキャラクターでも同じ。
 * ========================================================================== */

import { Loop } from "../l2d-lab.js";
import { SHAPE_BOUNDS, buildShapeFigure } from "../character.js";
import {
  button,
  checkbox,
  mountCanvas,
  paramSlider,
  sectionTitle,
  themeColor,
  tree,
} from "../ui.js";
import { boot, shapeTextures } from "./common.js";

boot("shapes", async ({ stage, side, note }) => {
  const tex = await shapeTextures();
  const { model, nodes } = buildShapeFigure(tex);

  const { renderer, refit, onResize } = mountCanvas(stage, SHAPE_BOUNDS, {
    maxHeight: 360,
  });

  let showDeformers = true;
  let t = 0;

  const loop = new Loop((dt) => {
    if (dt > 0) {
      /* 自動再生：首をかしげながら顔を振り、ときどき口を開ける */
      t += dt;
      model.setParam("ParamAngleZ", Math.sin(t * 1.1) * 22);
      model.setParam("ParamAngleX", Math.sin(t * 0.7) * 26);
      model.setParam(
        "ParamMouthOpenY",
        Math.max(0, Math.sin(t * 2.3)) * 0.9
      );
      for (const s of sliders) s.follow();
    }
    draw();
  });

  /* --- コントロール --- */
  sectionTitle(side, "パラメータ");
  const sliders = [
    paramSlider(side, model, "ParamAngleZ", { onInput: () => request() }),
    paramSlider(side, model, "ParamAngleX", { onInput: () => request() }),
    paramSlider(side, model, "ParamMouthOpenY", { onInput: () => request() }),
  ];

  sectionTitle(side, "表示");
  checkbox(side, {
    label: "デフォーマを重ねて表示",
    checked: showDeformers,
    onChange: (v) => {
      showDeformers = v;
      request();
    },
  });

  const playBtn = button(side, {
    label: "▶ 自動で動かす",
    primary: true,
    onClick: (btn) => {
      const playing = loop.toggle();
      btn.innerHTML = playing ? "⏸ 止める" : "▶ 自動で動かす";
    },
  });
  button(side, {
    label: "リセット",
    onClick: () => {
      loop.pause();
      playBtn.innerHTML = "▶ 自動で動かす";
      t = 0;
      model.resetParams();
      for (const s of sliders) s.follow();
      request();
    },
  });

  sectionTitle(side, "デフォーマ階層");
  const treeView = tree(side);

  /* --- 描画 --- */
  function draw() {
    model.update();
    renderer.clear().drawModel(model);
    if (showDeformers) {
      renderer.drawWarpGrid(nodes.headWarp, {
        color: themeColor("--purple", "#6b4ea8"),
        handle: 4,
        showBase: true,
      });
      renderer.drawWarpGrid(nodes.mouthWarp, {
        color: themeColor("--purple", "#6b4ea8"),
        handle: 3.5,
      });
      renderer.drawRotationHandle(nodes.neckRot, {
        color: themeColor("--warn", "#b26a00"),
        radius: 30,
      });
    }
    treeView.set(model.treeHtml());
  }

  const request = () => loop.request();

  onResize(draw);
  refit();

  note.textContent =
    "紫がワープデフォーマの格子、オレンジが回転デフォーマの基準点。" +
    "この 2 つだけで首の動きは作れる。";
});
