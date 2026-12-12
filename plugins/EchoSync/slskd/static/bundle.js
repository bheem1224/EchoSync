var tl = Object.defineProperty;
var rs = (e) => {
  throw TypeError(e);
};
var rl = (e, t, r) => t in e ? tl(e, t, { enumerable: !0, configurable: !0, writable: !0, value: r }) : e[t] = r;
var L = (e, t, r) => rl(e, typeof t != "symbol" ? t + "" : t, r), Gr = (e, t, r) => t.has(e) || rs("Cannot " + r);
var a = (e, t, r) => (Gr(e, t, "read from private field"), r ? r.call(e) : t.get(e)), x = (e, t, r) => t.has(e) ? rs("Cannot add the same private member more than once") : t instanceof WeakSet ? t.add(e) : t.set(e, r), w = (e, t, r, n) => (Gr(e, t, "write to private field"), n ? n.call(e, r) : t.set(e, r), r), $ = (e, t, r) => (Gr(e, t, "access private method"), r);
var _s;
typeof window < "u" && ((_s = window.__svelte ?? (window.__svelte = {})).v ?? (_s.v = /* @__PURE__ */ new Set())).add("5");
let Nt = !1, nl = !1;
function sl() {
  Nt = !0;
}
sl();
const il = 2, ll = 8, al = 1, ol = 2, gs = "[", ms = "[!", ns = "[?", ws = "]", Je = {}, Y = Symbol("uninitialized"), fl = "http://www.w3.org/1999/xhtml", $s = !1;
var ul = Array.isArray, cl = Array.prototype.indexOf, Gt = Array.prototype.includes, dl = Array.from, wr = Object.keys, Jt = Object.defineProperty, ft = Object.getOwnPropertyDescriptor, ks = Object.getOwnPropertyDescriptors, hl = Object.prototype, vl = Array.prototype, kn = Object.getPrototypeOf, ss = Object.isExtensible;
const pl = () => {
};
function _l(e) {
  return e();
}
function sn(e) {
  for (var t = 0; t < e.length; t++)
    e[t]();
}
function xs() {
  var e, t, r = new Promise((n, s) => {
    e = n, t = s;
  });
  return { promise: r, resolve: e, reject: t };
}
const G = 2, At = 4, sr = 8, Es = 1 << 24, pe = 16, Ae = 32, Fe = 64, ln = 128, xn = 256, be = 512, H = 1024, F = 2048, fe = 4096, ue = 8192, K = 16384, dt = 32768, $r = 1 << 25, Ot = 65536, kr = 1 << 17, bl = 1 << 18, ht = 1 << 19, Ss = 1 << 20, xr = 1 << 21, mt = 1 << 22, Ke = 1 << 23, wt = Symbol("$state"), qs = Symbol("component"), Ts = Symbol("legacy props"), yl = Symbol(""), _r = Symbol("attributes"), an = Symbol("class"), gl = Symbol("style"), jt = Symbol("text"), Ht = Symbol("form reset"), ir = new class extends Error {
  constructor() {
    super(...arguments);
    L(this, "name", "StaleReactionError");
    L(this, "message", "The reaction that called `getAbortSignal()` was re-run or destroyed");
  }
}();
var bs;
const As = (
  // We gotta write it like this because after downleveling the pure comment may end up in the wrong location
  !!((bs = globalThis.document) != null && bs.contentType) && /* @__PURE__ */ globalThis.document.contentType.includes("xml")
), Rr = 3, Cr = 8;
function ml() {
  console.warn("https://svelte.dev/e/derived_inert");
}
function Nr(e) {
  console.warn("https://svelte.dev/e/hydration_mismatch");
}
function wl() {
  console.warn("https://svelte.dev/e/svelte_boundary_reset_noop");
}
let N = !1;
function yt(e) {
  N = e;
}
let O;
function ye(e) {
  if (e === null)
    throw Nr(), Je;
  return O = e;
}
function En() {
  return ye(/* @__PURE__ */ ze(O));
}
function M(e) {
  if (N) {
    if (/* @__PURE__ */ ze(O) !== null)
      throw Nr(), Je;
    O = e;
  }
}
function _t(e = 1) {
  if (N) {
    for (var t = e, r = O; t--; )
      r = /** @type {TemplateNode} */
      /* @__PURE__ */ ze(r);
    O = r;
  }
}
function Os(e = !0) {
  for (var t = 0, r = O; ; ) {
    if (r.nodeType === Cr) {
      var n = (
        /** @type {Comment} */
        r.data
      );
      if (n === ws) {
        if (t === 0) return r;
        t -= 1;
      } else (n === gs || n === ms || // "[1", "[2", etc. for if blocks
      n[0] === "[" && !isNaN(Number(n.slice(1)))) && (t += 1);
    }
    var s = (
      /** @type {TemplateNode} */
      /* @__PURE__ */ ze(r)
    );
    e && r.remove(), r = s;
  }
}
function Rs(e) {
  if (!e || e.nodeType !== Cr)
    throw Nr(), Je;
  return (
    /** @type {Comment} */
    e.data
  );
}
function Cs(e) {
  return e === this.v;
}
function $l(e, t) {
  return e != e ? t == t : e !== t || e !== null && typeof e == "object" || typeof e == "function";
}
function Ns(e) {
  return !$l(e, this.v);
}
function kl(e) {
  throw new Error("https://svelte.dev/e/lifecycle_outside_component");
}
function xl() {
  throw new Error("https://svelte.dev/e/async_derived_orphan");
}
function El(e) {
  throw new Error("https://svelte.dev/e/effect_in_teardown");
}
function Sl() {
  throw new Error("https://svelte.dev/e/effect_in_unowned_derived");
}
function ql(e) {
  throw new Error("https://svelte.dev/e/effect_orphan");
}
function Tl() {
  throw new Error("https://svelte.dev/e/effect_update_depth_exceeded");
}
function Al() {
  throw new Error("https://svelte.dev/e/hydration_failed");
}
function Ol(e) {
  throw new Error("https://svelte.dev/e/props_invalid_value");
}
function Rl() {
  throw new Error("https://svelte.dev/e/state_descriptors_fixed");
}
function Cl() {
  throw new Error("https://svelte.dev/e/state_prototype_fixed");
}
function Nl() {
  throw new Error("https://svelte.dev/e/state_unsafe_mutation");
}
function Pl() {
  throw new Error("https://svelte.dev/e/svelte_boundary_reset_onerror");
}
let I = null;
function Rt(e) {
  I = e;
}
function Ps(e, t = !1, r) {
  I = {
    p: I,
    i: !1,
    c: null,
    e: null,
    s: e,
    x: null,
    r: (
      /** @type {Effect} */
      S
    ),
    l: Nt && !t ? { s: null, u: null, $: [] } : null
  };
}
function Ls(e) {
  var t = (
    /** @type {ComponentContext} */
    I
  ), r = t.e;
  if (r !== null) {
    t.e = null;
    for (var n of r)
      ni(n);
  }
  return e !== void 0 && (t.x = e), t.i = !0, I = t.p, Ms(e);
}
function Ms(e = {}) {
  return Jt(e, qs, { value: !0 }), e;
}
function lr() {
  return !Nt || I !== null && I.l === null;
}
let rt = [];
function Ds() {
  var e = rt;
  rt = [], sn(e);
}
function Ie(e) {
  if (rt.length === 0 && !Ut) {
    var t = rt;
    queueMicrotask(() => {
      t === rt && Ds();
    });
  }
  rt.push(e);
}
function Ll() {
  for (; rt.length > 0; )
    Ds();
}
const Ml = -7169;
function j(e, t) {
  e.f = e.f & Ml | t;
}
function Sn(e) {
  (e.f & be) !== 0 || e.deps === null ? j(e, H) : j(e, fe);
}
function Is(e, t, r) {
  (e.f & F) !== 0 ? t.add(e) : (e.f & fe) !== 0 && r.add(e), j(e, H);
}
let is = !1;
function js() {
  is || (is = !0, document.addEventListener(
    "reset",
    (e) => {
      Promise.resolve().then(() => {
        var t;
        if (!e.defaultPrevented)
          for (
            const r of
            /**@type {HTMLFormElement} */
            e.target.elements
          )
            (t = r[Ht]) == null || t.call(r);
      });
    },
    // In the capture phase to guarantee we get noticed of it (no possibility of stopPropagation)
    { capture: !0 }
  ));
}
function Pt(e) {
  var t = q, r = S;
  ce(null), Oe(null);
  try {
    return e();
  } finally {
    ce(t), Oe(r);
  }
}
function Fs(e, t, r, n = r) {
  e.addEventListener(t, () => Pt(r));
  const s = (
    /** @type {any} */
    e[Ht]
  );
  s ? e[Ht] = () => {
    s(), n(!0);
  } : e[Ht] = () => n(!0), js();
}
function Dl(e, t, r, n) {
  const s = lr() ? qn : zs;
  var i = e.filter((d) => !d.settled), l = t.map(s);
  if (r.length === 0 && i.length === 0) {
    n(l);
    return;
  }
  var o = (
    /** @type {Effect} */
    S
  ), f = Il(), u = i.length === 1 ? i[0].promise : i.length > 1 ? Promise.all(i.map((d) => d.promise)) : null;
  function v(d) {
    if ((o.f & K) === 0) {
      f();
      try {
        n([...l, ...d]);
      } catch (p) {
        Se(p, o);
      }
      Er();
    }
  }
  var c = Bs();
  if (r.length === 0) {
    u.then(() => v([])).finally(c);
    return;
  }
  function k() {
    Promise.all(r.map((d) => /* @__PURE__ */ jl(d))).then(v).catch((d) => Se(d, o)).finally(c);
  }
  u ? u.then(() => {
    if ((o.f & K) !== 0) {
      c();
      return;
    }
    f(), k(), Er();
  }) : k();
}
function Il() {
  var e = (
    /** @type {Effect} */
    S
  ), t = q, r = I, n = (
    /** @type {Batch} */
    g
  );
  return function(i = !0) {
    Oe(e), ce(t), Rt(r), i && (e.f & K) === 0 && (n == null || n.activate(), n == null || n.apply());
  };
}
function Er(e = !0) {
  Oe(null), ce(null), Rt(null), e && (g == null || g.deactivate());
}
function Bs() {
  var e = (
    /** @type {Effect} */
    S
  ), t = e.b, r = (
    /** @type {Batch} */
    g
  ), n = !!(t != null && t.is_rendered());
  return t == null || t.update_pending_count(1, r), r.increment(n, e), () => {
    t == null || t.update_pending_count(-1, r), r.decrement(n, e);
  };
}
// @__NO_SIDE_EFFECTS__
function qn(e) {
  var t = G | F;
  return S !== null && (S.f |= ht), {
    ctx: I,
    deps: null,
    effects: null,
    equals: Cs,
    f: t,
    fn: e,
    reactions: null,
    rv: 0,
    v: (
      /** @type {V} */
      Y
    ),
    wv: 0,
    parent: S,
    ac: null
  };
}
const Ft = Symbol("obsolete");
// @__NO_SIDE_EFFECTS__
function jl(e, t, r) {
  let n = (
    /** @type {Effect | null} */
    S
  );
  n === null && xl();
  var s = (
    /** @type {Promise<V>} */
    /** @type {unknown} */
    void 0
  ), i = ar(
    /** @type {V} */
    Y
  ), l = !q, o = /* @__PURE__ */ new Set();
  return ta(() => {
    var d, p;
    var f = (
      /** @type {Effect} */
      S
    ), u = xs();
    s = u.promise;
    try {
      Promise.resolve(e()).then(u.resolve, (_) => {
        _ !== ir && u.reject(_);
      }).finally(Er);
    } catch (_) {
      u.reject(_), Er();
    }
    var v = (
      /** @type {Batch} */
      g
    );
    if (l) {
      if ((f.f & dt) !== 0)
        var c = Bs();
      if (
        // boundary can be null if the async derived is inside an $effect.root not connected to the component render tree
        (d = n.b) != null && d.is_rendered()
      )
        (p = v.async_deriveds.get(f)) == null || p.reject(Ft);
      else
        for (const _ of o.values())
          _.reject(Ft);
      o.add(u), v.async_deriveds.set(f, u);
    }
    const k = (_, E = void 0) => {
      c == null || c(), o.delete(u), E !== Ft && (v.activate(), E ? (i.f |= Ke, qr(i, E)) : ((i.f & Ke) !== 0 && (i.f ^= Ke), qr(i, _)), v.deactivate());
    };
    u.promise.then(k, (_) => k(null, _ || "unknown"));
  }), ri(() => {
    for (const f of o)
      f.reject(Ft);
  }), new Promise((f) => {
    function u(v) {
      function c() {
        v === s ? f(i) : u(s);
      }
      v.then(c, c);
    }
    u(s);
  });
}
// @__NO_SIDE_EFFECTS__
function zs(e) {
  const t = /* @__PURE__ */ qn(e);
  return t.equals = Ns, t;
}
function Fl(e) {
  var t = e.effects;
  if (t !== null) {
    e.effects = null;
    for (var r = 0; r < t.length; r += 1)
      Z(
        /** @type {Effect} */
        t[r]
      );
  }
}
function Tn(e) {
  var t, r = S, n = e.parent;
  if (!Be && n !== null && e.v !== Y && // if it was never evaluated before, it's guaranteed to fail downstream, so we try to execute instead
  (n.f & (K | ue)) !== 0)
    return ml(), e.v;
  Oe(n);
  try {
    Fl(e), t = hi(e);
  } finally {
    Oe(r);
  }
  return t;
}
function Ys(e) {
  var t = Tn(e);
  if (!e.equals(t) && (e.wv = ci(), (!(g != null && g.is_fork) || e.deps === null) && (g !== null ? (g.capture(e, t, !0), Ge == null || Ge.capture(e, t, !0)) : e.v = t, e.deps === null))) {
    j(e, H);
    return;
  }
  Be || (U !== null ? (Pn() || g != null && g.is_fork) && U.set(e, t) : Sn(e));
}
function Bl(e) {
  var t;
  if (e.effects !== null)
    for (const r of e.effects)
      (r.teardown || r.ac) && ((t = r.teardown) == null || t.call(r), r.ac !== null && Pt(() => {
        r.ac.abort(ir), r.ac = null;
      }), r.fn !== null && (r.teardown = pl), Xt(r, 0), Ln(r));
}
function Hs(e) {
  if (e.effects !== null)
    for (const t of e.effects)
      t.teardown && t.fn !== null && Ct(t);
}
let Jr = null, pt = null, g = null, Ge = null, U = null, on = null, Ut = !1, Xr = !1, Wt = null, br = null;
var ls = 0;
let zl = 1;
var $t, We, st, kt, xt, Et, Pe, St, Q, Zt, Le, he, ke, qt, it, A, fn, un, Bt, cn, Us, Ws, bt, Yl, zt;
const Tr = class Tr {
  constructor() {
    x(this, A);
    L(this, "id", zl++);
    /** True as soon as `#process` was called */
    x(this, $t, !1);
    L(this, "linked", !0);
    /** @type {Batch | null} */
    x(this, We, null);
    /** @type {Batch | null} */
    x(this, st, null);
    /** @type {Map<Effect, ReturnType<typeof deferred<any>>>} */
    L(this, "async_deriveds", /* @__PURE__ */ new Map());
    /**
     * The current values of any signals that are updated in this batch.
     * Tuple format: [value, is_derived] (note: is_derived is false for deriveds, too, if they were overridden via assignment)
     * They keys of this map are identical to `this.#previous`
     * @type {Map<Value, [any, boolean]>}
     */
    L(this, "current", /* @__PURE__ */ new Map());
    /**
     * The values of any signals (sources and deriveds) that are updated in this batch _before_ those updates took place.
     * They keys of this map are identical to `this.#current`
     * @type {Map<Value, any>}
     */
    L(this, "previous", /* @__PURE__ */ new Map());
    /**
     * When the batch is committed (and the DOM is updated), we need to remove old branches
     * and append new ones by calling the functions added inside (if/each/key/etc) blocks
     * @type {Set<(batch: Batch) => void>}
     */
    x(this, kt, /* @__PURE__ */ new Set());
    /**
     * If a fork is discarded, we need to destroy any effects that are no longer needed
     * @type {Set<(batch: Batch) => void>}
     */
    x(this, xt, /* @__PURE__ */ new Set());
    /**
     * The number of async effects that are currently in flight
     */
    x(this, Et, 0);
    /**
     * Async effects that are currently in flight, _not_ inside a pending boundary
     * @type {Map<Effect, number>}
     */
    x(this, Pe, /* @__PURE__ */ new Map());
    /**
     * A deferred that resolves when the batch is committed, used with `settled()`
     * TODO replace with Promise.withResolvers once supported widely enough
     * @type {{ promise: Promise<void>, resolve: (value?: any) => void, reject: (reason: unknown) => void } | null}
     */
    x(this, St, null);
    /**
     * Effects that were scheduled in this batch but not yet 'resolved' into the
     * root effects that need to be flushed. Resolving — the upwards traversal that
     * marks the path to each effect on the shared effect tree (see #resolve) — is
     * deferred until the batch is processed, so that the markers are created and
     * consumed within a single traversal. Scheduling into other batches (which can
     * happen concurrently, e.g. while a batch is committed) can therefore never
     * observe (and be confused by) this batch's markers.
     * May contain duplicates — deduplication happens during resolving
     * @type {Effect[]}
     */
    x(this, Q, []);
    /**
     * Effects created while this batch was active.
     * @type {Effect[]}
     */
    x(this, Zt, []);
    /**
     * Deferred effects (which run after async work has completed) that are DIRTY
     * @type {Set<Effect>}
     */
    x(this, Le, /* @__PURE__ */ new Set());
    /**
     * Deferred effects that are MAYBE_DIRTY
     * @type {Set<Effect>}
     */
    x(this, he, /* @__PURE__ */ new Set());
    /**
     * A map of branches that still exist, but will be destroyed when this batch
     * is committed — we skip over these during `process`.
     * The value contains child effects that were dirty/maybe_dirty before being reset,
     * so they can be rescheduled if the branch survives.
     * @type {Map<Effect, { d: Effect[], m: Effect[] }>}
     */
    x(this, ke, /* @__PURE__ */ new Map());
    /**
     * Inverse of #skipped_branches which we need to tell prior batches to unskip them when committing
     * @type {Set<Effect>}
     */
    x(this, qt, /* @__PURE__ */ new Set());
    L(this, "is_fork", !1);
    x(this, it, !1);
    pt === null ? Jr = pt = this : (w(pt, st, this), w(this, We, pt)), pt = this;
  }
  /**
   * Add an effect to the #skipped_branches map and reset its children
   * @param {Effect} effect
   */
  skip_effect(t) {
    a(this, ke).has(t) || a(this, ke).set(t, { d: [], m: [] }), a(this, qt).delete(t);
  }
  /**
   * Remove an effect from the #skipped_branches map and reschedule
   * any tracked dirty/maybe_dirty child effects
   * @param {Effect} effect
   * @param {(e: Effect) => void} callback
   */
  unskip_effect(t, r = (n) => this.schedule(n)) {
    var n = a(this, ke).get(t);
    if (n) {
      a(this, ke).delete(t);
      for (var s of n.d)
        j(s, F), r(s);
      for (s of n.m)
        j(s, fe), r(s);
    }
    a(this, qt).add(t);
  }
  /**
   * Associate a change to a given source with the current
   * batch, noting its previous and current values
   * @param {Value} source
   * @param {any} value
   * @param {boolean} [is_derived]
   */
  capture(t, r, n = !1) {
    t.v !== Y && !this.previous.has(t) && this.previous.set(t, t.v), (t.f & Ke) === 0 && (this.current.set(t, [r, n]), U == null || U.set(t, r)), this.is_fork || (t.v = r);
  }
  activate() {
    g = this;
  }
  deactivate() {
    g = null, U = null;
  }
  flush() {
    try {
      Xr = !0, g = this, $(this, A, Bt).call(this);
    } finally {
      ls = 0, on = null, Wt = null, br = null, Xr = !1, g = null, U = null, qe.clear();
    }
  }
  discard() {
    var t;
    for (const r of a(this, xt)) r(this);
    a(this, xt).clear();
    for (const r of this.async_deriveds.values())
      r.reject(Ft);
    $(this, A, zt).call(this), (t = a(this, St)) == null || t.resolve();
  }
  /**
   * @param {Effect} effect
   */
  register_created_effect(t) {
    a(this, Zt).push(t);
  }
  /**
   * @param {boolean} blocking
   * @param {Effect} effect
   */
  increment(t, r) {
    if (w(this, Et, a(this, Et) + 1), t) {
      let n = a(this, Pe).get(r) ?? 0;
      a(this, Pe).set(r, n + 1);
    }
  }
  /**
   * @param {boolean} blocking
   * @param {Effect} effect
   */
  decrement(t, r) {
    if (w(this, Et, a(this, Et) - 1), t) {
      let n = a(this, Pe).get(r) ?? 0;
      n === 1 ? a(this, Pe).delete(r) : a(this, Pe).set(r, n - 1);
    }
    a(this, it) || (w(this, it, !0), Ie(() => {
      w(this, it, !1), this.linked && this.flush();
    }));
  }
  /**
   * @param {Set<Effect>} dirty_effects
   * @param {Set<Effect>} maybe_dirty_effects
   */
  transfer_effects(t, r) {
    for (const n of t)
      a(this, Le).add(n);
    for (const n of r)
      a(this, he).add(n);
    t.clear(), r.clear();
  }
  /** @param {(batch: Batch) => void} fn */
  oncommit(t) {
    a(this, kt).add(t);
  }
  /** @param {(batch: Batch) => void} fn */
  ondiscard(t) {
    a(this, xt).add(t);
  }
  settled() {
    return (a(this, St) ?? w(this, St, xs())).promise;
  }
  static ensure() {
    if (g === null) {
      const t = g = new Tr();
      !Xr && !Ut && Ie(() => {
        a(t, $t) || t.flush();
      });
    }
    return g;
  }
  apply() {
    {
      U = null;
      return;
    }
  }
  /**
   *
   * @param {Effect} effect
   */
  schedule(t) {
    var r;
    if (on = t, (r = t.b) != null && r.is_pending && (t.f & (At | sr | Es)) !== 0 && (t.f & dt) === 0) {
      t.b.defer_effect(t);
      return;
    }
    a(this, Q).push(t);
  }
};
$t = new WeakMap(), We = new WeakMap(), st = new WeakMap(), kt = new WeakMap(), xt = new WeakMap(), Et = new WeakMap(), Pe = new WeakMap(), St = new WeakMap(), Q = new WeakMap(), Zt = new WeakMap(), Le = new WeakMap(), he = new WeakMap(), ke = new WeakMap(), qt = new WeakMap(), it = new WeakMap(), A = new WeakSet(), fn = function() {
  if (this.is_fork) return !0;
  for (const n of a(this, Pe).keys()) {
    for (var t = n, r = !1; t.parent !== null; ) {
      if (a(this, ke).has(t)) {
        r = !0;
        break;
      }
      t = t.parent;
    }
    if (!r)
      return !0;
  }
  return !1;
}, /**
 * Convert the effects that were scheduled in this batch into the root effects
 * that need to be traversed, marking the path to each effect (by clearing the
 * `CLEAN` flag on ancestor branches) so that the traversal can find them.
 * This happens right before traversal rather than at scheduling time, so that
 * the markers left on the (shared) effect tree are created and consumed within
 * a single traversal — scheduling into other batches can never observe them
 * @returns {Effect[]}
 */
