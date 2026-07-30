/* ==========================================================================
 * character.js — 練習用キャラクター「ナギ」のパーツとリグ
 *
 * すべて自作のオリジナルデザイン。パーツは SVG 文字列で持ち、
 * l2d-lab.js の loadParts() でテクスチャ化して使う。
 *
 * ここでのパーツ分けは、そのまま Lesson 06「PSD のレイヤー分け」の
 * 教材データにもなっている（PART_DEFS の layer / note を参照）。
 * ========================================================================== */

import {
  ArtMesh,
  AutoMotion,
  Model,
  PendulumRig,
  RotationDeformer,
  WarpDeformer,
  clamp,
  deg,
} from "./l2d-lab.js";

/* --- 配色 ---------------------------------------------------------------- */

export const C = {
  skin: "#ffe1d2",
  skinShade: "#f2c1af",
  skinLine: "#d99f8c",
  hair: "#4f4463",
  hairShade: "#3c3350",
  hairLight: "#6f6089",
  lash: "#2c2733",
  white: "#fffdfb",
  whiteShade: "#ccd7de",
  iris: "#39a3ab",
  irisDeep: "#1d666e",
  irisCore: "#123f45",
  mouth: "#f0a09a",
  mouthIn: "#b8534f",
  blush: "#f5a49e",
  cloth: "#5c7f8d",
  clothDark: "#486976",
  collar: "#eef3f4",
  tie: "#d9756c",
  brow: "#5a4960",
};

/* --- パーツ定義 ---------------------------------------------------------- */
/* rect はモデル座標での配置。SVG はその大きさのローカル座標で描く。
   z は描画順（小さいほど奥）。layer は PSD でのレイヤー名の例。         */

