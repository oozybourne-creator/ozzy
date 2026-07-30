/* ==========================================================================
 * l2d-lab.js — 教材用ミニ Live2D エンジン
 *
 * Cubism 本体とは無関係の、講座デモ専用の小さな実装。
 * 「なぜそう動くのか」を体で覚えてもらうために、Cubism と同じ用語・同じ
 * 構造（ArtMesh / ワープデフォーマ / 回転デフォーマ / パラメータ / キー
 * フォーム / 物理演算）で組んである。
 *
 * 本物との違い（教材内でも明示すること）:
 *   - キーフォームの合成は「1 パラメータごとの差分の足し算」で近似している。
 *     Cubism は複数パラメータの掛け合わせ（2 次元キーフォーム）に対応する。
 *   - 描画は Canvas 2D の三角形ごとのアフィン変換。Cubism は GPU で描く。
 *
 * ES モジュール。デモ側から import して使う。
 * ========================================================================== */

/* ==========================================================================
 * 1. 数学ユーティリティ
 * ========================================================================== */

export const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
export const lerp = (a, b, t) => a + (b - a) * t;
export const smoothstep = (t) => t * t * (3 - 2 * t);
export const deg = (d) => (d * Math.PI) / 180;

/** 二項係数（制御点は最大 8 点程度なのでキャッシュで十分） */
const binomCache = new Map();
function binom(n, k) {
  const key = n * 100 + k;
  let v = binomCache.get(key);
  if (v !== undefined) return v;
  v = 1;
  for (let i = 0; i < k; i++) v = (v * (n - i)) / (i + 1);
  binomCache.set(key, v);
  return v;
}

/** バーンスタイン基底 B_{n,i}(t) */
function bernstein(n, i, t) {
  return binom(n, i) * Math.pow(t, i) * Math.pow(1 - t, n - i);
}

/**
 * テンソル積ベジェパッチの評価。
 * 制御点が等間隔なら恒等写像になる（バーンスタイン基底が線形関数を再現する）
 * ため、「変形していないデフォーマは何もしない」が自然に成り立つ。
 */
function evalBezierPatch(points, cols, rows, u, v) {
  let x = 0;
  let y = 0;
  for (let j = 0; j < rows; j++) {
    const bv = bernstein(rows - 1, j, v);
    if (bv === 0) continue;
    for (let i = 0; i < cols; i++) {
      const w = bv * bernstein(cols - 1, i, u);
      if (w === 0) continue;
      const p = points[j * cols + i];
      x += p.x * w;
      y += p.y * w;
    }
  }
  return { x, y };
}

/* ==========================================================================
 * 2. ノード共通（デフォーマとアートメッシュの親子構造）
 * ========================================================================== */

let nodeSeq = 0;

class Node {
  constructor(name) {
    this.id = `n${++nodeSeq}`;
    this.name = name || this.id;
    this.parent = null;
    this.children = [];
    /** パラメータ束縛: [{ paramId, keys, neutral }] */
    this.bindings = [];
    this.visible = true;
  }

  add(...nodes) {
    for (const n of nodes) {
      if (n.parent) n.parent.remove(n);
      n.parent = this;
      this.children.push(n);
    }
    return this;
  }

  remove(node) {
    const i = this.children.indexOf(node);
    if (i >= 0) {
      this.children.splice(i, 1);
      node.parent = null;
    }
    return this;
  }

  /** 自分を含む祖先を内側→外側の順に返す */
  ancestors() {
    const out = [];
    let p = this.parent;
    while (p) {
      out.push(p);
      p = p.parent;
    }
    return out;
  }

  /** 直下の子孫すべて（自分を含む）を平坦化 */
  descendants(out = []) {
    out.push(this);
    for (const c of this.children) c.descendants(out);
    return out;
  }

  /**
   * ローカル座標 → モデル座標。
   * 親（＝直上のデフォーマ）から順に外側へ向かって適用する。
   * これが「デフォーマは子を変形する」という Cubism の仕組みそのもの。
   */
  toModel(p) {
    let out = p;
    let node = this.parent;
    while (node) {
      out = node.deform(out);
      node = node.parent;
    }
    return out;
  }

  /**
   * パラメータ束縛を追加する。
   *   keys: [{ v, ...状態 }] を v の昇順で
   * 状態の中身はノード種別ごとに解釈が異なる（各クラスの applyKeys 参照）。
   *
   * @param {object} [opts]
   * @param {boolean} [opts.smooth] キー間を滑らかに繋ぐ（既定は直線補間）
   */
  bind(paramId, keys, opts = {}) {
    const sorted = keys.slice().sort((a, b) => a.v - b.v);
    this.bindings.push({ paramId, keys: sorted, smooth: !!opts.smooth });
    return this;
  }