un = function() {
  var t = [];
  for (const i of a(this, Q))
    if (!((i.f & K) !== 0 || (i.f & (F | fe)) === 0)) {
      for (var r = i, n = !1; r.parent !== null; ) {
        r = r.parent;
        var s = r.f;
        if ((s & (Fe | Ae)) !== 0) {
          if ((s & H) === 0) {
            n = !0;
            break;
          }
          r.f ^= H;
        }
      }
      n || t.push(r);
    }
  return w(this, Q, []), t;
}, Bt = function() {
  var o, f, u, v;
  w(this, $t, !0);
  for (const c of a(this, Le))
    a(this, he).delete(c), j(c, F), this.schedule(c);
  for (const c of a(this, he))
    j(c, fe), this.schedule(c);
  this.apply();
  for (var t = Wt = [], r = [], n = br = []; a(this, Q).length > 0; ) {
    ls++ > 1e3 && ($(this, A, zt).call(this), Hl());
    for (const c of $(this, A, un).call(this))
      try {
        $(this, A, cn).call(this, c, t, r);
      } catch (k) {
        throw Gs(c), $(this, A, fn).call(this) || this.discard(), k;
      }
  }
  if (g = null, n.length > 0) {
    var s = Tr.ensure();
    for (const c of n)
      s.schedule(c);
  }
  if (Wt = null, br = null, $(this, A, fn).call(this)) {
    $(this, A, bt).call(this, r), $(this, A, bt).call(this, t);
    for (const [c, k] of a(this, ke))
      Ks(c, k);
    n.length > 0 && /** @type {unknown} */
    $(o = g, A, Bt).call(o);
    return;
  }
  const i = $(this, A, Us).call(this);
  if (i) {
    $(this, A, bt).call(this, r), $(this, A, bt).call(this, t), $(f = i, A, Ws).call(f, this);
    return;
  }
  a(this, Le).clear(), a(this, he).clear();
  for (const c of a(this, kt)) c(this);
  a(this, kt).clear(), Ge = this, as(r), as(t), Ge = null, (u = a(this, St)) == null || u.resolve();
  var l = (
    /** @type {Batch | null} */
    /** @type {unknown} */
    g
  );
  if (a(this, Et) === 0 && (a(this, Q).length === 0 || l !== null) && $(this, A, zt).call(this), a(this, Q).length > 0)
    if (l !== null) {
      for (const c of a(this, Q))
        a(l, Q).push(c);
      w(this, Q, []);
    } else
      l = this;
  l !== null && (qe.clear(), $(v = l, A, Bt).call(v));
}, /**
 * Traverse the effect tree, executing effects or stashing
 * them for later execution as appropriate
 * @param {Effect} root
 * @param {Effect[]} effects
 * @param {Effect[]} render_effects
 */
cn = function(t, r, n) {
  t.f ^= H;
  for (var s = t.first; s !== null; ) {
    var i = s.f, l = (i & (Ae | Fe)) !== 0, o = l && (i & H) !== 0, f = o || (i & ue) !== 0 || a(this, ke).has(s);
    if (!f && s.fn !== null) {
      l ? s.f ^= H : (i & At) !== 0 ? r.push(s) : or(s) && ((i & pe) !== 0 && a(this, he).add(s), Ct(s));
      var u = s.first;
      if (u !== null) {
        s = u;
        continue;
      }
    }
    for (; s !== null; ) {
      var v = s.next;
      if (v !== null) {
        s = v;
        break;
      }
      s = s.parent;
    }
  }
}, Us = function() {
  for (var t = a(this, We); t !== null; ) {
    if (!t.is_fork) {
      for (const [r, [, n]] of this.current)
        if (t.current.has(r) && !n)
          return t;
    }
    t = a(t, We);
  }
  return null;
}, /**
 * @param {Batch} batch
 */
Ws = function(t) {
  var n;
  for (const [s, i] of t.current)
    !this.previous.has(s) && t.previous.has(s) && this.previous.set(s, t.previous.get(s)), this.current.set(s, i);
  for (const [s, i] of t.async_deriveds) {
    const l = this.async_deriveds.get(s);
    l && i.promise.then(l.resolve).catch(l.reject);
  }
  t.async_deriveds.clear(), this.transfer_effects(a(t, Le), a(t, he));
  const r = (s) => {
    var i = s.reactions;
    if (i !== null && !((s.f & G) !== 0 && (s.f & (F | fe)) === 0))
      for (const f of i) {
        var l = f.f;
        if ((l & G) !== 0)
          r(
            /** @type {Derived} */
            f
          );
        else {
          var o = (
            /** @type {Effect} */
            f
          );
          l & (mt | pe) && !this.async_deriveds.has(o) && (a(this, he).delete(o), j(o, F), this.schedule(o));
        }
      }
  };
  for (const s of this.current.keys())
    r(s);
  this.oncommit(() => t.discard()), $(n = t, A, zt).call(n), g = this, $(this, A, Bt).call(this);
}, /**
 * @param {Effect[]} effects
 */