export const PART_DEFS = {
  hairBack: {
    z: 0,
    layer: "髪_後",
    group: "髪",
    note: "頭の後ろの塊。頭より広めに描いて、動いても隙間が出ないようにする。",
    rect: { x: 100, y: 80, w: 220, h: 230 },
    svg: `
      <path d="M110 3 C170 3 217 50 217 114 L217 200 C217 216 205 227 189 227
               L31 227 C15 227 3 216 3 200 L3 114 C3 50 50 3 110 3 Z"
            fill="${C.hairShade}"/>
      <path d="M110 3 C170 3 217 50 217 114 L217 152 C199 121 159 101 110 101
               C61 101 21 121 3 152 L3 114 C3 50 50 3 110 3 Z"
            fill="${C.hair}" opacity=".6"/>`,
  },

  ahoge: {
    z: 4,
    layer: "髪_アホ毛",
    group: "髪",
    note: "揺れものの練習に最適。頭とは別パーツにしておく。",
    rect: { x: 196, y: 50, w: 70, h: 60 },
    svg: `
      <path d="M3 57 C12 36 28 17 50 6 C61 1 68 6 65 15 C60 32 45 47 27 57 Z"
            fill="${C.hair}"/>
      <path d="M9 52 C17 35 30 21 47 12 C54 9 58 11 56 16 C51 29 39 41 24 50 Z"
            fill="${C.hairLight}" opacity=".45"/>`,
  },

  neck: {
    z: 8,
    layer: "首",
    group: "体",
    note: "顔を上下に向けると見える範囲が変わる。頭に隠れる部分まで描く。",
    rect: { x: 188, y: 280, w: 44, h: 50 },
    svg: `
      <path d="M7 0 L37 0 L37 32 C37 43 30 49 22 49 C14 49 7 43 7 32 Z"
            fill="${C.skin}"/>
      <path d="M7 0 L37 0 L37 13 C30 18 14 18 7 13 Z"
            fill="${C.skinShade}" opacity=".75"/>`,
  },

  body: {
    z: 10,
    layer: "体",
    group: "体",
    note: "呼吸と体の角度で動く土台。肩のラインが命。",
    rect: { x: 104, y: 300, w: 212, h: 220 },
    svg: `
      <path d="M106 2 C118 2 128 9 132 21 L140 44 C172 54 196 76 204 108
               L208 218 L4 218 L8 108 C16 76 40 54 72 44 L80 21
               C84 9 94 2 106 2 Z"
            fill="${C.cloth}"/>
      <path d="M8 108 C16 76 40 54 72 44 L78 56 C50 66 28 86 20 114 L18 218
               L4 218 Z" fill="${C.clothDark}" opacity=".5"/>
      <path d="M106 2 C118 2 128 9 132 21 L140 44 C130 52 119 58 106 58
               C93 58 82 52 72 44 L80 21 C84 9 94 2 106 2 Z"
            fill="${C.collar}"/>
      <path d="M106 56 L96 80 L106 96 L116 80 Z" fill="${C.tie}"/>`,
  },

  head: {
    z: 20,
    layer: "顔_ベース",
    group: "顔",
    note: "耳まで含めた素の顔。髪で隠れる額もきちんと描く。",
    rect: { x: 112, y: 96, w: 196, h: 212 },
    svg: `
      <ellipse cx="9" cy="118" rx="9" ry="13" fill="${C.skinShade}"/>
      <ellipse cx="187" cy="118" rx="9" ry="13" fill="${C.skinShade}"/>
      <path d="M98 4 C150 4 191 46 191 106 C191 158 152 208 98 208
               C44 208 5 158 5 106 C5 46 46 4 98 4 Z" fill="${C.skin}"/>
      <path d="M98 4 C150 4 191 46 191 106 C191 120 189 132 186 143
               C176 96 142 66 98 66 C54 66 20 96 10 143 C7 132 5 120 5 106
               C5 46 46 4 98 4 Z" fill="${C.skinShade}" opacity=".38"/>`,
  },

  blushL: {
    z: 26,
    layer: "顔_ほお_左",
    group: "顔",
    note: "照れ表情用。単独パーツにすると不透明度で出し入れできる。",
    rect: { x: 144, y: 222, w: 34, h: 18 },
    svg: `
      <g fill="${C.blush}" opacity=".5">
        <ellipse cx="8" cy="9" rx="3" ry="6.5"/>
        <ellipse cx="17" cy="9" rx="3" ry="7.5"/>
        <ellipse cx="26" cy="9" rx="3" ry="6.5"/>
      </g>`,
  },

  blushR: {
    z: 26,
    layer: "顔_ほお_右",
    group: "顔",
    note: "左右で別パーツ。左右非対称の表情が作れる。",
    rect: { x: 242, y: 222, w: 34, h: 18 },
    svg: `
      <g fill="${C.blush}" opacity=".5">
        <ellipse cx="8" cy="9" rx="3" ry="6.5"/>
        <ellipse cx="17" cy="9" rx="3" ry="7.5"/>
        <ellipse cx="26" cy="9" rx="3" ry="6.5"/>
      </g>`,
  },

  nose: {
    z: 28,
    layer: "顔_鼻",
    group: "顔",
    note: "顔の角度 X/Y のズレが一番出る場所。小さくても別パーツに。",
    rect: { x: 202, y: 226, w: 16, h: 12 },
    svg: `
      <path d="M8 1 C11 4 14 8 13 11 C11 12 5 12 3 11 C2 8 5 4 8 1 Z"
            fill="${C.skinLine}" opacity=".5"/>`,
  },

  mouth: {
    z: 29,
    layer: "口",
    group: "顔",
    note: "閉じた状態で描く。開閉はデフォーマで下側を引き伸ばす。",
    rect: { x: 184, y: 234, w: 52, h: 42 },
    svg: `
      <path d="M8 10 C18 5 34 5 44 10 C39 21 32 27 26 27 C20 27 13 21 8 10 Z"
            fill="${C.mouthIn}"/>
      <path d="M8 10 C18 5 34 5 44 10 C36 15 16 15 8 10 Z" fill="${C.mouth}"/>`,
  },

  eyeWhiteL: {
    z: 30,
    layer: "目_白目_左",
    group: "目",
    note: "瞳のはみ出しをクリッピングで隠すための土台。",
    rect: { x: 148, y: 186, w: 48, h: 38 },
    svg: `
      <path d="M24 2 C38 2 46 11 46 20 C46 30 36 36 24 36 C12 36 2 30 2 20
               C2 11 10 2 24 2 Z" fill="${C.white}"/>
      <path d="M24 2 C38 2 46 11 46 20 C46 22 45 24 44 26 C38 16 32 12 24 12
               C16 12 10 16 4 26 C3 24 2 22 2 20 C2 11 10 2 24 2 Z"
            fill="${C.whiteShade}" opacity=".55"/>`,
  },

  eyeWhiteR: {
    z: 30,
    layer: "目_白目_右",
    group: "目",
    note: "左右対称に見えても別パーツ。片目つぶりができる。",
    rect: { x: 224, y: 186, w: 48, h: 38 },
    svg: `
      <path d="M24 2 C38 2 46 11 46 20 C46 30 36 36 24 36 C12 36 2 30 2 20
               C2 11 10 2 24 2 Z" fill="${C.white}"/>
      <path d="M24 2 C38 2 46 11 46 20 C46 22 45 24 44 26 C38 16 32 12 24 12
               C16 12 10 16 4 26 C3 24 2 22 2 20 C2 11 10 2 24 2 Z"
            fill="${C.whiteShade}" opacity=".55"/>`,
  },

  irisL: {
    z: 31,
    layer: "目_瞳_左",
    group: "目",
    note: "白目より大きめに描いて、視線を動かしても端が切れないようにする。",
    rect: { x: 161, y: 190, w: 26, h: 30 },
    svg: `
      <ellipse cx="13" cy="15" rx="12" ry="14.5" fill="${C.irisDeep}"/>
      <ellipse cx="13" cy="16" rx="10" ry="12.5" fill="${C.iris}"/>
      <ellipse cx="13" cy="20" rx="6" ry="7" fill="${C.irisCore}"/>
      <circle cx="8.5" cy="8.5" r="3.6" fill="#fff" opacity=".95"/>
      <circle cx="17" cy="23" r="2" fill="#fff" opacity=".55"/>`,
  },

  irisR: {
    z: 31,
    layer: "目_瞳_右",
    group: "目",
    note: "左右で同じ形。視線パラメータで左右まとめて動かす。",
    rect: { x: 233, y: 190, w: 26, h: 30 },
    svg: `
      <ellipse cx="13" cy="15" rx="12" ry="14.5" fill="${C.irisDeep}"/>
      <ellipse cx="13" cy="16" rx="10" ry="12.5" fill="${C.iris}"/>
      <ellipse cx="13" cy="20" rx="6" ry="7" fill="${C.irisCore}"/>
      <circle cx="8.5" cy="8.5" r="3.6" fill="#fff" opacity=".95"/>
      <circle cx="17" cy="23" r="2" fill="#fff" opacity=".55"/>`,
  },

  lashL: {
    z: 33,
    layer: "目_まつ毛_左",
    group: "目",
    note: "閉じたときこれが目の線になる。一番上に置く。",
    rect: { x: 146, y: 178, w: 52, h: 26 },
    svg: `
      <path d="M3 24 C4 11 15 3 27 3 C39 3 49 10 50 22 C46 12 38 8 27 8
               C16 8 8 14 3 24 Z" fill="${C.lash}"/>`,
  },

  lashR: {
    z: 33,
    layer: "目_まつ毛_右",
    group: "目",
    note: "まつ毛・白目・瞳の 3 枚セットで 1 つの目になる。",
    rect: { x: 222, y: 178, w: 52, h: 26 },
    svg: `
      <path d="M3 24 C4 11 15 3 27 3 C39 3 49 10 50 22 C46 12 38 8 27 8
               C16 8 8 14 3 24 Z" fill="${C.lash}"/>`,
  },

  browL: {
    z: 34,
    layer: "眉_左",
    group: "顔",
    note: "髪に隠れていても全部描く。上下だけで表情が激変する。",
    rect: { x: 150, y: 164, w: 46, h: 20 },
    svg: `
      <path d="M3 15 C10 6 22 2 34 3 C39 4 43 6 43 10 C36 7 26 8 17 12
               C11 15 6 18 3 15 Z" fill="${C.brow}"/>`,
  },

  browR: {
    z: 34,
    layer: "眉_右",
    group: "顔",
    note: "左右別。片眉を上げるだけで表情が作れる。",
    rect: { x: 228, y: 164, w: 46, h: 20 },
    svg: `
      <path d="M43 15 C36 6 24 2 12 3 C7 4 3 6 3 10 C10 7 20 8 29 12
               C35 15 40 18 43 15 Z" fill="${C.brow}"/>`,
  },

  hairFront: {
    z: 40,
    layer: "髪_前",
    group: "髪",
    note: "顔の一番手前。毛先の形で印象が決まる。",
    rect: { x: 108, y: 86, w: 204, h: 120 },
    svg: `
      <path d="M4 76 C4 30 48 3 102 3 C156 3 200 30 200 76 C200 90 198 101 194 110
               C187 92 175 78 159 70 C155 89 143 103 127 110
               C133 93 131 74 123 60 C109 81 85 95 59 99
               C71 85 77 68 77 52 C61 77 35 95 8 101 C5 94 4 85 4 76 Z"
            fill="${C.hair}"/>
      <path d="M4 76 C4 30 48 3 102 3 C130 3 154 11 171 25
               C150 18 128 15 104 15 C70 15 40 22 16 39 C8 50 4 62 4 76 Z"
            fill="${C.hairLight}" opacity=".45"/>`,
  },

  hairSideL: {
    z: 42,
    layer: "髪_横_左",
    group: "髪",
    note: "物理演算の主役。細長いので縦のメッシュを多めに割る。",
    rect: { x: 100, y: 130, w: 44, h: 190 },
    svg: `
      <path d="M21 3 C33 3 41 13 41 28 L39 138 C38 160 31 178 19 187
               C9 180 4 160 3 138 L2 28 C2 13 9 3 21 3 Z" fill="${C.hair}"/>
      <path d="M21 3 C29 3 35 9 37 18 L36 120 C35 145 30 165 22 177
               C18 163 16 142 16 120 L16 20 C16 10 18 3 21 3 Z"
            fill="${C.hairLight}" opacity=".3"/>`,
  },

  hairSideR: {
    z: 42,
    layer: "髪_横_右",
    group: "髪",
    note: "左と同じ形を反転。左右で揺れをずらすと自然になる。",
    rect: { x: 276, y: 130, w: 44, h: 190 },
    svg: `
      <g transform="translate(44,0) scale(-1,1)">
        <path d="M21 3 C33 3 41 13 41 28 L39 138 C38 160 31 178 19 187
                 C9 180 4 160 3 138 L2 28 C2 13 9 3 21 3 Z" fill="${C.hair}"/>
        <path d="M21 3 C29 3 35 9 37 18 L36 120 C35 145 30 165 22 177
                 C18 163 16 142 16 120 L16 20 C16 10 18 3 21 3 Z"
              fill="${C.hairLight}" opacity=".3"/>
      </g>`,
  },
};

