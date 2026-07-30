/* ==========================================================================
 * demos/body.js — Lesson 09「髪・体・呼吸」
 *
 * 呼吸は「動かしすぎない」のがコツ。
 * 倍率スライダーで、控えめな呼吸とやりすぎな呼吸を並べて体感する。
 * ========================================================================== */

import { Loop } from "../l2d-lab.js";
import { CHAR_BOUNDS, buildCharacter } from "../character.js";
import {
  button,
  checkbox,
  mountCanvas,
  paramSlider,
  readout,
  sectionTitle,
  slider,
  themeColor,
} from "../ui.js";
import { boot, charTextures } from "./common.js";

boot("body", async ({ stage, side, note }) => {
  const tex = await charTextures();
  const { model, nodes, sync, auto } = buildCharacter(tex, { physics: false });

  const { renderer, refit, onResize } = mountCanvas(stage, CHAR_BOUNDS, {
    maxHeight: 460,
  });

  let autoBreath = true;
  let showDeformers = false;
  /* 呼吸の見た目の強さ。1.0 が推奨、上げるとすぐ不自然になる */
  let breathGain = 1;

  sectionTitle(side, "パラメータ");
  const sliders = [
    "ParamBodyAngleX",
    "ParamBodyAngleZ",
    "ParamBreath",
    "ParamAngleX",
    "ParamAngleZ",
  ].map((id) => paramSlider(side, model, id, { onInput: () => loop.request() }));

  sectionTitle(side, "呼吸");
  checkbox(side, {
    label: "呼吸を自動で動かす",
    checked: autoBreath,
    onChange: (v) => {
      autoBreath = v;
      if (v) loop.play();
      else {
        loop.pause();
        model.setParam("ParamBreath", 0);
        for (const s of sliders) s.follow();
        loop.request();
      }
    },
  });
  slider(side, {
    label: "呼吸の大きさ",
    min: 0,
    max: 4,
    step: 0.1,
    value: 1,
    format: (v) => `${v.toFixed(1)} 倍`,
    onInput: (v) => {
      breathGain = v;
      gainDirty = true;
      loop.request();
    },
  });
  slider(side, {
    label: "呼吸の周期",
    min: 1.5,
    max: 6,
    step: 0.1,
    value: 3.4,
    format: (v) => `${v.toFixed(1)} 秒`,
    onInput: (v) => {
      auto.breathCycle = v;
    },
  });

  sectionTitle(side, "表示");
  checkbox(side, {
    label: "デフォーマを重ねて表示",
    checked: showDeformers,
    onChange: (v) => {
      showDeformers = v;
      loop.request();
    },
  });
  button(side, {
    label: "リセット",
    onClick: () => {
      model.resetParams();
      for (const s of sliders) s.follow();
      loop.request();
    },
  });

  const info = readout(side);

  /* 「呼吸の大きさ」は、ParamBreath=1 のときのキーフォームそのものを
     作り直して反映する。実際の Cubism でもキーの形を描き直すのが正攻法。 */
  const breathBinding = nodes.bodyWarp.bindings.find(
    (b) => b.paramId === "ParamBreath"
  );
  let gainDirty = true;

  function rebuildBreathKey() {
    if (!breathBinding) return;
    const key = breathBinding.keys[breathBinding.keys.length - 1];
    delete key.points; /* 焼き付けたキャッシュを捨てて作り直させる */
    key.fn = (p, c) => ({
      x: 210 + (p.x - 210) * (1 + 0.012 * breathGain * (1 - c.v)),
      y: p.y - 3.5 * breathGain * (1 - c.v),
    });
    gainDirty = false;
  }

  const loop = new Loop((dt) => {
    if (autoBreath && dt > 0) {
      auto.update(dt, model.params);
      sliders[2].follow();
    }
    if (gainDirty) rebuildBreathKey();

    model.update();
    sync();
    renderer.clear().drawModel(model);

    if (showDeformers) {
      renderer.drawWarpGrid(nodes.bodyWarp, {
        color: themeColor("--purple", "#6b4ea8"),
        handle: 4,
        showBase: true,
      });
      renderer.drawRotationHandle(nodes.bodyRot, {
        color: themeColor("--warn", "#b26a00"),
        radius: 40,
      });
    }

    const b = model.param("ParamBreath").value;
    info.set(
      `ParamBreath ${b.toFixed(2)}\n` +
        `見た目の倍率 ${breathGain.toFixed(1)}\n` +
        `周期 ${auto.breathCycle.toFixed(1)} 秒\n` +
        (breathGain > 2
          ? "\n動かしすぎです。呼吸は\n「言われないと気づかない」量が正解。"
          : "\nこのくらいが自然です。")
    );
  });

  onResize(() => loop.request());
  refit();
  loop.play();

  note.textContent =
    "呼吸の大きさを 3 倍にしてみてください。すぐに「息を切らしている人」に" +
    "見えてしまいます。控えめな量を守るのが、生きている感じを出すコツです。";
});