  /** キーフォームを value で補間し、隣接キー間の重みを返す */
  static resolveKeys(keys, value, smooth) {
    if (keys.length === 0) return null;
    if (keys.length === 1) return { a: keys[0], b: keys[0], t: 0 };
    if (value <= keys[0].v) return { a: keys[0], b: keys[0], t: 0 };
    const last = keys[keys.length - 1];
    if (value >= last.v) return { a: last, b: last, t: 0 };
    for (let i = 0; i < keys.length - 1; i++) {
      const a = keys[i];
      const b = keys[i + 1];
      if (value >= a.v && value <= b.v) {
        const span = b.v - a.v;
        let t = span === 0 ? 0 : (value - a.v) / span;
        if (smooth) t = smoothstep(t);
        return { a, b, t };
      }
    }
    return { a: last, b: last, t: 0 };
  }
}

/* ==========================================================================
 * 3. ワープデフォーマ
 * ========================================================================== */

export class WarpDeformer extends Node {
  /**
   * @param {object} o
   * @param {string} o.name
   * @param {{x,y,w,h}} o.rect  変形前の基準矩形（モデル座標）
   * @param {number} [o.cols=4] 横の制御点数（4 なら 3 次ベジェ＝Cubism の既定に近い）
   * @param {number} [o.rows=4] 縦の制御点数
   */
  constructor({ name, rect, cols = 4, rows = 4 }) {
    super(name);
    this.kind = "warp";
    this.rect = { ...rect };
    this.cols = cols;
    this.rows = rows;
    this.basePoints = [];
    for (let j = 0; j < rows; j++) {
      for (let i = 0; i < cols; i++) {
        this.basePoints.push({
          x: rect.x + (rect.w * i) / (cols - 1),
          y: rect.y + (rect.h * j) / (rows - 1),
        });
      }
    }
    this.points = this.basePoints.map((p) => ({ ...p }));
  }

  /** 制御点を基準位置に戻す */
  reset() {
    for (let i = 0; i < this.points.length; i++) {
      this.points[i].x = this.basePoints[i].x;
      this.points[i].y = this.basePoints[i].y;
    }
    return this;
  }

  /** 制御点の格子座標 (i, j) から配列添字へ */
  index(i, j) {
    return j * this.cols + i;
  }

  /** 制御点ごとのメタ情報（キーフォーム生成関数に渡す） */
  ctxOf(i, j) {
    return {
      i,
      j,
      u: this.cols > 1 ? i / (this.cols - 1) : 0,
      v: this.rows > 1 ? j / (this.rows - 1) : 0,
      cols: this.cols,
      rows: this.rows,
      rect: this.rect,
    };
  }

  /**
   * キーフォームから制御点を作る。
   * key は { v, fn(basePoint, ctx) -> {x,y} } もしくは { v, points: [...] }。
   * fn / points を省略したキーは「基準形」を意味する。
   */
  pointsForKey(key) {
    if (!key || (!key.fn && !key.points)) return this.basePoints;
    if (key.points) return key.points;
    const out = new Array(this.basePoints.length);
    for (let j = 0; j < this.rows; j++) {
      for (let i = 0; i < this.cols; i++) {
        const k = this.index(i, j);
        out[k] = key.fn(this.basePoints[k], this.ctxOf(i, j));
      }
    }
    /* 生成結果をキーに焼き付けておく（毎フレーム再計算しない） */
    key.points = out;
    return out;
  }

  /** 束縛 b をパラメータ値 value で補間した制御点座標（k 番目）を返す */
  _pointAt(b, value, k, smooth) {
    const r = Node.resolveKeys(b.keys, value, smooth);
    if (!r) return this.basePoints[k];
    const pa = this.pointsForKey(r.a)[k];
    const pb = this.pointsForKey(r.b)[k];
    return { x: lerp(pa.x, pb.x, r.t), y: lerp(pa.y, pb.y, r.t) };
  }

  /**
   * パラメータ値から制御点を確定する。
   * 各束縛の「パラメータ既定値のときの形からの差分」を足し合わせる加算合成。
   */
  applyKeys(params) {
    this.reset();
    if (this.bindings.length === 0) return;

    for (const b of this.bindings) {
      const param = params.get(b.paramId);
      if (!param) continue;
      for (let k = 0; k < this.points.length; k++) {
        const cur = this._pointAt(b, param.value, k, b.smooth);
        const neu = this._pointAt(b, param.def, k, b.smooth);
        this.points[k].x += cur.x - neu.x;
        this.points[k].y += cur.y - neu.y;
      }
    }
  }