/** モデル全体が収まる矩形（描画のフィッティング用） */
export const CHAR_BOUNDS = { x: 68, y: 32, w: 284, h: 512 };

/** 顔だけを大きく見せたいデモ用 */
export const FACE_BOUNDS = { x: 92, y: 40, w: 236, h: 300 };

/* --- パラメータ定義 ------------------------------------------------------ */
/* ID と範囲は Cubism の標準パラメータに合わせてある。
   ただし最新の正確な一覧は必ず公式マニュアルで確認すること。 */

export const PARAM_DEFS = [
  { id: "ParamAngleX", label: "角度 X（首を左右に振る）", min: -30, max: 30, def: 0, step: 1 },
  { id: "ParamAngleY", label: "角度 Y（うなずく）", min: -30, max: 30, def: 0, step: 1 },
  { id: "ParamAngleZ", label: "角度 Z（首をかしげる）", min: -30, max: 30, def: 0, step: 1 },
  { id: "ParamEyeLOpen", label: "左目 開閉", min: 0, max: 1, def: 1, step: 0.01 },
  { id: "ParamEyeROpen", label: "右目 開閉", min: 0, max: 1, def: 1, step: 0.01 },
  { id: "ParamEyeBallX", label: "視線 X", min: -1, max: 1, def: 0, step: 0.01 },
  { id: "ParamEyeBallY", label: "視線 Y", min: -1, max: 1, def: 0, step: 0.01 },
  { id: "ParamBrowLY", label: "左眉 上下", min: -1, max: 1, def: 0, step: 0.01 },
  { id: "ParamBrowRY", label: "右眉 上下", min: -1, max: 1, def: 0, step: 0.01 },
  { id: "ParamMouthOpenY", label: "口 開閉", min: 0, max: 1, def: 0, step: 0.01 },
  { id: "ParamMouthForm", label: "口 変形（への字↔笑い）", min: -1, max: 1, def: 0, step: 0.01 },
  { id: "ParamBodyAngleX", label: "体の角度 X", min: -10, max: 10, def: 0, step: 0.5 },
  { id: "ParamBodyAngleZ", label: "体の角度 Z", min: -10, max: 10, def: 0, step: 0.5 },
  { id: "ParamBreath", label: "呼吸", min: 0, max: 1, def: 0, step: 0.01 },
  { id: "ParamHairFront", label: "髪 前（物理演算の出力）", min: -1, max: 1, def: 0, step: 0.01 },
  { id: "ParamHairSide", label: "髪 横（物理演算の出力）", min: -1, max: 1, def: 0, step: 0.01 },
  { id: "ParamHairBack", label: "髪 後（物理演算の出力）", min: -1, max: 1, def: 0, step: 0.01 },
];