bt = function(t) {
  for (var r = 0; r < t.length; r += 1)
    Is(t[r], a(this, Le), a(this, he));
}, Yl = function() {
  var c, k;
  for (let d = Jr; d !== null; d = a(d, st)) {
    var t = d.id < this.id, r = [];
    for (const [p, [_, E]] of this.current) {
      if (d.current.has(p)) {
        var n = (
          /** @type {[any, boolean]} */
          d.current.get(p)[0]
        );
        if (t && _ !== n)
          d.current.set(p, [_, E]);
        else
          continue;
      }
      r.push(p);
    }
    if (t)
      for (const [p, _] of this.async_deriveds) {
        const E = d.async_deriveds.get(p);
        E && _.promise.then(E.resolve).catch(E.reject);
      }
    var s = [...d.current.keys()].filter(
      (p) => !/** @type {[any, boolean]} */
      d.current.get(p)[1]
    );
    if (!(!a(d, $t) || s.length === 0)) {
      var i = s.filter((p) => !this.current.has(p));
      if (i.length === 0)
        t && d.discard();
      else if (r.length > 0) {
        if (t)
          for (const p of a(this, qt))
            d.unskip_effect(p, (_) => {
              var E;
              (_.f & (pe | mt)) !== 0 ? d.schedule(_) : $(E = d, A, bt).call(E, [_]);
            });
        d.activate();
        var l = /* @__PURE__ */ new Set(), o = /* @__PURE__ */ new Map();
        for (var f of r)
          Vs(f, i, l, o);
        o = /* @__PURE__ */ new Map();
        var u = [...d.current].filter(([p, _]) => {
          const E = this.current.get(p);
          return E ? E[0] !== _[0] || E[1] !== _[1] : !0;
        }).map(([p]) => p);
        if (u.length > 0)
          for (const p of a(this, Zt))
            (p.f & (K | ue | kr)) === 0 && On(p, u, o) && ((p.f & (mt | pe)) !== 0 ? (j(p, F), d.schedule(p)) : a(d, Le).add(p));
        if (a(d, Q).length > 0 && !a(d, it)) {
          d.apply();
          for (var v of $(c = d, A, un).call(c))
            $(k = d, A, cn).call(k, v, [], []);
        }
        d.deactivate();
      }
    }
  }
}, zt = function() {
  if (this.linked) {
    var t = a(this, We), r = a(this, st);
    t === null ? Jr = r : w(t, st, r), r === null ? pt = t : w(r, We, t), this.linked = !1;
  }
};
let Xe = Tr;
function An(e) {
  var t = Ut, r = Ge;
  Ge = null, Ut = !0;
  try {
    for (var n; ; ) {
      if (Ll(), g === null)
        return (
          /** @type {T} */
          n
        );
      g.flush();
    }
  } finally {
    Ut = t, Ge = r;
  }
}
function Hl() {
  try {
    Tl();
  } catch (e) {
    Se(e, on);
  }
}
let de = null;
function as(e) {
  var t = e.length;
  if (t !== 0) {
    for (var r = 0; r < t; ) {
      var n = e[r++];
      if ((n.f & (K | ue)) === 0 && or(n) && (de = /* @__PURE__ */ new Set(), Ct(n), n.deps === null && n.first === null && n.nodes === null && n.teardown === null && n.ac === null && li(n), (de == null ? void 0 : de.size) > 0)) {
        qe.clear();
        for (const s of de) {
          if ((s.f & (K | ue)) !== 0) continue;
          const i = [s];
          let l = s.parent;
          for (; l !== null; )
            de.has(l) && (de.delete(l), i.push(l)), l = l.parent;
          for (let o = i.length - 1; o >= 0; o--) {
            const f = i[o];
            (f.f & (K | ue)) === 0 && Ct(f);
          }
        }
        de.clear();
      }
    }
    de = null;
  }
}
function Vs(e, t, r, n) {
  if (!r.has(e) && (r.add(e), e.reactions !== null))
    for (const s of e.reactions) {
      const i = s.f;
      (i & G) !== 0 ? Vs(
        /** @type {Derived} */
        s,
        t,
        r,
        n
      ) : (i & (mt | pe)) !== 0 && (i & F) === 0 && On(s, t, n) && (j(s, F), Rn(
        /** @type {Effect} */
        s
      ));
    }
}
function On(e, t, r) {
  const n = r.get(e);
  if (n !== void 0) return n;
  if (e.deps !== null)
    for (const s of e.deps) {
      if (Gt.call(t, s))
        return !0;
      if ((s.f & G) !== 0 && On(
        /** @type {Derived} */
        s,
        t,
        r
      ))
        return r.set(
          /** @type {Derived} */
          s,
          !0
        ), !0;
    }
  return r.set(e, !1), !1;
}
function Rn(e) {
  g.schedule(e);
}
function Ks(e, t) {
  if (!((e.f & Ae) !== 0 && (e.f & H) !== 0)) {
    (e.f & F) !== 0 ? t.d.push(e) : (e.f & fe) !== 0 && t.m.push(e), j(e, H);
    for (var r = e.first; r !== null; )
      Ks(r, t), r = r.next;
  }
}
function Gs(e) {
  j(e, H);
  for (var t = e.first; t !== null; )
    Gs(t), t = t.next;
}
let Sr = /* @__PURE__ */ new Set();
const qe = /* @__PURE__ */ new Map();
let Js = !1;
function ar(e, t) {
  var r = {
    f: 0,
    // TODO ideally we could skip this altogether, but it causes type errors
    v: e,
    reactions: null,
    equals: Cs,
    rv: 0,
    wv: 0
  };
  return r;
}
// @__NO_SIDE_EFFECTS__
function He(e, t) {
  const r = ar(e);
  return sa(r), r;
}
// @__NO_SIDE_EFFECTS__
function z(e, t = !1, r = !0) {
  var s;
  const n = ar(e);
  return t || (n.equals = Ns), Nt && r && I !== null && I.l !== null && ((s = I.l).s ?? (s.s = [])).push(n), n;
}
function y(e, t, r = !1) {
  q !== null && // since we are untracking the function inside `$inspect.with` we need to add this check
  // to ensure we error if state is set inside an inspect effect
  (!_e || (q.f & kr) !== 0) && lr() && (q.f & (G | pe | mt | kr)) !== 0 && (Te === null || !Te.has(e)) && Nl();
  let n = r ? gt(t) : t;
  return qr(e, n, br);
}
var tt = null, dn = 0;
function qr(e, t, r = null) {
  if (!e.equals(t)) {
    Be ? qe.set(e, t) : qe.has(e) || qe.set(e, e.v);
    var n = Xe.ensure();
    if (n.capture(e, t), (e.f & G) !== 0) {
      const s = (
        /** @type {Derived} */
        e
      );
      (e.f & F) !== 0 && Tn(s), U === null && Sn(s);
    }
    e.wv = ci(), tt = null, dn = 0, Xs(e, F, r), tt = null, lr() && S !== null && (S.f & H) !== 0 && (S.f & (Ae | Fe)) === 0 && (le === null ? ia([e]) : le.push(e)), !n.is_fork && Sr.size > 0 && !Js && Ul();
  }
  return t;
}
function Ul() {
  Js = !1;
  for (const e of Sr) {
    (e.f & H) !== 0 && j(e, fe);
    let t;
    try {
      t = or(e);
    } catch {
      t = !0;
    }
    t && Ct(e);
  }
  Sr.clear();
}
function Vt(e) {
  y(e, e.v + 1);
}
function Xs(e, t, r) {
  var n = e.reactions;
  if (n !== null) {
    var s = lr(), i = n.length;
    if (dn += i, dn > 1e5 && tt === null && (tt = /* @__PURE__ */ new Set()), tt !== null) {
      if (tt.has(e)) return;
      tt.add(e);
    }
    for (var l = 0; l < i; l++) {
      var o = n[l], f = o.f;
      if (!(!s && o === S)) {
        var u = (f & F) === 0;
        if (u && j(o, t), (f & kr) !== 0)
          Sr.add(
            /** @type {Effect} */
            o
          );
        else if ((f & G) !== 0) {
          var v = (
            /** @type {Derived} */
            o
          );
          U == null || U.delete(v), Xs(v, fe, r);
        } else if (u) {
          var c = (
            /** @type {Effect} */
            o
          );
          (f & pe) !== 0 && de !== null && de.add(c), r !== null ? r.push(c) : Rn(c);
        }
      }
    }
  }
}
function gt(e) {
  if (typeof e != "object" || e === null || wt in e || qs in e)
    return e;
  const t = kn(e);
  if (t !== hl && t !== vl)
    return e;
  var r = /* @__PURE__ */ new Map(), n = ul(e), s = /* @__PURE__ */ He(0), i = ut, l = (o) => {
    if (ut === i)
      return o();
    var f = q, u = ut;
    ce(null), cs(i);
    var v = o();
    return ce(f), cs(u), v;
  };
  return n && r.set("length", /* @__PURE__ */ He(
    /** @type {any[]} */
    e.length
  )), new Proxy(
    /** @type {any} */
    e,
    {
      defineProperty(o, f, u) {
        (!("value" in u) || u.configurable === !1 || u.enumerable === !1 || u.writable === !1) && Rl();
        var v = r.get(f);
        return v === void 0 ? l(() => {
          var c = /* @__PURE__ */ He(u.value);
          return r.set(f, c), c;
        }) : y(v, u.value, !0), !0;
      },
      deleteProperty(o, f) {
        var u = r.get(f);
        if (u === void 0) {
          if (f in o) {
            const v = l(() => /* @__PURE__ */ He(Y));
            r.set(f, v), Vt(s);
          }
        } else
          y(u, Y), Vt(s);
        return !0;
      },
      get(o, f, u) {
        var d;
        if (f === wt)
          return e;
        var v = r.get(f), c = f in o;
        if (v === void 0 && (!c || (d = ft(o, f)) != null && d.writable) && (v = l(() => {
          var p = gt(c ? o[f] : Y), _ = /* @__PURE__ */ He(p);
          return _;
        }), r.set(f, v)), v !== void 0) {
          var k = h(v);
          return k === Y ? void 0 : k;
        }
        return Reflect.get(o, f, u);
      },
      getOwnPropertyDescriptor(o, f) {
        var k;
        (k = this.has) == null || k.call(this, o, f);
        var u = Reflect.getOwnPropertyDescriptor(o, f), v = r.get(f);
        if (v !== void 0) {
          var c = h(v);
          if (c === Y)
            return;
          if (u && "value" in u)
            u.value = c;
          else
            return {
              enumerable: !0,
              configurable: !0,
              value: c,
              writable: !0
            };
        }
        return u;
      },
      has(o, f) {
        var k;
        if (f === wt)
          return !0;
        var u = r.get(f), v = u !== void 0 && u.v !== Y || Reflect.has(o, f);
        if (u !== void 0 || S !== null && (!v || (k = ft(o, f)) != null && k.writable)) {
          u === void 0 && (u = l(() => {
            var d = v ? gt(o[f]) : Y, p = /* @__PURE__ */ He(d);
            return p;
          }), r.set(f, u));
          var c = h(u);
          if (c === Y)
            return !1;
        }
        return v;
      },
      set(o, f, u, v) {
        var R;
        var c = r.get(f), k = f in o;
        if (n && f === "length")
          for (var d = u; d < /** @type {Source<number>} */
          c.v; d += 1) {
            var p = r.get(d + "");
            p !== void 0 ? y(p, Y) : d in o && (p = l(() => /* @__PURE__ */ He(Y)), r.set(d + "", p));
          }
        if (c === void 0)
          (!k || (R = ft(o, f)) != null && R.writable) && (c = l(() => /* @__PURE__ */ He(void 0)), y(c, gt(u)), r.set(f, c));
        else {
          k = c.v !== Y;
          var _ = l(() => gt(u));
          y(c, _);
        }
        var E = Reflect.getOwnPropertyDescriptor(o, f);
        if (E != null && E.set && E.set.call(v, u), !k) {
          if (n && typeof f == "string") {
            var P = (
              /** @type {Source<number>} */
              r.get("length")
            ), B = Number(f);
            Number.isInteger(B) && B >= P.v && y(P, B + 1);
          }
          Vt(s);
        }
        return !0;
      },
      ownKeys(o) {
        h(s);
        var f = Reflect.ownKeys(o).filter((c) => {
          var k = r.get(c);
          return k === void 0 || k.v !== Y;
        });
        for (var [u, v] of r)
          v.v !== Y && !(u in o) && f.push(u);
        return f;
      },
      setPrototypeOf() {
        Cl();
      }
    }
  );
}
var os, Zs, Qs, ei;
function hn() {
  if (os === void 0) {
    os = window, Zs = /Firefox/.test(navigator.userAgent);
    var e = Element.prototype, t = Node.prototype, r = Text.prototype;
    Qs = ft(t, "firstChild").get, ei = ft(t, "nextSibling").get, ss(e) && (e[an] = void 0, e[_r] = null, e[gl] = void 0, e.__e = void 0), ss(r) && (r[jt] = void 0);
  }
}
function Ze(e = "") {
  return document.createTextNode(e);
}
// @__NO_SIDE_EFFECTS__
function ct(e) {
  return (
    /** @type {TemplateNode | null} */
    Qs.call(e)
  );
}
// @__NO_SIDE_EFFECTS__
function ze(e) {
  return (
    /** @type {TemplateNode | null} */
    ei.call(e)
  );
}
function D(e, t) {
  if (!N)
    return /* @__PURE__ */ ct(e);
  var r = /* @__PURE__ */ ct(O);
  if (r === null)
    r = O.appendChild(Ze());
  else if (t && r.nodeType !== Rr) {
    var n = Ze();
    return r == null || r.before(n), ye(n), n;
  }
  return t && Nn(
    /** @type {Text} */
    r
  ), ye(r), r;
}
function Wl(e, t = !1) {
  if (!N) {
    var r = /* @__PURE__ */ ct(e);
    return r instanceof Comment && r.data === "" ? /* @__PURE__ */ ze(r) : r;
  }
  if (t) {
    if ((O == null ? void 0 : O.nodeType) !== Rr) {
      var n = Ze();
      return O == null || O.before(n), ye(n), n;
    }
    Nn(
      /** @type {Text} */
      O
    );
  }
  return O;
}
function Re(e, t = !1) {
  if (!N)
    return /* @__PURE__ */ ct(e);
  var r = D(e, t);
  return M(e), r;
}
function C(e, t = 1, r = !1) {
  let n = N ? O : e;
  for (var s; t--; )
    s = n, n = /** @type {TemplateNode} */
    /* @__PURE__ */ ze(n);
  if (!N)
    return n;
  if (r) {
    if ((n == null ? void 0 : n.nodeType) !== Rr) {
      var i = Ze();
      return n === null ? s == null || s.after(i) : n.before(i), ye(i), i;
    }
    Nn(
      /** @type {Text} */
      n
    );
  }
  return ye(n), n;
}
function Vl(e) {
  e.textContent = "";
}
function Kl() {
  return !1;
}
function Cn(e, t, r) {
  return (
    /** @type {T extends keyof HTMLElementTagNameMap ? HTMLElementTagNameMap[T] : Element} */
    r ? document.createElement(e, { is: r }) : document.createElement(e)
  );
}
function Nn(e) {
  if (
    /** @type {string} */
    e.nodeValue.length < 65536
  )
    return;
  let t = e.nextSibling;
  for (; t !== null && t.nodeType === Rr; )
    t.remove(), e.nodeValue += /** @type {string} */
    t.nodeValue, t = e.nextSibling;
}
function Gl(e) {
  var t = S;
  if (t === null)
    return q.f |= Ke, e;
  if ((t.f & dt) === 0 && (t.f & At) === 0)
    throw e;
  Se(e, t);
}
function Se(e, t) {
  if (e === Je)
    throw e;
  if (!(t !== null && (t.f & K) !== 0)) {
    for (; t !== null; ) {
      if ((t.f & ln) !== 0 && (t.f & (K | $r)) === 0) {
        if ((t.f & dt) === 0)
          throw e;
        try {
          t.b.error(e);
          return;
        } catch (r) {
          e = r;
        }
      }
      t = t.parent;
    }
    throw e;
  }
}
function ti(e) {
  S === null && (q === null && ql(), Sl()), Be && El();
}
function Jl(e, t) {
  var r = t.last;
  r === null ? t.last = t.first = e : (r.next = e, e.prev = r, t.last = e);
}
function ge(e, t) {
  var r = S;
  r !== null && (r.f & ue) !== 0 && (e |= ue);
  var n = {
    ctx: I,
    deps: null,
    nodes: null,
    f: e | F | be,
    first: null,
    fn: t,
    last: null,
    next: null,
    parent: r,
    b: r && r.b,
    prev: null,
    teardown: null,
    wv: 0,
    ac: null
  };
  g == null || g.register_created_effect(n);
  var s = n;
  if ((e & At) !== 0)
    Wt !== null ? Wt.push(n) : Xe.ensure().schedule(n);
  else if (t !== null) {
    try {
      Ct(n);
    } catch (l) {
      throw Z(n), l;
    }
    s.deps === null && s.teardown === null && s.nodes === null && s.first === s.last && // either `null`, or a singular child
    (s.f & ht) === 0 && (s = s.first, (e & pe) !== 0 && (e & Ot) !== 0 && s !== null && (s.f |= Ot));
  }
  if (s !== null && (s.parent = r, r !== null && Jl(s, r), q !== null && (q.f & G) !== 0 && (e & Fe) === 0)) {
    var i = (
      /** @type {Derived} */
      q
    );
    (i.effects ?? (i.effects = [])).push(s);
  }
  return n;
}
function Pn() {
  return q !== null && !_e;
}
function ri(e) {
  const t = ge(sr, null);
  return j(t, H), t.teardown = e, t;
}
function vn(e) {
  ti();
  var t = (
    /** @type {Effect} */
    S.f
  ), r = !q && (t & Ae) !== 0 && I !== null && !I.i;
  if (r) {
    var n = (
      /** @type {ComponentContext} */
      I
    );
    (n.e ?? (n.e = [])).push(e);
  } else
    return ni(e);
}
function ni(e) {
  return ge(At | Ss, e);
}
function Xl(e) {
  return ti(), ge(sr | Ss, e);
}
function Zl(e) {
  Xe.ensure();
  const t = ge(Fe | ht, e);
  return () => {
    Z(t);
  };
}
function Ql(e) {
  Xe.ensure();
  const t = ge(Fe | ht, e);
  return (r = {}) => new Promise((n) => {
    r.outro ? Kt(t, () => {
      Z(t), n(void 0);
    }) : (Z(t), n(void 0));
  });
}
function ea(e) {
  return ge(At, e);
}
function ta(e) {
  return ge(mt | ht, e);
}
function Pr(e, t = 0) {
  return ge(sr | t, e);
}
function Dt(e, t = [], r = [], n = []) {
  Dl(n, t, r, (s) => {
    ge(sr, () => {
      e(...s.map(h));
    });
  });
}
function si(e, t = 0) {
  var r = ge(pe | t, e);
  return r;
}
function Ne(e) {
  return ge(Ae | ht, e);
}
function ii(e) {
  var t = e.teardown;
  if (t !== null) {
    const r = Be, n = q;
    us(!0), ce(null);
    try {
      t.call(null);
    } catch (s) {
      Se(s, e.parent);
    } finally {
      us(r), ce(n);
    }
  }
}
function Ln(e, t = !1) {
  var r = e.first;
  for (e.first = e.last = null; r !== null; ) {
    const s = r.ac;
    s !== null && Pt(() => {
      s.abort(ir);
    });
    var n = r.next;
    (r.f & Fe) !== 0 ? r.parent = null : Z(r, t), r = n;
  }
}
function ra(e) {
  for (var t = e.first; t !== null; ) {
    var r = t.next;
    (t.f & Ae) === 0 && Z(t), t = r;
  }
}
function Z(e, t = !0) {
  var r = !1;
  (t || (e.f & bl) !== 0) && e.nodes !== null && e.nodes.end !== null && (na(
    e.nodes.start,
    /** @type {TemplateNode} */
    e.nodes.end
  ), r = !0), e.f |= $r, Ln(e, t && !r), Xt(e, 0);
  var n = e.nodes && e.nodes.t;
  if (n !== null)
    for (const i of n)
      i.stop();
  ii(e), e.f ^= $r, e.f |= K;
  var s = e.parent;
  s !== null && s.first !== null && li(e), e.next = e.prev = e.teardown = e.ctx = e.deps = e.fn = e.nodes = e.ac = e.b = null;
}
function na(e, t) {
  for (; e !== null; ) {
    var r = e === t ? null : /* @__PURE__ */ ze(e);
    e.remove(), e = r;
  }
}
function li(e) {
  var t = e.parent, r = e.prev, n = e.next;
  r !== null && (r.next = n), n !== null && (n.prev = r), t !== null && (t.first === e && (t.first = n), t.last === e && (t.last = r));
}
function Kt(e, t, r = !0) {
  var n = [];
  e.f |= xn, ai(e, n, !0);
  var s = () => {
    r && Z(e), t && t();
  }, i = n.length;
  if (i > 0) {
    var l = () => --i || s();
    for (var o of n)
      o.out(l);
  } else
    s();
}
function ai(e, t, r) {
  if ((e.f & ue) === 0) {
    e.f ^= ue;
    var n = e.nodes && e.nodes.t;
    if (n !== null)
      for (const o of n)
        (o.is_global || r) && t.push(o);
    for (var s = e.first; s !== null; ) {
      var i = s.next;
      if ((s.f & Fe) === 0) {
        var l = (s.f & Ot) !== 0 || // If this is a branch effect without a block effect parent,
        // it means the parent block effect was pruned. In that case,
        // transparency information was transferred to the branch effect.
        (s.f & Ae) !== 0 && (e.f & pe) !== 0;
        ai(s, t, l ? r : !1);
      }
      s = i;
    }
  }
}
function fs(e) {
  e.f &= ~xn, oi(e, !0);
}
function oi(e, t) {
  if ((e.f & xn) === 0 && (e.f & ue) !== 0) {
    e.f ^= ue, (e.f & H) === 0 && (j(e, F), Xe.ensure().schedule(e));
    for (var r = e.first; r !== null; ) {
      var n = r.next, s = (r.f & Ot) !== 0 || (r.f & Ae) !== 0;
      oi(r, s ? t : !1), r = n;
    }
    var i = e.nodes && e.nodes.t;
    if (i !== null)
      for (const l of i)
        (l.is_global || t) && l.in();
  }
}
function fi(e, t) {
  if (e.nodes)
    for (var r = e.nodes.start, n = e.nodes.end; r !== null; ) {
      var s = r === n ? null : /* @__PURE__ */ ze(r);
      t.append(r), r = s;
    }
}
let Be = !1;
function us(e) {
  Be = e;
}
let q = null, _e = !1;
function ce(e) {
  q = e;
}
let S = null;
function Oe(e) {
  S = e;
}
let Te = null;
function sa(e) {
  q !== null && ((q.f & xr) !== 0 || (q.f & G) !== 0) && (Te ?? (Te = /* @__PURE__ */ new Set())).add(e);
}
let X = null, se = 0, le = null;
function ia(e) {
  le = e;
}
let ui = 1, nt = 0, ut = nt;
function cs(e) {
  ut = e;
}
function ci() {
  return ++ui;
}
function or(e) {
  var t = e.f;
  if ((t & F) !== 0)
    return !0;
  if ((t & fe) !== 0) {
    for (var r = (
      /** @type {Value[]} */
      e.deps
    ), n = r.length, s = 0; s < n; s++) {
      var i = r[s];
      if (or(
        /** @type {Derived} */
        i
      ) && Ys(
        /** @type {Derived} */
        i
      ), i.wv > e.wv)
        return !0;
    }
    (t & be) !== 0 && // During time traveling we don't want to reset the status so that
    // traversal of the graph in the other batches still happens
    U === null && j(e, H);
  }
  return !1;
}
function di(e, t, r = !0) {
  var n = e.reactions;
  if (n !== null && !(Te !== null && Te.has(e)))
    for (var s = 0; s < n.length; s++) {
      var i = n[s];
      (i.f & G) !== 0 ? di(
        /** @type {Derived} */
        i,
        t,
        !1
      ) : t === i && (r ? j(i, F) : (i.f & H) !== 0 && j(i, fe), Rn(
        /** @type {Effect} */
        i
      ));
    }
}
function hi(e) {
  var t = X, r = se, n = le, s = q, i = Te, l = I, o = _e, f = ut, u = e.f;
  X = /** @type {null | Value[]} */
  null, se = 0, le = null, q = (u & (Ae | Fe)) === 0 ? e : null, Te = null, Rt(e.ctx), _e = !1, ut = ++nt, e.ac !== null && (Pt(() => {
    e.ac.abort(ir);
  }), e.ac = null);
  try {
    e.f |= xr;
    var v = (
      /** @type {Function} */
      e.fn
    ), c = v();
    e.f |= dt;
    var k = ds(e);
    if (lr() && le !== null && !_e && k !== null && (e.f & (G | fe | F)) === 0)
      for (var d = 0; d < /** @type {Source[]} */
      le.length; d++)
        di(
          le[d],
          /** @type {Effect} */
          e
        );
    if (s !== null && s !== e) {
      if (nt++, s.deps !== null)
        for (let p = 0; p < r; p += 1)
          s.deps[p].rv = nt;
      if (t !== null)
        for (const p of t)
          p.rv = nt;
      le !== null && (n === null ? n = le : n.push(.../** @type {Source[]} */
      le));
    }
    return (e.f & Ke) !== 0 && (e.f ^= Ke), c;
  } catch (p) {
    return ds(e), Gl(p);
  } finally {
    e.f ^= xr, X = t, se = r, le = n, q = s, Te = i, Rt(l), _e = o, ut = f;
  }
}
function ds(e) {
  var s;
  var t = e.deps, r = g == null ? void 0 : g.is_fork;
  if (X !== null) {
    var n;
    if (r || Xt(e, se), t !== null && se > 0)
      for (t.length = se + X.length, n = 0; n < X.length; n++)
        t[se + n] = X[n];
    else
      e.deps = t = X;
    if (Pn() && (e.f & be) !== 0)
      for (n = se; n < t.length; n++)
        ((s = t[n]).reactions ?? (s.reactions = [])).push(e);
  } else !r && t !== null && se < t.length && (Xt(e, se), t.length = se);
  return t;
}
function la(e, t) {
  let r = t.reactions;
  if (r !== null) {
    var n = cl.call(r, e);
    if (n !== -1) {
      var s = r.length - 1;
      s === 0 ? r = t.reactions = null : (r[n] = r[s], r.pop());
    }
  }
  if (r === null && (t.f & G) !== 0 && // Destroying a child effect while updating a parent effect can cause a dependency to appear
  // to be unused, when in fact it is used by the currently-updating parent. Checking `new_deps`
  // allows us to skip the expensive work of disconnecting and immediately reconnecting it
  (X === null || !Gt.call(X, t))) {
    var i = (
      /** @type {Derived} */
      t
    );
    (i.f & be) !== 0 && (i.f ^= be), i.v !== Y && Sn(i), i.ac !== null && Pt(() => {
      i.ac.abort(ir), i.ac = null, j(i, F);
    }), Bl(i), Xt(i, 0);
  }
}
function Xt(e, t) {
  var r = e.deps;
  if (r !== null)
    for (var n = t; n < r.length; n++)
      la(e, r[n]);
}
function Ct(e) {
  var t = e.f;
  if ((t & K) === 0) {
    j(e, H);
    var r = S;
    S = e;
    try {
      (t & (pe | Es)) !== 0 ? ra(e) : Ln(e), ii(e);
      var n = hi(e);
      e.teardown = typeof n == "function" ? n : null, e.wv = ui;
      var s;
      $s && nl && (e.f & F) !== 0 && e.deps;
    } finally {
      S = r;
    }
  }
}
async function aa() {
  await Promise.resolve(), An();
}
function h(e) {
  var t = e.f, r = (t & G) !== 0;
  if (q !== null && !_e) {
    var n = S !== null && (S.f & K) !== 0;
    if (!n && (Te === null || !Te.has(e))) {
      var s = q.deps;
      if ((q.f & xr) !== 0)
        e.rv < nt && (e.rv = nt, X === null && s !== null && s[se] === e ? se++ : X === null ? X = [e] : X.push(e));
      else {
        q.deps ?? (q.deps = []), Gt.call(q.deps, e) || q.deps.push(e);
        var i = e.reactions;
        i === null ? e.reactions = [q] : Gt.call(i, q) || i.push(q);
      }
    }
  }
  if (Be && qe.has(e))
    return qe.get(e);
  if (r) {
    var l = (
      /** @type {Derived} */
      e
    );
    if (Be) {
      var o = l.v;
      return ((l.f & H) === 0 && l.reactions !== null || pi(l)) && (o = Tn(l)), qe.set(l, o), o;
    }
    var f = (l.f & be) === 0 && !_e && q !== null && (q.f & be) !== 0, u = (l.f & dt) === 0;
    or(l) && (f && (l.f |= be), Ys(l)), f && !u && (Hs(l), vi(l));
  }
  if (U != null && U.has(e))
    return U.get(e);
  if ((e.f & Ke) !== 0)
    throw e.v;
  return e.v;
}
function vi(e) {
  if (e.f |= be, e.deps !== null)
    for (const r of e.deps) {
      var t = r.reactions;
      t === null ? r.reactions = [e] : Gt.call(t, e) || t.push(e), (r.f & G) !== 0 && (r.f & be) === 0 && (Hs(
        /** @type {Derived} */
        r
      ), vi(
        /** @type {Derived} */
        r
      ));
    }
}
function pi(e) {
  if (e.v === Y) return !0;
  if (e.deps === null) return !1;
  for (const t of e.deps)
    if (qe.has(t) || (t.f & G) !== 0 && pi(
      /** @type {Derived} */
      t
    ))
      return !0;
  return !1;
}
function je(e) {
  var t = _e;
  try {
    return _e = !0, e();
  } finally {
    _e = t;
  }
}
function oa(e) {
  if (!(typeof e != "object" || !e || e instanceof EventTarget)) {
    if (wt in e)
      pn(e);
    else if (!Array.isArray(e))
      for (let t in e) {
        const r = e[t];
        typeof r == "object" && r && wt in r && pn(r);
      }
  }
}
function pn(e, t = /* @__PURE__ */ new Set()) {
  if (typeof e == "object" && e !== null && // We don't want to traverse DOM elements
  !(e instanceof EventTarget) && !t.has(e)) {
    t.add(e), e instanceof Date && e.getTime();
    for (let n in e)
      try {
        pn(e[n], t);
      } catch {
      }
    const r = kn(e);
    if (r !== Object.prototype && r !== Array.prototype && r !== Map.prototype && r !== Set.prototype && r !== Date.prototype) {
      const n = ks(r);
      for (let s in n) {
        const i = n[s].get;
        if (i)
          try {
            i.call(e);
          } catch {
          }
      }
    }
  }
}
const hr = Symbol("events"), fa = /* @__PURE__ */ new Set(), hs = /* @__PURE__ */ new Set();
function ua(e, t, r, n = {}) {
  function s(i) {
    if (n.capture || _n.call(t, i), !i.cancelBubble)
      return Pt(() => r == null ? void 0 : r.call(this, i));
  }
  return e.startsWith("pointer") || e.startsWith("touch") || e === "wheel" ? (s.__removed = !1, Ie(() => {
    s.__removed || t.addEventListener(e, s, n);
  })) : t.addEventListener(e, s, n), s;
}
function $e(e, t, r, n, s) {
  var i = { capture: n, passive: s }, l = ua(e, t, r, i);
  (t === document.body || // @ts-ignore
  t === window || // @ts-ignore
  t === document || // Firefox has quirky behavior, it can happen that we still get "canplay" events when the element is already removed
  t instanceof HTMLMediaElement) && ri(() => {
    l.__removed = !0, t.removeEventListener(e, l, i);
  });
}
let Zr = null, Qr = !1;
function _n(e) {
  var _, E;
  var t = this, r = (
    /** @type {Node} */
    t.ownerDocument
  ), n = e.type, s = ((_ = e.composedPath) == null ? void 0 : _.call(e)) || [], i = (
    /** @type {null | Element} */
    s[0] || e.target
  );
  Zr = e, Qr || (Qr = !0, setTimeout(() => {
    Qr = !1, Zr = null;
  }));
  var l = 0, o = Zr === e && e[hr];
  if (o) {
    var f = s.indexOf(o);
    if (f !== -1 && (t === document || t === /** @type {any} */
    window)) {
      e[hr] = t;
      return;
    }
    var u = s.indexOf(t);
    if (u === -1)
      return;
    f <= u && (l = f);
  }
  if (i = /** @type {Element} */
  s[l] || e.target, i !== t) {
    Jt(e, "currentTarget", {
      configurable: !0,
      get() {
        return i || r;
      }
    });
    var v = q, c = S;
    ce(null), Oe(null);
    try {
      for (var k, d = []; i !== null && i !== t; ) {
        try {
          var p = (E = i[hr]) == null ? void 0 : E[n];
          p != null && (!/** @type {any} */
          i.disabled || // DOM could've been updated already by the time this is reached, so we check this as well
          // -> the target could not have been disabled because it emits the event in the first place
          e.target === i) && p.call(i, e);
        } catch (P) {
          k ? d.push(P) : k = P;
        }
        if (e.cancelBubble) break;
        l++, i = l < s.length ? (
          /** @type {Element} */
          s[l]
        ) : null;
      }
      if (k) {
        for (let P of d)
          queueMicrotask(() => {
            throw P;
          });
        throw k;
      }
    } finally {
      e[hr] = t, delete e.currentTarget, ce(v), Oe(c);
    }
  }
}
var ys;
const en = (
  // We gotta write it like this because after downleveling the pure comment may end up in the wrong location
  ((ys = globalThis == null ? void 0 : globalThis.window) == null ? void 0 : ys.trustedTypes) && /* @__PURE__ */ globalThis.window.trustedTypes.createPolicy("svelte-trusted-html", {
    /** @param {string} html */
    createHTML: (e) => e
  })
);
function ca(e) {
  return (
    /** @type {string} */
    (en == null ? void 0 : en.createHTML(e)) ?? e
  );
}
function da(e) {
  var t = Cn("template");
  return t.innerHTML = ca(e.replaceAll("<!>", "<!---->")), t.content;
}
function yr(e, t) {
  var r = (
    /** @type {Effect} */
    S
  );
  r.nodes === null && (r.nodes = { start: e, end: t, a: null, t: null });
}
// @__NO_SIDE_EFFECTS__
function me(e, t) {
  var r = (t & al) !== 0, n = (t & ol) !== 0, s, i = !e.startsWith("<!>");
  return () => {
    if (N)
      return yr(O, null), O;
    s === void 0 && (s = da(i ? e : "<!>" + e), r || (s = /** @type {TemplateNode} */
    /* @__PURE__ */ ct(s)));
    var l = (
      /** @type {TemplateNode} */
      n || Zs ? document.importNode(s, !0) : s.cloneNode(!0)
    );
    if (r) {
      var o = (
        /** @type {TemplateNode} */
        /* @__PURE__ */ ct(l)
      ), f = (
        /** @type {TemplateNode} */
        l.lastChild
      );
      yr(o, f);
    } else
      yr(l, l);
    return l;
  };
}
function ie(e, t) {
  if (N) {
    var r = (
      /** @type {Effect & { nodes: EffectNodes }} */
      S
    );
    ((r.f & dt) === 0 || r.nodes.end === null) && (r.nodes.end = O), En();
    return;
  }
  e !== null && e.before(
    /** @type {Node} */
    t
  );
}
const ha = ["touchstart", "touchmove"];
function va(e) {
  return ha.includes(e);
}
function pa(e) {
  let t = 0, r = ar(0), n;
  return () => {
    Pn() && (h(r), Pr(() => (t === 0 && (n = je(() => e(() => Vt(r)))), t += 1, () => {
      Ie(() => {
        t -= 1, t === 0 && (n == null || n(), n = void 0, Vt(r));
      });
    })));
  };
}
var _a = Ot | ht;
function ba(e, t, r, n) {
  new ya(e, t, r, n);
}
var ee, Qt, ae, lt, V, te, J, re, xe, at, Ve, Tt, er, tr, Me, Ar, T, _i, bi, bn, Ue, yi, yn, Yt, gr, gn, mn;
class ya {
  /**
   * @param {TemplateNode} node
   * @param {BoundaryProps} props
   * @param {((anchor: Node) => void)} children
   * @param {((error: unknown) => unknown) | undefined} [transform_error]
   */
  constructor(t, r, n, s) {
    x(this, T);
    /** @type {Boundary | null} */
    L(this, "parent");
    L(this, "is_pending", !1);
    /**
     * API-level transformError transform function. Transforms errors before they reach the `failed` snippet.
     * Inherited from parent boundary, or defaults to identity.
     * @type {(error: unknown) => unknown}
     */
    L(this, "transform_error");
    /** @type {TemplateNode} */
    x(this, ee);
    /** @type {TemplateNode | null} */
    x(this, Qt, N ? O : null);
    /** @type {BoundaryProps} */
    x(this, ae);
    /** @type {((anchor: Node) => void)} */
    x(this, lt);
    /** @type {Effect} */
    x(this, V);
    /** @type {Effect | null} */
    x(this, te, null);
    /** @type {Effect | null} */
    x(this, J, null);
    /** @type {Effect | null} */
    x(this, re, null);
    /** @type {DocumentFragment | null} */
    x(this, xe, null);
    x(this, at, 0);
    x(this, Ve, 0);
    x(this, Tt, !1);
    /** @type {Set<Effect>} */
    x(this, er, /* @__PURE__ */ new Set());
    /** @type {Set<Effect>} */
    x(this, tr, /* @__PURE__ */ new Set());
    /**
     * A source containing the number of pending async deriveds/expressions.
     * Only created if `$effect.pending()` is used inside the boundary,
     * otherwise updating the source results in needless `Batch.ensure()`
     * calls followed by no-op flushes
     * @type {Source<number> | null}
     */
    x(this, Me, null);
    x(this, Ar, pa(() => (w(this, Me, ar(a(this, at))), () => {
      w(this, Me, null);
    })));
    var i;
    w(this, ee, t), w(this, ae, r), w(this, lt, (l) => {
      var o = (
        /** @type {Effect} */
        S
      );
      o.b = this, o.f |= ln, n(l);
    }), this.parent = /** @type {Effect} */
    S.b, this.transform_error = s ?? ((i = this.parent) == null ? void 0 : i.transform_error) ?? ((l) => l), w(this, V, si(() => {
      if (N) {
        const l = Rs(
          /** @type {TemplateNode} */
          a(this, Qt)
        );
        En();
        const o = l === ms;
        if (l.startsWith(ns)) {
          const u = JSON.parse(l.slice(ns.length));
          $(this, T, bi).call(this, u);
        } else o ? $(this, T, yi).call(this) : $(this, T, _i).call(this);
      } else
        $(this, T, yn).call(this);
    }, _a)), N && w(this, ee, O);
  }
  /**
   * Defer an effect inside a pending boundary until the boundary resolves
   * @param {Effect} effect
   */
  defer_effect(t) {
    Is(t, a(this, er), a(this, tr));
  }
  /**
   * Returns `false` if the effect exists inside a boundary whose pending snippet is shown
   * @returns {boolean}
   */
  is_rendered() {
    return !this.is_pending && (!this.parent || this.parent.is_rendered());
  }
  has_pending_snippet() {
    return !!a(this, ae).pending;
  }
  /**
   * Update the source that powers `$effect.pending()` inside this boundary,
   * and controls when the current `pending` snippet (if any) is removed.
   * Do not call from inside the class
   * @param {1 | -1} d
   * @param {Batch} batch
   */
  update_pending_count(t, r) {
    $(this, T, gn).call(this, t, r), w(this, at, a(this, at) + t), !(!a(this, Me) || a(this, Tt)) && (w(this, Tt, !0), Ie(() => {
      w(this, Tt, !1), a(this, Me) && qr(a(this, Me), a(this, at));
    }));
  }
  get_effect_pending() {
    return a(this, Ar).call(this), h(
      /** @type {Source<number>} */
      a(this, Me)
    );
  }
  /** @param {unknown} error */
  error(t) {
    if (t === Je || !a(this, ae).onerror && !a(this, ae).failed)
      throw t;
    g != null && g.is_fork ? (a(this, te) && g.skip_effect(a(this, te)), a(this, J) && g.skip_effect(a(this, J)), a(this, re) && g.skip_effect(a(this, re)), g.oncommit(() => {
      $(this, T, Ue).call(this) || $(this, T, mn).call(this, t);
    })) : $(this, T, mn).call(this, t);
  }
}
ee = new WeakMap(), Qt = new WeakMap(), ae = new WeakMap(), lt = new WeakMap(), V = new WeakMap(), te = new WeakMap(), J = new WeakMap(), re = new WeakMap(), xe = new WeakMap(), at = new WeakMap(), Ve = new WeakMap(), Tt = new WeakMap(), er = new WeakMap(), tr = new WeakMap(), Me = new WeakMap(), Ar = new WeakMap(), T = new WeakSet(), _i = function() {
  try {
    w(this, te, Ne(() => a(this, lt).call(this, a(this, ee))));
  } catch (t) {
    this.error(t);
  }
}, /**
 * @param {unknown} error The deserialized error from the server's hydration comment
 */