  /** 点を変形する。矩形内 (u,v) に正規化してベジェパッチで写す。 */
  deform(p) {
    const u = clamp((p.x - this.rect.x) / this.rect.w, 0, 1);
    const v = clamp((p.y - this.rect.y) / this.rect.h, 0, 1);
    return evalBezierPatch(this.points, this.cols, this.rows, u, v);
  }

  /** 制御点をモデル座標（＝親の変形を通したあと）で取得 */
  worldPoints() {
    return this.points.map((p) => this.toModel(p));
  }
}

/* ==========================================================================
 * 4. 回転デフォーマ
 * ========================================================================== */

export class RotationDeformer extends Node {
  /**
   * @param {object} o
   * @param {{x,y}} o.origin 基準点（この点を中心に回る）
   */
  constructor({ name, origin, angle = 0, scale = 1 }) {
    super(name);
    this.kind = "rotation";
    this.origin = { ...origin };
    this.base = { angle, scale, dx: 0, dy: 0 };
    this.angle = angle;
    this.scale = scale;
    this.dx = 0;
    this.dy = 0;
  }

  /** 束縛 b の field をパラメータ値 value で補間して返す */
  _fieldAt(b, value, field, smooth) {
    const r = Node.resolveKeys(b.keys, value, smooth);
    if (!r) return this.base[field];
    const pick = (key) =>
      key && key[field] !== undefined ? key[field] : this.base[field];
    return lerp(pick(r.a), pick(r.b), r.t);
  }

  /** キー: { v, angle, scale, dx, dy }（省略した項目は基準値） */
  applyKeys(params) {
    this.angle = this.base.angle;
    this.scale = this.base.scale;
    this.dx = this.base.dx;
    this.dy = this.base.dy;

    for (const b of this.bindings) {
      const param = params.get(b.paramId);
      if (!param) continue;
      for (const field of ["angle", "scale", "dx", "dy"]) {
        this[field] +=
          this._fieldAt(b, param.value, field, b.smooth) -
          this._fieldAt(b, param.def, field, b.smooth);
      }
    }
  }

  deform(p) {
    const c = Math.cos(this.angle);
    const s = Math.sin(this.angle);
    const x = (p.x - this.origin.x) * this.scale;
    const y = (p.y - this.origin.y) * this.scale;
    return {
      x: this.origin.x + x * c - y * s + this.dx,
      y: this.origin.y + x * s + y * c + this.dy,
    };
  }

  worldOrigin() {
    return this.toModel(this.origin);
  }
}

/* ==========================================================================
 * 5. アートメッシュ
 * ========================================================================== */

export class ArtMesh extends Node {
  /**
   * @param {object} o
   * @param {{x,y,w,h}} o.rect     モデル座標での配置矩形
   * @param {HTMLImageElement|HTMLCanvasElement} [o.texture]
   * @param {number} [o.cols=5]    横の頂点数
   * @param {number} [o.rows=5]    縦の頂点数
   * @param {number} [o.z=0]       描画順（小さいほど奥）
   * @param {string} [o.fill]      テクスチャなしのときの塗り
   */
  constructor({ rect, texture = null, cols = 5, rows = 5, z = 0, name, fill }) {
    super(name);
    this.kind = "mesh";
    this.rect = { ...rect };
    this.texture = texture;
    this.z = z;
    this.fill = fill || null;
    this.opacity = 1;
    this.divide(cols, rows);
  }

  /** グリッド分割し直す（メッシュデモの分割数スライダー用） */
  divide(cols, rows) {
    this.cols = cols;
    this.rows = rows;
    this.baseVerts = [];
    this.uvs = [];
    for (let j = 0; j < rows; j++) {
      for (let i = 0; i < cols; i++) {
        const u = cols > 1 ? i / (cols - 1) : 0;
        const v = rows > 1 ? j / (rows - 1) : 0;
        this.baseVerts.push({
          x: this.rect.x + this.rect.w * u,
          y: this.rect.y + this.rect.h * v,
        });
        this.uvs.push({ u, v });
      }
    }
    this.verts = this.baseVerts.map((p) => ({ ...p }));
    this.tris = [];
    for (let j = 0; j < rows - 1; j++) {
      for (let i = 0; i < cols - 1; i++) {
        const a = j * cols + i;
        const b = a + 1;
        const c = a + cols;
        const d = c + 1;
        this.tris.push([a, b, d], [a, d, c]);
      }
    }
    /* キーフォームに焼いた頂点配列は分割数が変わると無効 */
    for (const bind of this.bindings) {
      for (const key of bind.keys) delete key._verts;
    }
    return this;
  }