/* --- リグ構築 ------------------------------------------------------------ */

/** rect の中心 x */
const cx = (r) => r.x + r.w / 2;

/**
 * 練習キャラのモデルを組み立てる。
 *
 * @param {Record<string, HTMLImageElement>} tex loadParts() の戻り値
 * @param {object} [o]
 * @param {boolean} [o.physics=true] 揺れものの物理演算を付ける
 * @returns {{model: Model, nodes: object, meshes: object, sync: () => void,
 *            auto: AutoMotion, rig: PendulumRig|null}}
 */
export function buildCharacter(tex, { physics = true } = {}) {
  const model = new Model();
  for (const d of PARAM_DEFS) model.addParam(d);

  /* --- アートメッシュ --- */
  const meshes = {};
  const meshDivisions = {
    head: [7, 7],
    hairBack: [6, 6],
    hairFront: [7, 5],
    hairSideL: [4, 9],
    hairSideR: [4, 9],
    body: [6, 6],
    ahoge: [4, 4],
  };
  for (const [key, def] of Object.entries(PART_DEFS)) {
    const [cols, rows] = meshDivisions[key] || [4, 4];
    meshes[key] = new ArtMesh({
      name: def.layer,
      rect: def.rect,
      texture: tex[key] || null,
      cols,
      rows,
      z: def.z,
    });
  }

  /* --- デフォーマ --- */
  const bodyRot = new RotationDeformer({
    name: "回転_体",
    origin: { x: 210, y: 520 },
  });
  const bodyWarp = new WarpDeformer({
    name: "ワープ_体",
    rect: { x: 80, y: 40, w: 260, h: 495 },
    cols: 4,
    rows: 5,
  });
  const headRot = new RotationDeformer({
    name: "回転_頭",
    origin: { x: 210, y: 308 },
  });
  const headWarp = new WarpDeformer({
    name: "ワープ_頭",
    rect: { x: 90, y: 45, w: 240, h: 282 },
    cols: 4,
    rows: 4,
  });
  const faceWarp = new WarpDeformer({
    name: "ワープ_顔面",
    rect: { x: 135, y: 158, w: 150, h: 120 },
    cols: 4,
    rows: 4,
  });

  const eyeLWarp = new WarpDeformer({
    name: "ワープ_目_左",
    rect: { x: 144, y: 176, w: 56, h: 52 },
    cols: 4,
    rows: 3,
  });
  const eyeRWarp = new WarpDeformer({
    name: "ワープ_目_右",
    rect: { x: 220, y: 176, w: 56, h: 52 },
    cols: 4,
    rows: 3,
  });
  const irisLWarp = new WarpDeformer({
    name: "ワープ_瞳_左",
    rect: { x: 156, y: 186, w: 36, h: 38 },
    cols: 3,
    rows: 3,
  });
  const irisRWarp = new WarpDeformer({
    name: "ワープ_瞳_右",
    rect: { x: 228, y: 186, w: 36, h: 38 },
    cols: 3,
    rows: 3,
  });
  const browLWarp = new WarpDeformer({
    name: "ワープ_眉_左",
    rect: { x: 146, y: 158, w: 54, h: 32 },
    cols: 3,
    rows: 3,
  });
  const browRWarp = new WarpDeformer({
    name: "ワープ_眉_右",
    rect: { x: 224, y: 158, w: 54, h: 32 },
    cols: 3,
    rows: 3,
  });
  const mouthWarp = new WarpDeformer({
    name: "ワープ_口",
    rect: { x: 180, y: 230, w: 60, h: 50 },
    cols: 4,
    rows: 3,
  });
  const hairSideLWarp = new WarpDeformer({
    name: "ワープ_髪_横_左",
    rect: { x: 96, y: 126, w: 52, h: 198 },
    cols: 3,
    rows: 5,
  });
  const hairSideRWarp = new WarpDeformer({
    name: "ワープ_髪_横_右",
    rect: { x: 272, y: 126, w: 52, h: 198 },
    cols: 3,
    rows: 5,
  });
  const hairFrontWarp = new WarpDeformer({
    name: "ワープ_髪_前",
    rect: { x: 104, y: 82, w: 212, h: 130 },
    cols: 4,
    rows: 3,
  });
  const hairBackWarp = new WarpDeformer({
    name: "ワープ_髪_後",
    rect: { x: 96, y: 76, w: 228, h: 238 },
    cols: 4,
    rows: 4,
  });
  const ahogeWarp = new WarpDeformer({
    name: "ワープ_アホ毛",
    rect: { x: 192, y: 46, w: 78, h: 68 },
    cols: 3,
    rows: 3,
  });

  /* --- 親子関係（Cubism のデフォーマパレットと同じ入れ子） --- */
  model.root.add(bodyRot);
  bodyRot.add(bodyWarp);
  bodyWarp.add(meshes.body, meshes.neck, headRot);
  headRot.add(headWarp);
  headWarp.add(
    hairBackWarp,
    meshes.head,
    faceWarp,
    hairFrontWarp,
    hairSideLWarp,
    hairSideRWarp,
    ahogeWarp
  );
  hairBackWarp.add(meshes.hairBack);
  faceWarp.add(
    meshes.blushL,
    meshes.blushR,
    meshes.nose,
    mouthWarp,
    eyeLWarp,
    eyeRWarp,
    browLWarp,
    browRWarp
  );
  eyeLWarp.add(meshes.eyeWhiteL, irisLWarp, meshes.lashL);
  eyeRWarp.add(meshes.eyeWhiteR, irisRWarp, meshes.lashR);
  irisLWarp.add(meshes.irisL);
  irisRWarp.add(meshes.irisR);
  browLWarp.add(meshes.browL);
  browRWarp.add(meshes.browR);
  mouthWarp.add(meshes.mouth);
  hairFrontWarp.add(meshes.hairFront);
  hairSideLWarp.add(meshes.hairSideL);
  hairSideRWarp.add(meshes.hairSideR);
  ahogeWarp.add(meshes.ahoge);

  model.register(model.root);

  /* --- キーフォーム ---------------------------------------------------- */

  /* 角度 X：頭は円柱ではなく球なので、
     ①全体を横にずらす ②遠い側を圧縮する ③上のほうを大きく動かす */
  const headTurnX = (dir) => (p, c) => {
    const wY = Math.pow(1 - c.v, 0.85); /* 首元は動かさない */
    const shift = 16 * dir * wY;
    const squash = 1 - 0.13 * wY;
    return { x: 210 + (p.x - 210) * squash + shift, y: p.y };
  };
  headWarp.bind("ParamAngleX", [
    { v: -30, fn: headTurnX(-1) },
    { v: 0 },
    { v: 30, fn: headTurnX(1) },
  ]);

  /* 角度 Y：うなずき。上を向くと額が詰まり、下を向くと額が伸びる */
  const headTurnY = (dir) => (p, c) => ({
    x: p.x,
    y: p.y - 13 * dir - 7 * dir * (1 - c.v),
  });
  headWarp.bind("ParamAngleY", [
    { v: -30, fn: headTurnY(-1) },
    { v: 0 },
    { v: 30, fn: headTurnY(1) },
  ]);

  /* 顔のパーツは輪郭より大きく動かす。これが立体感の決め手。 */
  faceWarp.bind("ParamAngleX", [
    { v: -30, fn: (p) => ({ x: p.x - 11, y: p.y }) },
    { v: 0 },
    { v: 30, fn: (p) => ({ x: p.x + 11, y: p.y }) },
  ]);
  faceWarp.bind("ParamAngleY", [
    { v: -30, fn: (p) => ({ x: p.x, y: p.y + 9 }) },
    { v: 0 },
    { v: 30, fn: (p) => ({ x: p.x, y: p.y - 9 }) },
  ]);

  /* 角度 Z：首をかしげる。回転デフォーマ 1 つで済む */
  headRot.bind("ParamAngleZ", [
    { v: -30, angle: deg(-24) },
    { v: 0, angle: 0 },
    { v: 30, angle: deg(24) },
  ]);

  /* 体 */
  bodyRot.bind("ParamBodyAngleZ", [
    { v: -10, angle: deg(-6) },
    { v: 0, angle: 0 },
    { v: 10, angle: deg(6) },
  ]);
  bodyWarp.bind("ParamBodyAngleX", [
    { v: -10, fn: (p, c) => ({ x: p.x - 16 * (1 - c.v), y: p.y }) },
    { v: 0 },
    { v: 10, fn: (p, c) => ({ x: p.x + 16 * (1 - c.v), y: p.y }) },
  ]);
  /* 呼吸：胸と肩がわずかに持ち上がる。動かしすぎないのがコツ */
  bodyWarp.bind("ParamBreath", [
    { v: 0 },
    {
      v: 1,
      fn: (p, c) => ({
        x: 210 + (p.x - 210) * (1 + 0.012 * (1 - c.v)),
        y: p.y - 3.5 * (1 - c.v),
      }),
    },
  ]);

  /* まばたき：まつ毛の線に向かって上下から潰す */
  const eyeClose = (centerY) => (p) => ({
    x: p.x,
    y: centerY + (p.y - centerY) * 0.06,
  });
  eyeLWarp.bind("ParamEyeLOpen", [
    { v: 0, fn: eyeClose(206) },
    { v: 1 },
  ]);
  eyeRWarp.bind("ParamEyeROpen", [
    { v: 0, fn: eyeClose(206) },
    { v: 1 },
  ]);

  /* 視線 */
  irisLWarp.bind("ParamEyeBallX", [
    { v: -1, fn: (p) => ({ x: p.x - 5, y: p.y }) },
    { v: 0 },
    { v: 1, fn: (p) => ({ x: p.x + 5, y: p.y }) },
  ]);
  irisRWarp.bind("ParamEyeBallX", [
    { v: -1, fn: (p) => ({ x: p.x - 5, y: p.y }) },
    { v: 0 },
    { v: 1, fn: (p) => ({ x: p.x + 5, y: p.y }) },
  ]);
  irisLWarp.bind("ParamEyeBallY", [
    { v: -1, fn: (p) => ({ x: p.x, y: p.y + 4 }) },
    { v: 0 },
    { v: 1, fn: (p) => ({ x: p.x, y: p.y - 4 }) },
  ]);
  irisRWarp.bind("ParamEyeBallY", [
    { v: -1, fn: (p) => ({ x: p.x, y: p.y + 4 }) },
    { v: 0 },
    { v: 1, fn: (p) => ({ x: p.x, y: p.y - 4 }) },
  ]);

  /* 眉 */
  for (const [warp, param] of [
    [browLWarp, "ParamBrowLY"],
    [browRWarp, "ParamBrowRY"],
  ]) {
    warp.bind(param, [
      { v: -1, fn: (p) => ({ x: p.x, y: p.y + 5 }) },
      { v: 0 },
      { v: 1, fn: (p) => ({ x: p.x, y: p.y - 8 }) },
    ]);
  }

  /* 口：開閉は下側だけを伸ばす。上唇は動かさない */
  mouthWarp.bind("ParamMouthOpenY", [
    { v: 0 },
    { v: 1, fn: (p, c) => ({ x: p.x, y: p.y + 17 * c.v }) },
  ]);
  /* 変形：口角の上下。真ん中は動かさない */
  mouthWarp.bind("ParamMouthForm", [
    {
      v: -1,
      fn: (p, c) => ({ x: p.x, y: p.y + 5 * Math.abs(c.u - 0.5) * 2 }),
    },
    { v: 0 },
    {
      v: 1,
      fn: (p, c) => ({ x: p.x, y: p.y - 6 * Math.abs(c.u - 0.5) * 2 }),
    },
  ]);

  /* 髪の揺れ：付け根は動かさず毛先だけ動かす（c.v が下ほど 1 に近い） */
  const swing = (amount) => (p, c) => ({
    x: p.x + amount * Math.pow(c.v, 1.4),
    y: p.y + Math.abs(amount) * 0.12 * Math.pow(c.v, 2),
  });
  for (const warp of [hairSideLWarp, hairSideRWarp]) {
    warp.bind("ParamHairSide", [
      { v: -1, fn: swing(-22) },
      { v: 0 },
      { v: 1, fn: swing(22) },
    ]);
  }
  hairFrontWarp.bind("ParamHairFront", [
    { v: -1, fn: swing(-11) },
    { v: 0 },
    { v: 1, fn: swing(11) },
  ]);
  /* 後ろ髪は重いのでいちばん遅れて、いちばん小さく動く */
  hairBackWarp.bind("ParamHairBack", [
    { v: -1, fn: swing(-13) },
    { v: 0 },
    { v: 1, fn: swing(13) },
  ]);
  ahogeWarp.bind("ParamHairFront", [
    { v: -1, fn: (p, c) => ({ x: p.x - 16 * (1 - c.v), y: p.y + 3 * (1 - c.v) }) },
    { v: 0 },
    { v: 1, fn: (p, c) => ({ x: p.x + 16 * (1 - c.v), y: p.y + 3 * (1 - c.v) }) },
  ]);

  /* --- 物理演算・自動モーション --- */
  let rig = null;
  if (physics) {
    rig = model.addPhysics(
      new PendulumRig({
        input: [
          { id: "ParamAngleX", scale: 1 },
          { id: "ParamAngleZ", scale: 0.55 },
        ],
        outputs: ["ParamHairFront", "ParamHairSide", "ParamHairBack"],
        freq: 1.25,
        zeta: 0.3,
        strength: 0.95,
      })
    );
  }

  const auto = new AutoMotion({
    breath: "ParamBreath",
    blink: ["ParamEyeLOpen", "ParamEyeROpen"],
  });

  /**
   * update() のあとに呼ぶ後処理。
   * デフォーマだけでは表現しきれないところ（瞳の消え込みなど）を補う。
   */
  function sync() {
    const lOpen = model.param("ParamEyeLOpen").value;
    const rOpen = model.param("ParamEyeROpen").value;
    meshes.irisL.opacity = clamp(lOpen * 4 - 0.35, 0, 1);
    meshes.eyeWhiteL.opacity = clamp(lOpen * 4 - 0.2, 0, 1);
    meshes.irisR.opacity = clamp(rOpen * 4 - 0.35, 0, 1);
    meshes.eyeWhiteR.opacity = clamp(rOpen * 4 - 0.2, 0, 1);
  }

  const nodes = {
    bodyRot,
    bodyWarp,
    headRot,
    headWarp,
    faceWarp,
    eyeLWarp,
    eyeRWarp,
    irisLWarp,
    irisRWarp,
    browLWarp,
    browRWarp,
    mouthWarp,
    hairSideLWarp,
    hairSideRWarp,
    hairFrontWarp,
    hairBackWarp,
    ahogeWarp,
  };

  return { model, nodes, meshes, sync, auto, rig };
}