bi = function(t) {
  const r = a(this, ae).failed, { reset: n, invoke_onerror: s } = $(this, T, bn).call(this, t);
  Ie(s), r && w(this, re, Ne(() => {
    r(
      a(this, ee),
      () => t,
      () => n
    );
  }));
}, /**
 * Creates the `reset` function for a failed boundary, along with a function
 * that invokes `onerror` with it (if provided)
 * @param {unknown} error
 * @returns {{ reset: () => void, invoke_onerror: () => void }}
 */
bn = function(t) {
  var r = !1, n = !1;
  const s = () => {
    if (!$(this, T, Ue).call(this)) {
      if (r) {
        wl();
        return;
      }
      r = !0, n && Pl(), a(this, re) !== null && Kt(a(this, re), () => {
        w(this, re, null);
      }), $(this, T, gr).call(this, () => {
        $(this, T, yn).call(this);
      });
    }
  };
  return { reset: s, invoke_onerror: () => {
    var l, o;
    if (!$(this, T, Ue).call(this))
      try {
        n = !0, (o = (l = a(this, ae)).onerror) == null || o.call(l, t, s), n = !1;
      } catch (f) {
        Se(f, a(this, V) && a(this, V).parent);
      }
  } };
}, Ue = function() {
  return (a(this, V).f & (K | $r)) !== 0;
}, yi = function() {
  const t = a(this, ae).pending;
  t && (this.is_pending = !0, w(this, J, Ne(() => t(a(this, ee)))), Ie(() => {
    if (!$(this, T, Ue).call(this)) {
      var r = w(this, xe, document.createDocumentFragment()), n = Ze(), s = !1;
      if (r.append(n), w(this, te, $(this, T, gr).call(this, () => {
        try {
          return Ne(() => a(this, lt).call(this, n));
        } catch (i) {
          try {
            this.error(i), s = !0;
          } catch (l) {
            Se(l, a(this, V).parent);
          }
          return null;
        }
      })), a(this, te) === null) {
        w(this, xe, null), s && $(this, T, Yt).call(
          this,
          /** @type {Batch} */
          g
        );
        return;
      }
      a(this, Ve) === 0 && (a(this, ee).before(r), w(this, xe, null), Kt(
        /** @type {Effect} */
        a(this, J),
        () => {
          w(this, J, null);
        }
      ), $(this, T, Yt).call(
        this,
        /** @type {Batch} */
        g
      ));
    }
  }));
}, yn = function() {
  try {
    if (this.is_pending = this.has_pending_snippet(), w(this, Ve, 0), w(this, at, 0), w(this, te, Ne(() => {
      a(this, lt).call(this, a(this, ee));
    })), a(this, Ve) > 0) {
      var t = w(this, xe, document.createDocumentFragment());
      fi(a(this, te), t);
      const r = (
        /** @type {(anchor: Node) => void} */
        a(this, ae).pending
      );
      w(this, J, Ne(() => r(a(this, ee))));
    } else
      $(this, T, Yt).call(
        this,
        /** @type {Batch} */
        g
      );
  } catch (r) {
    this.error(r);
  }
}, /**
 * @param {Batch} batch
 */