  /** キー: { v, fn(baseVert, uv) -> {x,y} } */
  vertsForKey(key) {
    if (!key || !key.fn) return this.baseVerts;
    if (key._verts && key._verts.length === this.baseVerts.length) {
      return key._verts;
    }
    key._verts = this.baseVerts.map((p, k) => key.fn(p, this.uvs[k]));
    return key._verts;
  }

  /** 束縛 b をパラメータ値 value で補間した頂点座標（k 番目） */
  _vertAt(b, value, k, smooth) {
    const r = Node.resolveKeys(b.keys, value, smooth);
    if (!r) return this.baseVerts[k];
    const va = this.vertsForKey(r.a)[k];
    const vb = this.vertsForKey(r.b)[k];
    return { x: lerp(va.x, vb.x, r.t), y: lerp(va.y, vb.y, r.t) };
  }

  applyKeys(params) {
    for (let k = 0; k < this.verts.length; k++) {
      this.verts[k].x = this.baseVerts[k].x;
      this.verts[k].y = this.baseVerts[k].y;
    }
    for (const b of this.bindings) {
      const param = params.get(b.paramId);
      if (!param) continue;
      for (let k = 0; k < this.verts.length; k++) {
        const cur = this._vertAt(b, param.value, k, b.smooth);
        const neu = this._vertAt(b, param.def, k, b.smooth);
        this.verts[k].x += cur.x - neu.x;
        this.verts[k].y += cur.y - neu.y;
      }
    }
  }

  /** 変形後の頂点をモデル座標で得る */
  worldVerts() {
    return this.verts.map((p) => this.toModel(p));
  }
}

/* ==========================================================================
 * 6. パラメータ
 * ========================================================================== */

export class Parameter {
  constructor({ id, label, min, max, def = 0, step = 0.01 }) {
    this.id = id;
    this.label = label || id;
    this.min = min;
    this.max = max;
    this.def = def;
    this.step = step;
    this.value = def;
  }

  /** -1..1 に正規化（物理演算の入力に使う） */
  get normalized() {
    const mid = (this.min + this.max) / 2;
    const half = (this.max - this.min) / 2 || 1;
    return clamp((this.value - mid) / half, -1, 1);
  }

  set(v) {
    this.value = clamp(v, this.min, this.max);
    return this.value;
  }
}

/* ==========================================================================
 * 7. モデル
 * ========================================================================== */

export class Model {
  constructor() {
    /** 変形を持たない最上位ノード */
    this.root = new (class Root extends Node {
      constructor() {
        super("root");
        this.kind = "root";
      }
      deform(p) {
        return p;
      }
      applyKeys() {}
    })();
    this.params = new Map();
    this.meshes = [];
    this.physics = [];
  }

  addParam(def) {
    const p = def instanceof Parameter ? def : new Parameter(def);
    this.params.set(p.id, p);
    return p;
  }

  param(id) {
    return this.params.get(id);
  }

  setParam(id, v) {
    const p = this.params.get(id);
    if (p) p.set(v);
    return this;
  }

  /** 束縛されているパラメータをすべて既定値に戻す */
  resetParams() {
    for (const p of this.params.values()) p.value = p.def;
    return this;
  }

  addPhysics(rig) {
    this.physics.push(rig);
    return rig;
  }

  /** ノードを登録（メッシュは描画リストにも入れる） */
  register(node) {
    for (const n of node.descendants()) {
      if (n.kind === "mesh") this.meshes.push(n);
    }
    return node;
  }

  /** 物理演算を進める。dt 秒。 */
  stepPhysics(dt) {
    for (const rig of this.physics) rig.update(dt, this.params);
    return this;
  }

  /**
   * パラメータ → 各ノードの形を確定する。
   * 親を先に確定する必要があるので幅優先で降りる。
   */
  update() {
    const walk = (node) => {
      node.applyKeys(this.params);
      for (const c of node.children) walk(c);
    };
    walk(this.root);
    this.meshes.sort((a, b) => a.z - b.z);
    return this;
  }

  /** ノード階層を <ul class="tree"> 用の HTML にする */
  treeHtml(node = this.root) {
    const cls =
      node.kind === "warp"
        ? "n-warp"
        : node.kind === "rotation"
        ? "n-rot"
        : node.kind === "mesh"
        ? "n-mesh"
        : "";
    const icon =
      node.kind === "warp"
        ? "▭"
        : node.kind === "rotation"
        ? "◷"
        : node.kind === "mesh"
        ? "△"
        : "●";
    const kids = node.children.length
      ? `<ul>${node.children.map((c) => this.treeHtml(c)).join("")}</ul>`
      : "";
    return `<li><span class="${cls}">${icon} ${escapeHtml(
      node.name
    )}</span>${kids}</li>`;
  }
}

