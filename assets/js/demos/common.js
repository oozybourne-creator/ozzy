/* ==========================================================================
 * demos/common.js — 各デモの共通立ち上げ処理
 *
 * テクスチャは 1 ページで何度も使うのでキャッシュする。
 * 失敗したときは黙って白いキャンバスを出さず、枠の中にエラーを表示する。
 * ========================================================================== */

import { loadParts } from "../l2d-lab.js";
import { PART_DEFS, SHAPE_DEFS } from "../character.js";
import { parts } from "../ui.js";

let charTex = null;
let shapeTex = null;

/** 練習キャラのテクスチャ（ページ内で 1 回だけ生成） */
export function charTextures() {
  if (!charTex) charTex = loadParts(PART_DEFS);
  return charTex;
}

/** 図形モデルのテクスチャ */
export function shapeTextures() {
  if (!shapeTex) shapeTex = loadParts(SHAPE_DEFS);
  return shapeTex;
}

/**
 * data-demo="id" のデモ枠を見つけて初期化する。
 * @param {string} id
 * @param {(ctx: {root: HTMLElement, stage: HTMLElement, side: HTMLElement,
 *                note: HTMLElement}) => Promise<void>|void} init
 */
export async function boot(id, init) {
  const root = document.querySelector(`[data-demo="${id}"]`);
  if (!root) return;
  const ctx = parts(root);
  if (!ctx.stage || !ctx.side) {
    console.warn(`デモ「${id}」に data-stage / data-side がありません`);
    return;
  }
  try {
    await init(ctx);
  } catch (err) {
    console.error(`デモ「${id}」の初期化に失敗:`, err);
    ctx.stage.innerHTML =
      '<p style="padding:1.5rem;font-size:.85rem;line-height:1.7;color:var(--danger)">' +
      "デモの読み込みに失敗しました。<br>ブラウザで直接開いた場合は、" +
      "ローカルサーバー経由（例: <code>python3 -m http.server</code>）で" +
      "開き直してください。" +
      "</p>";
  }
}

/** 複数のデモをまとめて立ち上げる */
export function bootAll(map) {
  for (const [id, init] of Object.entries(map)) boot(id, init);
}