/* ==========================================================================
 * 図形だけのモデル（Lesson 02「図形で覚える」用）
 *
 * 絵が描けなくても、丸と四角だけでリグの練習はできる。
 * ここで扱う概念は本番のキャラと完全に同じ。
 * ========================================================================== */

export const SHAPE_DEFS = {
  torso: {
    z: 0,
    layer: "体（四角）",
    /* 頭の後ろに少し潜り込ませて、首をかしげても隙間が出ないようにする */
    rect: { x: 130, y: 268, w: 160, h: 222 },
    svg: `<rect x="4" y="4" width="152" height="214" rx="30"
                fill="${C.cloth}" stroke="${C.clothDark}" stroke-width="4"/>`,
  },
  head: {
    z: 10,
    layer: "頭（丸）",
    rect: { x: 130, y: 130, w: 160, h: 160 },
    svg: `<circle cx="80" cy="80" r="76"
                  fill="${C.skin}" stroke="${C.skinLine}" stroke-width="4"/>`,
  },
  eyeL: {
    z: 20,
    layer: "目_左（丸）",
    rect: { x: 164, y: 190, w: 30, h: 30 },
    svg: `<circle cx="15" cy="15" r="13" fill="${C.lash}"/>`,
  },
  eyeR: {
    z: 20,
    layer: "目_右（丸）",
    rect: { x: 226, y: 190, w: 30, h: 30 },
    svg: `<circle cx="15" cy="15" r="13" fill="${C.lash}"/>`,
  },
  mouth: {
    z: 20,
    layer: "口（四角）",
    rect: { x: 190, y: 240, w: 40, h: 14 },
    svg: `<rect x="2" y="2" width="36" height="10" rx="5" fill="${C.mouthIn}"/>`,
  },
};