function escapeHtml(s) {
  return String(s).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

/* ==========================================================================
 * 8. 物理演算（揺れもの）
 *
 * Cubism の物理演算と同じ考え方:
 *   入力パラメータ → 振り子（多段）→ 出力パラメータ
 * 各段はバネ・ダンパー系。freq で追従の速さ、zeta で減衰（暴れ具合）が決まる。
 * ========================================================================== */

export class PendulumRig {
  /**
   * @param {object} o
   * @param {string|Array<string|{id:string,scale:number}>} o.input
   *        入力パラメータ。複数指定すると重み付きで足し合わせる
   *        （実際のリグでも「角度 X ＋ 角度 Z」を入力にすることが多い）
   * @param {string[]} o.outputs   出力パラメータ ID（段数ぶん）
   * @param {number} [o.strength]  揺れの大きさ（出力の振り幅倍率）
   * @param {number} [o.freq]      追従の速さ [Hz]
   * @param {number} [o.zeta]      減衰比（1 未満で揺り戻しが出る）
   * @param {number} [o.inputScale] 入力全体の効き
   */
  constructor({
    input,
    outputs,
    strength = 1,
    freq = 1.2,
    zeta = 0.32,
    inputScale = 1,
  }) {
    this.inputs = (Array.isArray(input) ? input : [input]).map((v) =>
      typeof v === "string" ? { id: v, scale: 1 } : { scale: 1, ...v }
    );
    this.outputs = outputs.slice();
    this.strength = strength;
    this.freq = freq;
    this.zeta = zeta;
    this.inputScale = inputScale;
    this.segments = this.outputs.map(() => ({ a: 0, v: 0 }));
    /** グラフ表示用の履歴（[入力, 最終段出力]） */
    this.history = [];
    this.historyMax = 240;
    this._acc = 0;
  }

  reset() {
    for (const s of this.segments) {
      s.a = 0;
      s.v = 0;
    }
    this.history.length = 0;
    return this;
  }

  update(dt, params) {
    let sum = 0;
    let found = false;
    for (const src of this.inputs) {
      const p = params.get(src.id);
      if (!p) continue;
      found = true;
      sum += p.normalized * src.scale;
    }
    if (!found) return;
    const drive = clamp(sum * this.inputScale, -1.5, 1.5);

    /* 固定ステップに刻んで積分する（大きな dt でも破綻しない） */
    const STEP = 1 / 120;
    this._acc = Math.min(this._acc + dt, 0.25);
    while (this._acc >= STEP) {
      this._acc -= STEP;
      const omega = 2 * Math.PI * this.freq;
      for (let i = 0; i < this.segments.length; i++) {
        const seg = this.segments[i];
        /* 1 段目は入力を、2 段目以降は前の段の結果を追う */
        const target = i === 0 ? drive : this.segments[i - 1].a * 0.85;
        const acc =
          omega * omega * (target - seg.a) - 2 * this.zeta * omega * seg.v;
        seg.v += acc * STEP;
        seg.a += seg.v * STEP;
      }
    }

    for (let i = 0; i < this.outputs.length; i++) {
      const p = params.get(this.outputs[i]);
      if (!p) continue;
      const mid = (p.min + p.max) / 2;
      const half = (p.max - p.min) / 2;
      p.value = clamp(
        mid + this.segments[i].a * half * this.strength,
        p.min,
        p.max
      );
    }

    this.history.push([drive, this.segments[this.segments.length - 1].a]);
    if (this.history.length > this.historyMax) this.history.shift();
  }
}

/* ==========================================================================
 * 9. 自動モーション（呼吸・まばたき）
 * ========================================================================== */

export class AutoMotion {
  /**
   * @param {object} o
   * @param {string} [o.breath]   呼吸を書き込むパラメータ ID
   * @param {string[]} [o.blink]  まばたきを書き込むパラメータ ID
   */
  constructor({ breath = null, blink = [], breathCycle = 3.4 } = {}) {
    this.breath = breath;
    this.blink = blink.slice();
    this.breathCycle = breathCycle;
    this.t = 0;
    this.nextBlink = 2 + Math.random() * 3;
    this.blinkT = -1;
    this.blinkDur = 0.16;
  }

  update(dt, params) {
    this.t += dt;

    if (this.breath) {
      const p = params.get(this.breath);
      if (p) {
        const s = 0.5 - 0.5 * Math.cos((this.t / this.breathCycle) * Math.PI * 2);
        p.value = lerp(p.min, p.max, s);
      }
    }

    if (this.blink.length) {
      if (this.blinkT < 0 && this.t >= this.nextBlink) {
        this.blinkT = 0;
      }
      if (this.blinkT >= 0) {
        this.blinkT += dt;
        /* 閉じ 35% → 閉じたまま 10% → 開き 55% の非対称カーブ */
        const r = this.blinkT / this.blinkDur;
        let open = 1;
        if (r < 0.35) open = 1 - r / 0.35;
        else if (r < 0.45) open = 0;
        else if (r < 1) open = (r - 0.45) / 0.55;
        else {
          open = 1;
          this.blinkT = -1;
          this.nextBlink = this.t + 1.8 + Math.random() * 3.4;
        }
        for (const id of this.blink) {
          const p = params.get(id);
          if (p) p.value = lerp(p.min, p.max, clamp(open, 0, 1));
        }
      }
    }
  }
}

/* ==========================================================================
 * 10. 描画
 * ========================================================================== */

/**
 * 三角形 1 枚をテクスチャ付きで描く。
 * (u,v) はテクスチャのピクセル座標、(x,y) は画面座標。
 *
 *   x = a*u + c*v + e
 *   y = b*u + d*v + f
 *
 * の 6 未知数を 3 頂点の対応から解いて setTransform に渡す。
 */
function drawTexturedTriangle(ctx, img, p, q, r, pu, qu, ru, expand) {
  const du1 = qu.x - pu.x;
  const dv1 = qu.y - pu.y;
  const du2 = ru.x - pu.x;
  const dv2 = ru.y - pu.y;
  const det = du1 * dv2 - du2 * dv1;
  if (!det) return;

  const dx1 = q.x - p.x;
  const dx2 = r.x - p.x;
  const dy1 = q.y - p.y;
  const dy2 = r.y - p.y;

  const a = (dx1 * dv2 - dx2 * dv1) / det;
  const c = (du1 * dx2 - du2 * dx1) / det;
  const b = (dy1 * dv2 - dy2 * dv1) / det;
  const d = (du1 * dy2 - du2 * dy1) / det;
  const e = p.x - a * pu.x - c * pu.y;
  const f = p.y - b * pu.x - d * pu.y;

  /* 三角形の境目に白い筋が出るのを防ぐため、重心方向に少し膨らませて切り抜く */
  const cx = (p.x + q.x + r.x) / 3;
  const cy = (p.y + q.y + r.y) / 3;
  const grow = (pt) => {
    const vx = pt.x - cx;
    const vy = pt.y - cy;
    const len = Math.hypot(vx, vy) || 1;
    return { x: pt.x + (vx / len) * expand, y: pt.y + (vy / len) * expand };
  };
  const P = grow(p);
  const Q = grow(q);
  const R = grow(r);

  ctx.save();
  ctx.beginPath();
  ctx.moveTo(P.x, P.y);
  ctx.lineTo(Q.x, Q.y);
  ctx.lineTo(R.x, R.y);
  ctx.closePath();
  ctx.clip();
  ctx.transform(a, b, c, d, e, f);
  ctx.drawImage(img, 0, 0);
  ctx.restore();
}

export class Renderer {
  /**
   * @param {HTMLCanvasElement} canvas
   * @param {object} [o]
   * @param {number} [o.expand=0.6] 三角形の膨らませ量（継ぎ目対策）
   */
  constructor(canvas, { expand = 0.6 } = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.expand = expand;
    this.view = { scale: 1, tx: 0, ty: 0 };
    this.dpr = 1;
  }

  /**
   * CSS サイズと DPR に合わせてバッキングストアを設定し、
   * モデル座標 modelRect が収まるビュー変換を作る。
   */
  fit(cssWidth, cssHeight, modelRect, pad = 8) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.dpr = dpr;
    this.canvas.width = Math.round(cssWidth * dpr);
    this.canvas.height = Math.round(cssHeight * dpr);
    this.canvas.style.width = cssWidth + "px";
    this.canvas.style.height = cssHeight + "px";

    const sx = (cssWidth - pad * 2) / modelRect.w;
    const sy = (cssHeight - pad * 2) / modelRect.h;
    const scale = Math.min(sx, sy);
    this.view = {
      scale,
      tx: (cssWidth - modelRect.w * scale) / 2 - modelRect.x * scale,
      ty: (cssHeight - modelRect.h * scale) / 2 - modelRect.y * scale,
    };
    return this;
  }

  /** モデル座標 → CSS ピクセル座標 */
  toScreen(p) {
    return {
      x: p.x * this.view.scale + this.view.tx,
      y: p.y * this.view.scale + this.view.ty,
    };
  }

  /** CSS ピクセル座標 → モデル座標（マウス操作用） */
  toModel(p) {
    return {
      x: (p.x - this.view.tx) / this.view.scale,
      y: (p.y - this.view.ty) / this.view.scale,
    };
  }

  clear() {
    const { ctx, canvas } = this;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    /* 以降の描画は CSS ピクセル単位で書けるようにしておく */
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    return this;
  }

  /** モデル 1 体を描く */
  drawModel(model) {
    for (const mesh of model.meshes) {
      if (!mesh.visible || mesh.opacity <= 0) continue;
      this.drawMesh(mesh);
    }
    return this;
  }

  drawMesh(mesh) {
    const { ctx } = this;
    const pts = mesh.worldVerts().map((p) => this.toScreen(p));

    ctx.save();
    ctx.globalAlpha = mesh.opacity;

    if (mesh.texture) {
      const img = mesh.texture;
      const uv = mesh.uvs.map((t) => ({
        x: t.u * img.width,
        y: t.v * img.height,
      }));
      for (const [i, j, k] of mesh.tris) {
        drawTexturedTriangle(
          ctx,
          img,
          pts[i],
          pts[j],
          pts[k],
          uv[i],
          uv[j],
          uv[k],
          this.expand
        );
      }
    } else if (mesh.fill) {
      ctx.fillStyle = mesh.fill;
      for (const [i, j, k] of mesh.tris) {
        ctx.beginPath();
        ctx.moveTo(pts[i].x, pts[i].y);
        ctx.lineTo(pts[j].x, pts[j].y);
        ctx.lineTo(pts[k].x, pts[k].y);
        ctx.closePath();
        ctx.fill();
      }
    }

    ctx.restore();
    return this;
  }

  /** メッシュのワイヤーフレーム */
  drawWireframe(mesh, { color = "#0f8f96", width = 1, vertices = true } = {}) {
    const { ctx } = this;
    const pts = mesh.worldVerts().map((p) => this.toScreen(p));

    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.globalAlpha = 0.85;
    ctx.beginPath();
    for (const [i, j, k] of mesh.tris) {
      ctx.moveTo(pts[i].x, pts[i].y);
      ctx.lineTo(pts[j].x, pts[j].y);
      ctx.lineTo(pts[k].x, pts[k].y);
      ctx.closePath();
    }
    ctx.stroke();

    if (vertices) {
      ctx.fillStyle = color;
      for (const p of pts) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, 2.4, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.restore();
    return this;
  }

  /** ワープデフォーマの制御格子 */
  drawWarpGrid(
    warp,
    { color = "#6b4ea8", handle = 5, highlight = -1, showBase = false } = {}
  ) {
    const { ctx } = this;
    const pts = warp.worldPoints().map((p) => this.toScreen(p));
    const { cols, rows } = warp;

    ctx.save();

    if (showBase) {
      const base = warp.basePoints.map((p) => this.toScreen(warp.toModel(p)));
      ctx.strokeStyle = color;
      ctx.globalAlpha = 0.25;
      ctx.setLineDash([3, 3]);
      ctx.lineWidth = 1;
      strokeGrid(ctx, base, cols, rows);
      ctx.setLineDash([]);
    }

    ctx.globalAlpha = 0.9;
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.4;
    strokeGrid(ctx, pts, cols, rows);

    for (let k = 0; k < pts.length; k++) {
      const isEdge =
        k % cols === 0 ||
        k % cols === cols - 1 ||
        k < cols ||
        k >= cols * (rows - 1);
      ctx.beginPath();
      ctx.arc(pts[k].x, pts[k].y, k === highlight ? handle + 2 : handle, 0, Math.PI * 2);
      ctx.fillStyle = k === highlight ? "#fff" : isEdge ? color : "#fff";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = color;
      ctx.stroke();
    }
    ctx.restore();
    return this;
  }

  /** 回転デフォーマの基準点と向き */
  drawRotationHandle(rot, { color = "#b26a00", radius = 26 } = {}) {
    const { ctx } = this;
    const o = this.toScreen(rot.worldOrigin());

    ctx.save();
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = 1.5;

    ctx.globalAlpha = 0.35;
    ctx.beginPath();
    ctx.arc(o.x, o.y, radius, 0, Math.PI * 2);
    ctx.stroke();

    ctx.globalAlpha = 1;
    ctx.beginPath();
    ctx.moveTo(o.x, o.y);
    ctx.lineTo(
      o.x + Math.cos(rot.angle) * radius,
      o.y + Math.sin(rot.angle) * radius
    );
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(o.x, o.y, 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(o.x, o.y, 8, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
    return this;
  }

  /** 補助線・ラベル */
  label(modelPt, text, { color = "#6b665d", dx = 0, dy = 0 } = {}) {
    const p = this.toScreen(modelPt);
    const { ctx } = this;
    ctx.save();
    ctx.font =
      '600 11px "Hiragino Kaku Gothic ProN", "Noto Sans JP", system-ui, sans-serif';
    ctx.fillStyle = color;
    ctx.textBaseline = "middle";
    ctx.fillText(text, p.x + dx, p.y + dy);
    ctx.restore();
    return this;
  }

  guideLine(a, b, { color = "#8f8a80", dash = [4, 4], width = 1 } = {}) {
    const p = this.toScreen(a);
    const q = this.toScreen(b);
    const { ctx } = this;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.beginPath();
    ctx.moveTo(p.x, p.y);
    ctx.lineTo(q.x, q.y);
    ctx.stroke();
    ctx.restore();
    return this;
  }
}

function strokeGrid(ctx, pts, cols, rows) {
  ctx.beginPath();
  for (let j = 0; j < rows; j++) {
    for (let i = 0; i < cols; i++) {
      const p = pts[j * cols + i];
      if (i === 0) ctx.moveTo(p.x, p.y);
      else ctx.lineTo(p.x, p.y);
    }
  }
  for (let i = 0; i < cols; i++) {
    for (let j = 0; j < rows; j++) {
      const p = pts[j * cols + i];
      if (j === 0) ctx.moveTo(p.x, p.y);
      else ctx.lineTo(p.x, p.y);
    }
  }
  ctx.stroke();
}

/* ==========================================================================
 * 11. SVG テクスチャの読み込み
 * ========================================================================== */

/**
 * SVG 文字列をラスタライズして <img> を返す。
 * 教材のパーツはすべて自作 SVG なので、外部ファイル取得は発生しない。
 *
 * @param {string} svg     SVG のソース。<svg> 要素ごとでも、<path> などの
 *                         中身の断片だけでもよい（断片なら自動で包む）。
 * @param {number} w       モデル座標での幅
 * @param {number} h       モデル座標での高さ
 * @param {number} [ss=2]  ラスタライズ倍率（拡大しても粗くならないように）
 */
export function loadSvgTexture(svg, w, h, ss = 2) {
  return new Promise((resolve, reject) => {
    const inner = svg.replace(/\s+/g, " ").trim();
    const head =
      `<svg xmlns="http://www.w3.org/2000/svg" width="${w * ss}" ` +
      `height="${h * ss}" viewBox="0 0 ${w} ${h}"`;
    const doc = inner.startsWith("<svg")
      ? inner.replace("<svg", head)
      : `${head}>${inner}</svg>`;

    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () =>
      reject(new Error("SVG テクスチャの読み込みに失敗しました"));
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(doc);
  });
}

/** { name: {svg, rect} } をまとめてテクスチャ化する */
export async function loadParts(defs, ss = 2) {
  const out = {};
  await Promise.all(
    Object.keys(defs).map(async (key) => {
      const d = defs[key];
      out[key] = await loadSvgTexture(d.svg, d.rect.w, d.rect.h, ss);
    })
  );
  return out;
}

/* ==========================================================================
 * 12. アニメーションループ
 * ========================================================================== */

/**
 * 必要なときだけ回る描画ループ。
 *   loop.request()  … 1 フレームだけ描く（スライダー操作時）
 *   loop.play()     … 連続再生（呼吸・物理演算・自動モーション）
 */
export class Loop {
  /** @param {(dt:number)=>void} render */
  constructor(render) {
    this.render = render;
    this.playing = false;
    this.pending = false;
    this.last = 0;
    this._tick = this._tick.bind(this);
  }

  /**
   * 1 フレームだけ描く。
   * 再生中でも必ず 1 枚予約する（再生中だからと省くと、直後に pause された
   * ときに描き直しが行われず空のままになる）。
   */
  request() {
    if (this.pending) return;
    this.pending = true;
    requestAnimationFrame(() => {
      this.pending = false;
      this.render(0);
    });
  }

  play() {
    if (this.playing) return;
    this.playing = true;
    this.last = performance.now();
    /* すぐ pause されても中身が空にならないよう、1 枚は同期で描いておく */
    this.render(0);
    requestAnimationFrame(this._tick);
  }

  pause() {
    this.playing = false;
  }

  toggle() {
    if (this.playing) this.pause();
    else this.play();
    return this.playing;
  }

  _tick(now) {
    if (!this.playing) return;
    /* タブ復帰などで巨大な dt が来ても暴れないように上限を設ける */
    const dt = Math.min((now - this.last) / 1000, 1 / 20);
    this.last = now;
    this.render(dt);
    requestAnimationFrame(this._tick);
  }
}