Yt = function(t) {
  this.is_pending = !1, t.transfer_effects(a(this, er), a(this, tr));
}, /**
 * @template T
 * @param {() => T} fn
 */
gr = function(t) {
  var r = S, n = q, s = I;
  Oe(a(this, V)), ce(a(this, V)), Rt(a(this, V).ctx);
  try {
    return Xe.ensure(), t();
  } finally {
    Oe(r), ce(n), Rt(s);
  }
}, /**
 * Updates the pending count associated with the currently visible pending snippet,
 * if any, such that we can replace the snippet with content once work is done
 * @param {1 | -1} d
 * @param {Batch} batch
 */
gn = function(t, r) {
  var n;
  if (!this.has_pending_snippet()) {
    this.parent && $(n = this.parent, T, gn).call(n, t, r);
    return;
  }
  w(this, Ve, a(this, Ve) + t), a(this, Ve) === 0 && ($(this, T, Yt).call(this, r), a(this, J) && Kt(a(this, J), () => {
    w(this, J, null);
  }), a(this, xe) && (a(this, ee).before(a(this, xe)), w(this, xe, null)));
}, /**
 * @param {unknown} error
 */
mn = function(t) {
  a(this, te) && (Z(a(this, te)), w(this, te, null)), a(this, J) && (Z(a(this, J)), w(this, J, null)), a(this, re) && (Z(a(this, re)), w(this, re, null)), N && (ye(
    /** @type {TemplateNode} */
    a(this, Qt)
  ), _t(), ye(Os()));
  let r = a(this, ae).failed;
  const n = (s) => {
    if ($(this, T, Ue).call(this)) return;
    const { reset: i, invoke_onerror: l } = $(this, T, bn).call(this, s);
    l(), r && !$(this, T, Ue).call(this) && w(this, re, $(this, T, gr).call(this, () => {
      try {
        return Ne(() => {
          var o = (
            /** @type {Effect} */
            S
          );
          o.b = this, o.f |= ln, r(
            a(this, ee),
            () => s,
            () => i
          );
        });
      } catch (o) {
        return Se(
          o,
          /** @type {Effect} */
          a(this, V).parent
        ), null;
      }
    }));
  };
  Ie(() => {
    if (!$(this, T, Ue).call(this)) {
      var s;
      try {
        s = this.transform_error(t);
      } catch (i) {
        Se(i, a(this, V) && a(this, V).parent);
        return;
      }
      s !== null && typeof s == "object" && typeof /** @type {any} */
      s.then == "function" ? s.then(
        n,
        /** @param {unknown} e */
        (i) => Se(i, a(this, V) && a(this, V).parent)
      ) : n(s);
    }
  });
};
function Ce(e, t) {
  var r = t == null ? "" : typeof t == "object" ? `${t}` : t;
  r !== /** @type {any} */
  (e[jt] ?? (e[jt] = e.nodeValue)) && (e[jt] = r, e.nodeValue = `${r}`);
}
function gi(e, t) {
  return mi(e, t);
}
function ga(e, t) {
  hn(), t.intro = t.intro ?? !1;
  const r = t.target, n = N, s = O;
  try {
    for (var i = /* @__PURE__ */ ct(r); i && (i.nodeType !== Cr || /** @type {Comment} */
    i.data !== gs); )
      i = /* @__PURE__ */ ze(i);
    if (!i)
      throw Je;
    yt(!0), ye(
      /** @type {Comment} */
      i
    );
    const l = mi(e, { ...t, anchor: i });
    return yt(!1), /**  @type {Exports} */
    l;
  } catch (l) {
    if (l instanceof Error && l.message.split(`
`).some((o) => o.startsWith("https://svelte.dev/e/")))
      throw l;
    return l !== Je && console.warn("Failed to hydrate: ", l), t.recover === !1 && Al(), hn(), Vl(r), yt(!1), gi(e, t);
  } finally {
    yt(n), ye(s);
  }
}
const vr = /* @__PURE__ */ new Map();
function mi(e, { target: t, anchor: r, props: n = {}, events: s, context: i, intro: l = !0, transformError: o }) {
  hn();
  var f = void 0, u = Ql(() => {
    var v = r ?? t.appendChild(Ze());
    ba(
      /** @type {TemplateNode} */
      v,
      {
        pending: () => {
        }
      },
      (d) => {
        Ps({});
        var p = (
          /** @type {ComponentContext} */
          I
        );
        if (i && (p.c = i), s && (n.$$events = s), N && yr(
          /** @type {TemplateNode} */
          d,
          null
        ), f = e(d, n) || Ms(), N && (S.nodes.end = O, O === null || O.nodeType !== Cr || /** @type {Comment} */
        O.data !== ws))
          throw Nr(), Je;
        Ls();
      },
      o
    );
    var c = /* @__PURE__ */ new Set(), k = (d) => {
      for (var p = 0; p < d.length; p++) {
        var _ = d[p];
        if (!c.has(_)) {
          c.add(_);
          var E = va(_);
          for (const R of [t, document]) {
            var P = vr.get(R);
            P === void 0 && (P = /* @__PURE__ */ new Map(), vr.set(R, P));
            var B = P.get(_);
            B === void 0 ? (R.addEventListener(_, _n, { passive: E }), P.set(_, 1)) : P.set(_, B + 1);
          }
        }
      }
    };
    return k(dl(fa)), hs.add(k), () => {
      var E;
      for (var d of c)
        for (const P of [t, document]) {
          var p = (
            /** @type {Map<string, number>} */
            vr.get(P)
          ), _ = (
            /** @type {number} */
            p.get(d)
          );
          --_ == 0 ? (P.removeEventListener(d, _n), p.delete(d), p.size === 0 && vr.delete(P)) : p.set(d, _);
        }
      hs.delete(k), v !== r && ((E = v.parentNode) == null || E.removeChild(v));
    };
  });
  return wn.set(f, u), f;
}
let wn = /* @__PURE__ */ new WeakMap();
function ma(e, t) {
  const r = wn.get(e);
  return r ? (wn.delete(e), r(t)) : Promise.resolve();
}
var ve, Ee, ne, ot, rr, nr, Or;
class wa {
  /**
   * @param {TemplateNode} anchor
   * @param {boolean} transition
   */
  constructor(t, r = !0) {
    /** @type {TemplateNode} */
    L(this, "anchor");
    /** @type {Map<Batch, Key>} */
    x(this, ve, /* @__PURE__ */ new Map());
    /**
     * Map of keys to effects that are currently rendered in the DOM.
     * These effects are visible and actively part of the document tree.
     * Example:
     * ```
     * {#if condition}
     * 	foo
     * {:else}
     * 	bar
     * {/if}
     * ```
     * Can result in the entries `true->Effect` and `false->Effect`
     * @type {Map<Key, Effect>}
     */
    x(this, Ee, /* @__PURE__ */ new Map());
    /**
     * Similar to #onscreen with respect to the keys, but contains branches that are not yet
     * in the DOM, because their insertion is deferred.
     * @type {Map<Key, Branch>}
     */
    x(this, ne, /* @__PURE__ */ new Map());
    /**
     * Keys of effects that are currently outroing
     * @type {Set<Key>}
     */
    x(this, ot, /* @__PURE__ */ new Set());
    /**
     * Whether to pause (i.e. outro) on change, or destroy immediately.
     * This is necessary for `<svelte:element>`
     */
    x(this, rr, !0);
    /**
     * @param {Batch} batch
     */
    x(this, nr, (t) => {
      if (a(this, ve).has(t)) {
        var r = (
          /** @type {Key} */
          a(this, ve).get(t)
        ), n = a(this, Ee).get(r);
        if (n)
          fs(n), a(this, ot).delete(r);
        else {
          var s = a(this, ne).get(r);
          s && (fs(s.effect), a(this, Ee).set(r, s.effect), a(this, ne).delete(r), s.fragment.lastChild.remove(), this.anchor.before(s.fragment), n = s.effect);
        }
        for (const [i, l] of a(this, ve)) {
          if (a(this, ve).delete(i), i === t)
            break;
          const o = a(this, ne).get(l);
          o && (Z(o.effect), a(this, ne).delete(l));
        }
        for (const [i, l] of a(this, Ee)) {
          if (i === r || a(this, ot).has(i)) continue;
          const o = () => {
            if (Array.from(a(this, ve).values()).includes(i)) {
              var u = document.createDocumentFragment();
              fi(l, u), u.append(Ze()), a(this, ne).set(i, { effect: l, fragment: u });
            } else
              Z(l);
            a(this, ot).delete(i), a(this, Ee).delete(i);
          };
          a(this, rr) || !n ? (a(this, ot).add(i), Kt(l, o, !1)) : o();
        }
      }
    });
    /**
     * @param {Batch} batch
     */
    x(this, Or, (t) => {
      a(this, ve).delete(t);
      const r = Array.from(a(this, ve).values());
      for (const [n, s] of a(this, ne))
        r.includes(n) || (Z(s.effect), a(this, ne).delete(n));
    });
    this.anchor = t, w(this, rr, r);
  }
  /**
   *
   * @param {any} key
   * @param {null | ((target: TemplateNode) => void)} fn
   */
  ensure(t, r) {
    var n = (
      /** @type {Batch} */
      g
    ), s = Kl();
    if (r && !a(this, Ee).has(t) && !a(this, ne).has(t))
      if (s) {
        var i = document.createDocumentFragment(), l = Ze();
        i.append(l), a(this, ne).set(t, {
          effect: Ne(() => r(l)),
          fragment: i
        });
      } else
        a(this, Ee).set(
          t,
          Ne(() => r(this.anchor))
        );
    if (a(this, ve).set(n, t), s) {
      for (const [o, f] of a(this, Ee))
        o === t ? n.unskip_effect(f) : n.skip_effect(f);
      for (const [o, f] of a(this, ne))
        o === t ? n.unskip_effect(f.effect) : n.skip_effect(f.effect);
      n.oncommit(a(this, nr)), n.ondiscard(a(this, Or));
    } else
      N && (this.anchor = O), a(this, nr).call(this, n);
  }
}
ve = new WeakMap(), Ee = new WeakMap(), ne = new WeakMap(), ot = new WeakMap(), rr = new WeakMap(), nr = new WeakMap(), Or = new WeakMap();
function $a(e) {
  I === null && kl(), Nt && I.l !== null ? ka(I).m.push(e) : vn(() => {
    const t = je(e);
    if (typeof t == "function") return (
      /** @type {() => void} */
      t
    );
  });
}
function ka(e) {
  var t = (
    /** @type {ComponentContextLegacy} */
    e.l
  );
  return t.u ?? (t.u = { a: [], b: [], m: [] });
}
function et(e, t, r = !1) {
  var n;
  N && (n = O, En());
  var s = new wa(e), i = r ? Ot : 0;
  function l(o, f) {
    if (N) {
      var u = Rs(
        /** @type {TemplateNode} */
        n
      );
      if (o !== parseInt(u.substring(1))) {
        var v = Os();
        ye(v), s.anchor = v, yt(!1), s.ensure(o, f), yt(!0);
        return;
      }
    }
    s.ensure(o, f);
  }
  si(() => {
    var o = !1;
    t((f, u = 0) => {
      o = !0, l(u, f);
    }), o || l(-1, null);
  }, i);
}
function xa(e, t) {
  ea(() => {
    var s, i;
    e = ((i = (s = S == null ? void 0 : S.parent) == null ? void 0 : s.nodes) == null ? void 0 : i.start) ?? e;
    var r = e.getRootNode(), n = (
      /** @type {ShadowRoot} */
      r.host ? (
        /** @type {ShadowRoot} */
        r
      ) : (
        /** @type {Document} */
        r.head ?? /** @type {Document} */
        r.ownerDocument.head
      )
    );
    if (!n.querySelector("#" + t.hash)) {
      const l = Cn("style");
      l.id = t.hash, l.textContent = t.code, n.appendChild(l);
    }
  });
}
function Ea(e, t, r) {
  var n = e == null ? "" : "" + e;
  return n = n ? n + " " + t : t, n === "" ? null : n;
}
function Sa(e, t, r, n, s, i) {
  var l = (
    /** @type {any} */
    e[an]
  );
  if (N || l !== r || l === void 0) {
    var o = Ea(r, n);
    (!N || o !== e.getAttribute("class")) && (o == null ? e.removeAttribute("class") : e.className = o), e[an] = r;
  }
  return i;
}
const qa = Symbol("is custom element"), Ta = Symbol("is html"), Aa = As ? "link" : "LINK", Oa = As ? "progress" : "PROGRESS";
function It(e) {
  if (N) {
    var t = !1, r = () => {
      if (!t) {
        if (t = !0, e.hasAttribute("value")) {
          var n = e.value;
          $n(e, "value", null), e.value = n;
        }
        if (e.hasAttribute("checked")) {
          var s = e.checked;
          $n(e, "checked", null), e.checked = s;
        }
      }
    };
    e[Ht] = r, Ie(r), js();
  }
}
function Ra(e, t) {
  var r = wi(e);
  r.value === (r.value = // treat null and undefined the same for the initial value
  t ?? void 0) || // @ts-expect-error
  // `progress` elements always need their value set when it's `0`
  e.value === t && (t !== 0 || e.nodeName !== Oa) || (e.value = t ?? "");
}
function $n(e, t, r, n) {
  var s = wi(e);
  N && (s[t] = e.getAttribute(t), t === "src" || t === "srcset" || t === "href" && e.nodeName === Aa) || s[t] !== (s[t] = r) && (t === "loading" && (e[yl] = r), r == null ? e.removeAttribute(t) : typeof r != "string" && Ca(e).has(t) ? e[t] = r : e.setAttribute(t, r));
}
function wi(e) {
  return (
    /** @type {Record<string | symbol, unknown>} **/
    /** @type {any} */
    e[_r] ?? (e[_r] = {
      [qa]: e.nodeName.includes("-"),
      [Ta]: e.namespaceURI === fl
    })
  );
}
var vs = /* @__PURE__ */ new Map();
function Ca(e) {
  var t = e.getAttribute("is") || e.nodeName, r = vs.get(t);
  if (r) return r;
  vs.set(t, r = /* @__PURE__ */ new Set());
  for (var n, s = e, i = Element.prototype; i !== s; ) {
    n = ks(s);
    for (var l in n)
      n[l].set && // better safe than sorry, we don't want spread attributes to mess with HTML content
      l !== "innerHTML" && l !== "textContent" && l !== "innerText" && r.add(l);
    s = kn(s);
  }
  return r;
}
function tn(e, t, r = t) {
  var n = /* @__PURE__ */ new WeakSet();
  Fs(e, "input", async (s) => {
    var i = s ? e.defaultValue : e.value;
    if (i = rn(e) ? nn(i) : i, r(i), g !== null && n.add(g), await aa(), i !== (i = t())) {
      var l = e.selectionStart, o = e.selectionEnd, f = e.value.length;
      if (e.value = i ?? "", o !== null) {
        var u = e.value.length;
        l === o && o === f && u > f ? (e.selectionStart = u, e.selectionEnd = u) : (e.selectionStart = l, e.selectionEnd = Math.min(o, u));
      }
    }
  }), // If we are hydrating and the value has since changed,
  // then use the updated value from the input instead.
  (N && e.defaultValue !== e.value || // If defaultValue is set, then value == defaultValue
  // TODO Svelte 6: remove input.value check and set to empty string?
  je(t) == null && e.value) && (r(rn(e) ? nn(e.value) : e.value), g !== null && n.add(g)), Pr(() => {
    var s = t();
    if (e === document.activeElement) {
      var i = (
        /** @type {Batch} */
        g
      );
      if (n.has(i))
        return;
    }
    rn(e) && s === nn(e.value) || e.type === "date" && !s && !e.value || s !== e.value && (e.value = s ?? "");
  });
}
function Na(e, t, r = t) {
  Fs(e, "change", (n) => {
    var s = n ? e.defaultChecked : e.checked;
    r(s);
  }), // If we are hydrating and the value has since changed,
  // then use the update value from the input instead.
  (N && e.defaultChecked !== e.checked || // If defaultChecked is set, then checked == defaultChecked
  je(t) == null) && r(e.checked), Pr(() => {
    var n = t();
    e.checked = !!n;
  });
}
function rn(e) {
  var t = e.type;
  return t === "number" || t === "range";
}
function nn(e) {
  return e === "" ? null : +e;
}
function Pa(e = !1) {
  const t = (
    /** @type {ComponentContextLegacy} */
    I
  ), r = t.l.u;
  if (!r) return;
  let n = () => oa(t.s);
  if (e) {
    let s = 0, i = (
      /** @type {Record<string, any>} */
      {}
    );
    const l = /* @__PURE__ */ qn(() => {
      let o = !1;
      const f = t.s;
      for (const u in f)
        f[u] !== i[u] && (i[u] = f[u], o = !0);
      return o && s++, s;
    });
    n = () => h(l);
  }
  r.b.length && Xl(() => {
    ps(t, n), sn(r.b);
  }), vn(() => {
    const s = je(() => r.m.map(_l));
    return () => {
      for (const i of s)
        typeof i == "function" && i();
    };
  }), r.a.length && vn(() => {
    ps(t, n), sn(r.a);
  });
}
function ps(e, t) {
  if (e.l.s)
    for (const r of e.l.s) h(r);
  t();
}
let pr = !1;
function La(e) {
  var t = pr;
  try {
    return pr = !1, [e(), pr];
  } finally {
    pr = t;
  }
}
function Ma(e, t, r, n) {
  var B;
  var s = !Nt || (r & il) !== 0, i = (r & ll) !== 0, l = (
    /** @type {V} */
    n
  ), o = !0, f = () => (o && (o = !1, l = /** @type {V} */
  n), l);
  let u;
  {
    var v = wt in e || Ts in e;
    u = ((B = ft(e, t)) == null ? void 0 : B.set) ?? (v && t in e ? (R) => e[t] = R : void 0);
  }
  var c, k = !1;
  [c, k] = La(() => (
    /** @type {V} */
    e[t]
  )), c === void 0 && n !== void 0 && (c = f(), u && (s && Ol(), u(c)));
  var d;
  if (s ? d = () => {
    var R = (
      /** @type {V} */
      e[t]
    );
    return R === void 0 ? f() : (o = !0, R);
  } : d = () => {
    var R = (
      /** @type {V} */
      e[t]
    );
    return R !== void 0 && (l = /** @type {V} */
    void 0), R === void 0 ? l : R;
  }, u) {
    var p = e.$$legacy;
    return (
      /** @type {() => V} */
      (function(R, Ye) {
        return arguments.length > 0 ? ((!s || !Ye || p || k) && u(Ye ? d() : R), R) : d();
      })
    );
  }
  var _ = !1, E = /* @__PURE__ */ zs(() => (_ = !1, d()));
  h(E);
  var P = (
    /** @type {Effect} */
    S
  );
  return (
    /** @type {() => V} */
    (function(R, Ye) {
      if (arguments.length > 0) {
        const vt = Ye ? h(E) : s && i ? gt(R) : R;
        return y(E, vt), _ = !0, l !== void 0 && (l = vt), R;
      }
      return Be && _ || (P.f & K) !== 0 ? E.v : h(E);
    })
  );
}
function Da(e) {
  return new Ia(e);
}
var De, oe;
class Ia {
  /**
   * @param {ComponentConstructorOptions & {
   *  component: any;
   * }} options
   */
  constructor(t) {
    /** @type {any} */
    x(this, De);
    /** @type {Record<string, any>} */
    x(this, oe);
    var i;
    var r = /* @__PURE__ */ new Map(), n = (l, o) => {
      var f = /* @__PURE__ */ z(o, !1, !1);
      return r.set(l, f), f;
    };
    const s = new Proxy(
      { ...t.props || {}, $$events: {} },
      {
        get(l, o) {
          return h(r.get(o) ?? n(o, Reflect.get(l, o)));
        },
        has(l, o) {
          return o === Ts ? !0 : (h(r.get(o) ?? n(o, Reflect.get(l, o))), Reflect.has(l, o));
        },
        set(l, o, f) {
          return y(r.get(o) ?? n(o, f), f), Reflect.set(l, o, f);
        }
      }
    );
    w(this, oe, (t.hydrate ? ga : gi)(t.component, {
      target: t.target,
      anchor: t.anchor,
      props: s,
      context: t.context,
      intro: t.intro ?? !1,
      recover: t.recover,
      transformError: t.transformError
    })), (!((i = t == null ? void 0 : t.props) != null && i.$$host) || t.sync === !1) && An(), w(this, De, s.$$events);
    for (const l of Object.keys(a(this, oe)))
      l === "$set" || l === "$destroy" || l === "$on" || Jt(this, l, {
        get() {
          return a(this, oe)[l];
        },
        /** @param {any} value */
        set(o) {
          a(this, oe)[l] = o;
        },
        enumerable: !0
      });
    a(this, oe).$set = /** @param {Record<string, any>} next */
    (l) => {
      Object.assign(s, l);
    }, a(this, oe).$destroy = () => {
      ma(a(this, oe));
    };
  }
  /** @param {Record<string, any>} props */
  $set(t) {
    a(this, oe).$set(t);
  }
  /**
   * @param {string} event
   * @param {(...args: any[]) => any} callback
   * @returns {any}
   */
  $on(t, r) {
    a(this, De)[t] = a(this, De)[t] || [];
    const n = (...s) => r.call(this, ...s);
    return a(this, De)[t].push(n), () => {
      a(this, De)[t] = a(this, De)[t].filter(
        /** @param {any} fn */
        (s) => s !== n
      );
    };
  }
  $destroy() {
    a(this, oe).$destroy();
  }
}
De = new WeakMap(), oe = new WeakMap();
let $i;
typeof HTMLElement == "function" && ($i = class extends HTMLElement {
  /**
   * @param {*} $$componentCtor
   * @param {*} $$slots
   * @param {ShadowRootInit | undefined} shadow_root_init
   */
  constructor(t, r, n) {
    super();
    /** The Svelte component constructor */
    L(this, "$$ctor");
    /** Slots */
    L(this, "$$s");
    /** @type {any} The Svelte component instance */
    L(this, "$$c");
    /** Whether or not the custom element is connected */
    L(this, "$$cn", !1);
    /** @type {Record<string, any>} Component props data */
    L(this, "$$d", {});
    /** `true` if currently in the process of reflecting component props back to attributes */
    L(this, "$$r", !1);
    /** @type {Record<string, CustomElementPropDefinition>} Props definition (name, reflected, type etc) */
    L(this, "$$p_d", {});
    /** @type {Record<string, EventListenerOrEventListenerObject[]>} Event listeners */
    L(this, "$$l", {});
    /** @type {Map<EventListenerOrEventListenerObject, Function>} Event listener unsubscribe functions */
    L(this, "$$l_u", /* @__PURE__ */ new Map());
    /** @type {any} The managed render effect for reflecting attributes */
    L(this, "$$me");
    /** @type {ShadowRoot | null} The ShadowRoot of the custom element */
    L(this, "$$shadowRoot", null);
    this.$$ctor = t, this.$$s = r, n && (this.$$shadowRoot = this.attachShadow(n));
  }
  /**
   * @param {string} type
   * @param {EventListenerOrEventListenerObject} listener
   * @param {boolean | AddEventListenerOptions} [options]
   */
  addEventListener(t, r, n) {
    if (this.$$l[t] = this.$$l[t] || [], this.$$l[t].push(r), this.$$c) {
      const s = this.$$c.$on(t, r);
      this.$$l_u.set(r, s);
    }
    super.addEventListener(t, r, n);
  }
  /**
   * @param {string} type
   * @param {EventListenerOrEventListenerObject} listener
   * @param {boolean | AddEventListenerOptions} [options]
   */
  removeEventListener(t, r, n) {
    if (super.removeEventListener(t, r, n), this.$$c) {
      const s = this.$$l_u.get(r);
      s && (s(), this.$$l_u.delete(r));
    }
  }
  async connectedCallback() {
    if (this.$$cn = !0, !this.$$c) {
      let t = function(s) {
        return (i) => {
          const l = Cn("slot");
          s !== "default" && (l.name = s), ie(i, l);
        };
      };
      if (await Promise.resolve(), !this.$$cn || this.$$c)
        return;
      const r = {}, n = ja(this);
      for (const s of this.$$s)
        s in n && (s === "default" && !this.$$d.children ? (this.$$d.children = t(s), r.default = !0) : r[s] = t(s));
      for (const s of this.attributes) {
        const i = this.$$g_p(s.name);
        i in this.$$d || (this.$$d[i] = mr(i, s.value, this.$$p_d, "toProp"));
      }
      for (const s in this.$$p_d)
        !(s in this.$$d) && this[s] !== void 0 && (this.$$d[s] = this[s], delete this[s]);
      this.$$c = Da({
        component: this.$$ctor,
        target: this.$$shadowRoot || this,
        props: {
          ...this.$$d,
          $$slots: r,
          $$host: this
        }
      }), this.$$me = Zl(() => {
        Pr(() => {
          var s;
          this.$$r = !0;
          for (const i of wr(this.$$c)) {
            if (!((s = this.$$p_d[i]) != null && s.reflect)) continue;
            this.$$d[i] = this.$$c[i];
            const l = mr(
              i,
              this.$$d[i],
              this.$$p_d,
              "toAttribute"
            );
            l == null ? this.removeAttribute(this.$$p_d[i].attribute || i) : this.setAttribute(this.$$p_d[i].attribute || i, l);
          }
          this.$$r = !1;
        });
      });
      for (const s in this.$$l)
        for (const i of this.$$l[s]) {
          const l = this.$$c.$on(s, i);
          this.$$l_u.set(i, l);
        }
      this.$$l = {};
    }
  }
  // We don't need this when working within Svelte code, but for compatibility of people using this outside of Svelte
  // and setting attributes through setAttribute etc, this is helpful
  /**
   * @param {string} attr
   * @param {string} _oldValue
   * @param {string} newValue
   */
  attributeChangedCallback(t, r, n) {
    var s;
    this.$$r || (t = this.$$g_p(t), this.$$d[t] = mr(t, n, this.$$p_d, "toProp"), (s = this.$$c) == null || s.$set({ [t]: this.$$d[t] }));
  }
  disconnectedCallback() {
    this.$$cn = !1, Promise.resolve().then(() => {
      !this.$$cn && this.$$c && (this.$$c.$destroy(), this.$$me(), this.$$c = void 0);
    });
  }
  /**
   * @param {string} attribute_name
   */
  $$g_p(t) {
    return wr(this.$$p_d).find(
      (r) => this.$$p_d[r].attribute === t || !this.$$p_d[r].attribute && r.toLowerCase() === t
    ) || t;
  }
});
function mr(e, t, r, n) {
  var i;
  const s = (i = r[e]) == null ? void 0 : i.type;
  if (t = s === "Boolean" && typeof t != "boolean" ? t != null : t, !n || !r[e])
    return t;
  if (n === "toAttribute")
    switch (s) {
      case "Object":
      case "Array":
        return t == null ? null : JSON.stringify(t);
      case "Boolean":
        return t ? "" : null;
      case "Number":
        return t ?? null;
      default:
        return t;
    }
  else
    switch (s) {
      case "Object":
      case "Array":
        return t && JSON.parse(t);
      case "Boolean":
        return t;
      // conversion already handled above
      case "Number":
        return t != null ? +t : t;
      default:
        return t;
    }
}
function ja(e) {
  const t = {};
  return e.childNodes.forEach((r) => {
    t[
      /** @type {Element} node */
      r.slot || "default"
    ] = !0;
  }), t;
}
function Fa(e, t, r, n, s, i) {
  let l = class extends $i {
    constructor() {
      super(e, r, s), this.$$p_d = t;
    }
    static get observedAttributes() {
      return wr(t).map(
        (o) => (t[o].attribute || o).toLowerCase()
      );
    }
  };
  return wr(t).forEach((o) => {
    Jt(l.prototype, o, {
      get() {
        return this.$$c && o in this.$$c ? this.$$c[o] : this.$$d[o];
      },
      set(f) {
        var c;
        f = mr(o, f, t), this.$$d[o] = f;
        var u = this.$$c;
        if (u) {
          var v = (c = ft(u, o)) == null ? void 0 : c.get;
          v ? u[o] = f : u.$set({ [o]: f });
        }
      }
    });
  }), n.forEach((o) => {
    Jt(l.prototype, o, {
      get() {
        var f;
        return (f = this.$$c) == null ? void 0 : f[o];
      }
    });
  }), e.element = /** @type {any} */
  l, l;
}
var Ba = /* @__PURE__ */ me('<span class="status-badge success svelte-1b09tyq">● Connected</span>'), za = /* @__PURE__ */ me('<span class="status-badge warning svelte-1b09tyq">⚠ Disconnected</span>'), Ya = /* @__PURE__ */ me('<span class="status-badge active svelte-1b09tyq">● Active</span>'), Ha = /* @__PURE__ */ me('<button class="btn-ghost small svelte-1b09tyq">Activate</button>'), Ua = /* @__PURE__ */ me('<div class="loading-state svelte-1b09tyq">Loading...</div>'), Wa = /* @__PURE__ */ me('<button class="btn-ghost svelte-1b09tyq"> </button>'), Va = /* @__PURE__ */ me("<div> </div>"), Ka = /* @__PURE__ */ me(`<div class="webhook-details"><label class="form-field svelte-1b09tyq"><span class="field-label svelte-1b09tyq" style="display: flex; align-items: center; gap: 8px; cursor: pointer;"><input type="checkbox"/> <span>Require Webhook Secret</span></span> <span class="helper-text svelte-1b09tyq">Disable for local LAN-only installs where slskd talks directly to EchoSync without an X-EchoSync-Secret header.</span></label> <label class="form-field svelte-1b09tyq"><span class="field-label svelte-1b09tyq">Webhook Callback URL</span> <div class="copy-input-wrapper svelte-1b09tyq"><input type="text" readonly="" class="input-field readonly svelte-1b09tyq"/> <button type="button" class="btn-copy svelte-1b09tyq"> </button></div> <span class="helper-text svelte-1b09tyq">Add this URL to your slskd configuration to enable real-time
              ingestion.</span></label> <div class="yaml-block svelte-1b09tyq"><div class="yaml-header svelte-1b09tyq"><span>slskd.yml Integration Config</span> <button type="button" class="btn-ghost small svelte-1b09tyq"> </button></div> <pre class="code-block svelte-1b09tyq"><code> </code></pre></div> <div class="actions-row svelte-1b09tyq"><button class="btn-ghost svelte-1b09tyq"> </button> <button class="btn-ghost svelte-1b09tyq">Refresh Details</button></div> <!></div>`), Ga = /* @__PURE__ */ me('<div class="loading-state svelte-1b09tyq">Loading webhook configuration...</div>'), Ja = /* @__PURE__ */ me(
  `<div class="settings-section svelte-1b09tyq"><h3 class="section-title svelte-1b09tyq">Server Configuration</h3> <div class="form-grid svelte-1b09tyq"><label class="form-field svelte-1b09tyq"><span class="field-label svelte-1b09tyq">Server URL</span> <input type="text" placeholder="http://192.168.1.100:5030" class="input-field svelte-1b09tyq"/> <span class="helper-text svelte-1b09tyq">Enter your slskd server address (include port, default :5030)</span></label> <label class="form-field svelte-1b09tyq"><span class="field-label svelte-1b09tyq">Server Name (Optional)</span> <input type="text" placeholder="My slskd Server" class="input-field svelte-1b09tyq"/></label> <label class="form-field svelte-1b09tyq"><span class="field-label svelte-1b09tyq">API Key</span> <div class="password-wrapper svelte-1b09tyq"><input placeholder="Enter API key" class="input-field svelte-1b09tyq"/> <button type="button" class="toggle-visibility svelte-1b09tyq"> </button></div> <span class="helper-text svelte-1b09tyq">API key from slskd settings (Options → Security → API Keys)</span></label> <div class="actions-row svelte-1b09tyq"><button class="btn-primary svelte-1b09tyq"> </button> <!></div></div></div> <div class="settings-section webhook-section svelte-1b09tyq"><h3 class="section-title svelte-1b09tyq">Webhooks & Automation</h3> <p class="section-description svelte-1b09tyq">Configure slskd to immediately notify EchoSync upon download completion
        or failure. This enables real-time tag verification, automatic library
        admission, and immediate daemon transfer eviction.</p> <!></div>`,
  1
), Xa = /* @__PURE__ */ me('<section class="plugin-card svelte-1b09tyq"><div class="card-header svelte-1b09tyq"><div class="header-left svelte-1b09tyq"><h2 class="card-title svelte-1b09tyq">Slskd</h2> <div class="badges svelte-1b09tyq"><span class="type-badge svelte-1b09tyq">Download Client</span> <!> <!></div></div> <div class="header-right svelte-1b09tyq"><!> <button class="btn-ghost svelte-1b09tyq"> </button></div></div> <!></section>');
const Za = {
  hash: "svelte-1b09tyq",
  code: '.plugin-card.svelte-1b09tyq {background:var(--bg-surface, #0f172a);backdrop-filter:blur(12px);border:1px solid var(--border-subtle, #1e293b);border-radius:var(--radius, 12px);padding:24px;margin-bottom:24px;color:var(--text-primary, #f8fafc);}.card-header.svelte-1b09tyq {display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;padding-bottom:12px;border-bottom:1px solid var(--border-subtle, #1e293b);}.header-left.svelte-1b09tyq {display:flex;align-items:center;gap:16px;}.card-title.svelte-1b09tyq {margin:0;font-size:20px;font-weight:700;}.badges.svelte-1b09tyq {display:flex;gap:8px;}.type-badge.svelte-1b09tyq {font-size:10px;padding:2px 8px;background:rgba(20, 184, 166, 0.15);color:var(--color-primary, #14b8a6);border-radius:4px;font-weight:700;text-transform:uppercase;}.status-badge.svelte-1b09tyq {font-size:10px;padding:2px 8px;border-radius:4px;font-weight:700;}.status-badge.success.svelte-1b09tyq {background:rgba(16, 185, 129, 0.15);color:#10b981;}.status-badge.warning.svelte-1b09tyq {background:rgba(234, 179, 8, 0.15);color:#eab308;}.status-badge.active.svelte-1b09tyq {background:rgba(20, 184, 166, 0.15);color:var(--color-primary, #14b8a6);}.header-right.svelte-1b09tyq {display:flex;gap:8px;}.btn-ghost.svelte-1b09tyq {padding:8px 16px;background:var(--bg-surface-elevated, #1e293b);border:1px solid var(--border-subtle, #334155);color:var(--text-primary, #f8fafc);border-radius:8px;font-size:13px;cursor:pointer;transition:all 0.2s;}.btn-ghost.small.svelte-1b09tyq {padding:4px 12px;font-size:11px;font-weight:700;background:var(--color-primary, #14b8a6);color:var(--bg-canvas, #000000);border:none;}.btn-ghost.svelte-1b09tyq:hover {background:var(--bg-surface-elevated);filter:brightness(1.2);}.btn-primary.svelte-1b09tyq {padding:10px 20px;background:var(--color-primary, #14b8a6);color:var(--bg-canvas, #000000);border:none;border-radius:8px;font-weight:600;cursor:pointer;transition:all 0.2s;}.btn-primary.svelte-1b09tyq:hover {opacity:0.9;}.loading-state.svelte-1b09tyq {padding:24px;text-align:center;color:var(--text-secondary, #94a3b8);}.settings-section.svelte-1b09tyq {margin-top:16px;}.section-title.svelte-1b09tyq {margin:0 0 16px 0;font-size:16px;font-weight:600;}.form-grid.svelte-1b09tyq {display:flex;flex-direction:column;gap:16px;}.form-field.svelte-1b09tyq {display:flex;flex-direction:column;gap:6px;}.field-label.svelte-1b09tyq {font-size:13px;color:var(--text-secondary, #94a3b8);}.input-field.svelte-1b09tyq {width:100%;padding:10px 14px;background:var(--bg-surface-elevated, #1e293b);border:1px solid var(--border-subtle, #334155);border-radius:8px;color:var(--text-primary, #f8fafc);font-size:14px;transition:all 0.2s;}.input-field.svelte-1b09tyq:focus {outline:none;border-color:var(--color-primary, #14b8a6);box-shadow:0 0 0 2px rgba(20, 184, 166, 0.1);}.password-wrapper.svelte-1b09tyq {position:relative;display:flex;align-items:center;}.toggle-visibility.svelte-1b09tyq {position:absolute;right:12px;background:none;border:none;cursor:pointer;opacity:0.6;color:var(--text-primary, #f8fafc);}.helper-text.svelte-1b09tyq {font-size:11px;color:var(--text-secondary, #94a3b8);}.actions-row.svelte-1b09tyq {display:flex;gap:12px;flex-wrap:wrap;margin-top:8px;}.webhook-section.svelte-1b09tyq {border-top:1px solid var(--border-subtle, #1e293b);padding-top:20px;margin-top:24px;}.section-description.svelte-1b09tyq {font-size:13px;color:var(--text-secondary, #94a3b8);margin:-8px 0 16px 0;line-height:1.4;}.copy-input-wrapper.svelte-1b09tyq {display:flex;gap:8px;}.input-field.readonly.svelte-1b09tyq {background:rgba(15, 23, 42, 0.6);color:var(--color-primary, #14b8a6);font-family:monospace;font-size:12px;}.btn-copy.svelte-1b09tyq {padding:0 16px;background:var(--bg-surface-elevated, #1e293b);border:1px solid var(--border-subtle, #334155);color:var(--text-primary, #f8fafc);border-radius:8px;font-size:12px;cursor:pointer;font-weight:600;transition:all 0.2s;white-space:nowrap;}.btn-copy.svelte-1b09tyq:hover {background:var(--color-primary, #14b8a6);color:#000;}.yaml-block.svelte-1b09tyq {margin-top:12px;background:#090d16;border:1px solid var(--border-subtle, #1e293b);border-radius:8px;overflow:hidden;}.yaml-header.svelte-1b09tyq {display:flex;justify-content:space-between;align-items:center;padding:8px 12px;background:rgba(30, 41, 59, 0.4);border-bottom:1px solid var(--border-subtle, #1e293b);font-size:12px;font-weight:600;color:var(--text-secondary, #94a3b8);}.code-block.svelte-1b09tyq {margin:0;padding:12px;font-family:"JetBrains Mono", "Fira Code", monospace;font-size:12px;color:#38bdf8;overflow-x:auto;white-space:pre;line-height:1.4;}.test-result-banner.svelte-1b09tyq {margin-top:12px;padding:10px 14px;border-radius:8px;font-size:13px;font-weight:500;}.test-result-banner.success.svelte-1b09tyq {background:rgba(16, 185, 129, 0.15);color:#10b981;border:1px solid rgba(16, 185, 129, 0.3);}.test-result-banner.error.svelte-1b09tyq {background:rgba(239, 68, 68, 0.15);color:#ef4444;border:1px solid rgba(239, 68, 68, 0.3);}'
};
function Qa(e, t) {
  Ps(t, !1), xa(e, Za);
  let r = Ma(t, "apiBase", 12, ""), n = /* @__PURE__ */ z(""), s = /* @__PURE__ */ z(""), i = /* @__PURE__ */ z(""), l = /* @__PURE__ */ z(!1), o = /* @__PURE__ */ z(!0), f = /* @__PURE__ */ z(!1), u = /* @__PURE__ */ z(!1), v = /* @__PURE__ */ z(!1), c = /* @__PURE__ */ z(!1), k = /* @__PURE__ */ z(!1), d = !1, p = /* @__PURE__ */ z(!1), _ = /* @__PURE__ */ z(null), E = /* @__PURE__ */ z(!1), P = /* @__PURE__ */ z(!1), B = /* @__PURE__ */ z(null), R = /* @__PURE__ */ z(!0), Ye = /* @__PURE__ */ z(!1), vt = /* @__PURE__ */ z(!1), Lr = /* @__PURE__ */ z(!1);
  $a(async () => {
    await Mr(), await Ei(), await Mn(), y(o, !1);
  });
  async function Mn() {
    try {
      y(E, !0);
      const m = await (await fetch(`${r()}/webhooks/info`)).json();
      m && typeof m.require_webhook_secret == "boolean" && y(R, m.require_webhook_secret), m && m.endpoint && y(_, m.endpoint);
    } catch (b) {
      console.error("Failed to load webhook info:", b);
    } finally {
      y(E, !1);
    }
  }
  async function ki() {
    try {
      y(Ye, !0), y(B, null);
      const b = await fetch(`${r()}/webhooks/settings`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ require_webhook_secret: h(R) })
      }), m = await b.json();
      b.ok && m && (typeof m.require_webhook_secret == "boolean" && y(R, m.require_webhook_secret), m.endpoint && y(_, m.endpoint));
    } catch (b) {
      console.error("Failed to update webhook auth setting:", b);
    } finally {
      y(Ye, !1);
    }
  }
  async function xi() {
    try {
      y(P, !0), y(B, null);
      const b = await fetch(`${r()}/webhooks/test`, { method: "POST" }), m = await b.json();
      b.ok && m.success ? y(B, {
        success: !0,
        message: "Ping successful! Webhook gateway received and dispatched event."
      }) : y(B, { success: !1, message: m.detail || "Ping failed." });
    } catch (b) {
      y(B, { success: !1, message: `Ping failed: ${b.message}` });
    } finally {
      y(P, !1);
    }
  }
  async function Ei() {
    try {
      const m = await (await fetch(`${r()}/download-clients/active`)).json();
      y(p, m.active_client === "slskd");
    } catch (b) {
      console.error("Failed to check active status:", b);
    }
  }
  async function Si() {
    try {
      await fetch(`${r()}/download-clients/activate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ client: "slskd" })
      }), y(p, !0);
    } catch (b) {
      console.error("Failed to activate client:", b);
    }
  }
  async function Mr() {
    try {
      const m = await (await fetch(`${r()}/settings`)).json();
      m && (y(n, m.slskd_url || ""), y(i, m.server_name || ""), y(s, m.api_key || ""), y(k, m.has_api_key || !1), y(l, m.configured || !1), typeof m.require_webhook_secret == "boolean" && y(R, m.require_webhook_secret));
    } catch (b) {
      console.error("Failed to load slskd settings:", b);
    }
  }
  async function qi() {
    if (!h(n).trim()) {
      console.error("Server URL is required");
      return;
    }
    try {
      y(f, !0);
      const b = { slskd_url: h(n), server_name: h(i) };
      h(s) && h(s) !== "****" && (b.api_key = h(s)), await fetch(`${r()}/settings`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(b)
      }), await Mr();
    } catch (b) {
      console.error("Failed to save slskd settings:", b);
    } finally {
      y(f, !1);
    }
  }
  async function Ti() {
    if (h(n).trim())
      try {
        y(u, !0);
        const m = await (await fetch(`${r()}/connection/test`, { method: "POST" })).json();
        m != null && m.success ? (y(l, !0), await Mr()) : y(l, !1);
      } catch (b) {
        console.error("Failed to test slskd connection:", b), y(l, !1);
      } finally {
        y(u, !1);
      }
  }
  async function Ai() {
    const b = !h(c);
    if (y(c, b), b && h(k) && h(s) === "****" && !d)
      try {
        const Qe = await (await fetch(`${r()}/settings/key`)).json();
        Qe && Qe.api_key ? (y(s, Qe.api_key), d = !0) : y(c, !1);
      } catch {
        y(c, !1);
      }
    !b && d && (y(s, "****"), d = !1);
  }
  function Dn(b, m) {
    navigator != null && navigator.clipboard && navigator.clipboard.writeText(b).then(() => {
      m === "yaml" ? (y(vt, !0), setTimeout(() => y(vt, !1), 2e3)) : (y(Lr, !0), setTimeout(() => y(Lr, !1), 2e3));
    });
  }
  var Oi = {
    get apiBase() {
      return r();
    },
    set apiBase(b) {
      r(b), An();
    }
  };
  Pa();
  var Dr = Xa(), Ir = D(Dr), jr = D(Ir), In = C(D(jr), 2), jn = C(D(In), 2);
  {
    var Ri = (b) => {
      var m = Ba();
      ie(b, m);
    }, Ci = (b) => {
      var m = za();
      ie(b, m);
    };
    et(jn, (b) => {
      h(l) ? b(Ri) : h(n) && b(Ci, 1);
    });
  }
  var Ni = C(jn, 2);
  {
    var Pi = (b) => {
      var m = Ya();
      ie(b, m);
    };
    et(Ni, (b) => {
      h(p) && b(Pi);
    });
  }
  M(In), M(jr);
  var Fn = C(jr, 2), Bn = D(Fn);
  {
    var Li = (b) => {
      var m = Ha();
      $e("click", m, Si), ie(b, m);
    };
    et(Bn, (b) => {
      !h(p) && h(l) && b(Li);
    });
  }
  var zn = C(Bn, 2), Mi = Re(zn, !0);
  M(Fn), M(Ir);
  var Di = C(Ir, 2);
  {
    var Ii = (b) => {
      var m = Ua();
      ie(b, m);
    }, ji = (b) => {
      var m = Ja(), Qe = Wl(m), Yn = C(D(Qe), 2), Fr = D(Yn), Hn = C(D(Fr), 2);
      It(Hn), _t(2), M(Fr);
      var Br = C(Fr, 2), Un = C(D(Br), 2);
      It(Un), M(Br);
      var zr = C(Br, 2), Wn = C(D(zr), 2), fr = D(Wn);
      It(fr);
      var Vn = C(fr, 2), Fi = Re(Vn, !0);
      M(Wn), _t(2), M(zr);
      var Kn = C(zr, 2), ur = D(Kn), Bi = Re(ur, !0), zi = C(ur, 2);
      {
        var Yi = (W) => {
          var we = Wa(), Lt = Re(we, !0);
          Dt(() => {
            we.disabled = h(u), Ce(Lt, h(u) ? "Testing..." : "Test Connection");
          }), $e("click", we, Ti), ie(W, we);
        };
        et(zi, (W) => {
          h(n) && (h(k) || h(s)) && W(Yi);
        });
      }
      M(Kn), M(Yn), M(Qe);
      var Gn = C(Qe, 2), Hi = C(D(Gn), 4);
      {
        var Ui = (W) => {
          var we = Ka(), Lt = D(we), Jn = D(Lt), cr = D(Jn);
          It(cr), _t(2), M(Jn), _t(2), M(Lt);
          var Yr = C(Lt, 2), Xn = C(D(Yr), 2), Hr = D(Xn);
          It(Hr);
          var Zn = C(Hr, 2), Vi = Re(Zn, !0);
          M(Xn), _t(2), M(Yr);
          var Ur = C(Yr, 2), Wr = D(Ur), Qn = C(D(Wr), 2), Ki = Re(Qn, !0);
          M(Wr);
          var es = C(Wr, 2), Gi = D(es), Ji = Re(Gi, !0);
          M(es), M(Ur);
          var Vr = C(Ur, 2), dr = D(Vr), Xi = Re(dr, !0), ts = C(dr, 2);
          M(Vr);
          var Zi = C(Vr, 2);
          {
            var Qi = (Mt) => {
              var Kr = Va(), el = Re(Kr, !0);
              Dt(() => {
                Sa(
                  Kr,
                  1,
                  `test-result-banner ${h(B), je(() => h(B).success ? "success" : "error") ?? ""}`,
                  "svelte-1b09tyq"
                ), Ce(el, (h(B), je(() => h(B).message)));
              }), ie(Mt, Kr);
            };
            et(Zi, (Mt) => {
              h(B) && Mt(Qi);
            });
          }
          M(we), Dt(() => {
            cr.disabled = h(Ye), Ra(Hr, (h(_), je(() => `${h(_).url}${h(_).secret ? "?secret=" + h(_).secret : ""}`))), Ce(Vi, h(Lr) ? "Copied!" : "Copy"), Ce(Ki, h(vt) ? "Copied!" : "Copy YAML"), Ce(Ji, (h(_), je(() => h(_).yaml_template))), dr.disabled = h(P), Ce(Xi, h(P) ? "Pinging Webhook..." : "Test Webhook Ingress"), ts.disabled = h(E);
          }), Na(cr, () => h(R), (Mt) => y(R, Mt)), $e("change", cr, ki), $e("click", Zn, () => Dn(`${h(_).url}${h(_).secret ? "?secret=" + h(_).secret : ""}`, "url")), $e("click", Qn, () => Dn(h(_).yaml_template, "yaml")), $e("click", dr, xi), $e("click", ts, Mn), ie(W, we);
        }, Wi = (W) => {
          var we = Ga();
          ie(W, we);
        };
        et(Hi, (W) => {
          h(_) ? W(Ui) : W(Wi, -1);
        });
      }
      M(Gn), Dt(() => {
        $n(fr, "type", h(c) ? "text" : "password"), Ce(Fi, h(c) ? "🙈" : "👁️"), ur.disabled = h(f), Ce(Bi, h(f) ? "Saving..." : "Save Settings");
      }), tn(Hn, () => h(n), (W) => y(n, W)), tn(Un, () => h(i), (W) => y(i, W)), tn(fr, () => h(s), (W) => y(s, W)), $e("click", Vn, Ai), $e("click", ur, qi), ie(b, m);
    };
    et(Di, (b) => {
      h(o) ? b(Ii) : h(v) || b(ji, 1);
    });
  }
  return M(Dr), Dt(() => Ce(Mi, h(v) ? "Expand" : "Collapse")), $e("click", zn, () => y(v, !h(v))), ie(e, Dr), Ls(Oi);
}
customElements.define("slskd-dashboard-card", Fa(Qa, { apiBase: {} }, [], [], { mode: "open" }));
export {
  Qa as default
};