export const SHAPE_BOUNDS = { x: 100, y: 100, w: 220, h: 420 };

/**
 * 図形モデルを組み立てる。
 * 回転デフォーマ 1 つ＋ワープデフォーマ 1 つだけの最小構成。
 */
export function buildShapeFigure(tex) {
  const model = new Model();
  model.addParam({
    id: "ParamAngleZ",
    label: "首をかしげる",
    min: -30,
    max: 30,
    def: 0,
    step: 1,
  });
  model.addParam({
    id: "ParamAngleX",
    label: "顔を左右に振る",
    min: -30,
    max: 30,
    def: 0,
    step: 1,
  });
  model.addParam({
    id: "ParamMouthOpenY",
    label: "口の開閉",
    min: 0,
    max: 1,
    def: 0,
    step: 0.01,
  });

  const meshes = {};
  for (const [key, def] of Object.entries(SHAPE_DEFS)) {
    meshes[key] = new ArtMesh({
      name: def.layer,
      rect: def.rect,
      texture: tex[key] || null,
      cols: key === "head" || key === "torso" ? 5 : 3,
      rows: key === "head" || key === "torso" ? 5 : 3,
      z: def.z,
    });
  }

  const neckRot = new RotationDeformer({
    name: "回転_首",
    origin: { x: 210, y: 300 },
  });
  const headWarp = new WarpDeformer({
    name: "ワープ_頭",
    rect: { x: 126, y: 126, w: 168, h: 172 },
    cols: 4,
    rows: 4,
  });
  const mouthWarp = new WarpDeformer({
    name: "ワープ_口",
    rect: { x: 186, y: 234, w: 48, h: 30 },
    cols: 3,
    rows: 3,
  });

  model.root.add(meshes.torso, neckRot);
  neckRot.add(headWarp);
  headWarp.add(meshes.head, meshes.eyeL, meshes.eyeR, mouthWarp);
  mouthWarp.add(meshes.mouth);
  model.register(model.root);

  neckRot.bind("ParamAngleZ", [
    { v: -30, angle: deg(-26) },
    { v: 0, angle: 0 },
    { v: 30, angle: deg(26) },
  ]);

  const turn = (dir) => (p, c) => {
    const wY = Math.pow(1 - c.v, 0.8);
    return {
      x: 210 + (p.x - 210) * (1 - 0.12 * wY) + 26 * dir * wY,
      y: p.y,
    };
  };
  headWarp.bind("ParamAngleX", [
    { v: -30, fn: turn(-1) },
    { v: 0 },
    { v: 30, fn: turn(1) },
  ]);

  mouthWarp.bind("ParamMouthOpenY", [
    { v: 0 },
    { v: 1, fn: (p, c) => ({ x: p.x, y: p.y + 14 * c.v }) },
  ]);

  return { model, nodes: { neckRot, headWarp, mouthWarp }, meshes };
}

/** PART_DEFS を PSD のグループ順に並べたリスト（Lesson 06 用） */
export function layerList() {
  return Object.entries(PART_DEFS)
    .map(([key, d]) => ({ key, ...d }))
    .sort((a, b) => b.z - a.z);
}

export { cx };
