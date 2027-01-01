"""opmq.py の続き。opmq.py の結果で分かれた所だけを測る短い曲。使い方は opmq.py と同じ。

- 鍵   2 つのオペレータを同じ高さで同時に鳴らした和の大きさ。位相の差から、鳴り始めの標本の差が分かる。6.6 kHz では 1 標本 42.5 度
- 直線 TL を 8 段（6 dB）ずつ下げた音の大きさ。録音の側（DAC と録音機）の直線性
- Z20  YM2414 の 1Eh の感度と、bit7 を立てたときの遅い動き
- 同期 YM2414 の 1Bh bit5（2 つ目の LFO）
"""
import sys
from pathlib import Path
import numpy as np
import opmq as O
import pgstop as P
from opmq import ALL, MARK, Rec, Song, band, db, smooth, tone_db

PAIRS = (("M1", "C2"), ("M2", "C2"), ("C1", "C2"), ("M1", "M2"))


def build(C):
    s = Song(C)
    s.w(*C.init())
    s.w((0x40 + 24, 8))
    s.at(MARK); s.key(0, True)
    s.at(MARK + .1); s.key(0, False)
    s.at(MARK + .25)
    s.con(0, 7); s.kc(0, 0x4A)
    off = lambda: [s.op(0, o) for o in ALL]
    for o in ALL:
        off(); s.op(0, o, mul=15, tl=0x10)
        s.key(0, True, (o,)); a = s.t; s.wait(.06); s.key(0, False); s.wait(.02)
        s.add(f"鍵 {o} だけ", "pair", on=a, off=a + .06, one=o, ref=None)
    for p, q in PAIRS:
        off(); s.op(0, p, mul=15, tl=0x10); s.op(0, q, mul=15, tl=0x10)
        for i in range(10):
            s.key(0, True, (p, q)); a = s.t; s.wait(.045 + .00137 * i); s.key(0, False); s.wait(.015 + .00071 * i)
            s.add(f"鍵 {p} と {q}", "pair", on=a, off=a + .045, one=None, ref=(p, q))
    off()
    s.op(0, "C2", mul=8, tl=0)
    for tl in range(0, 0x48, 8):
        s.w((0x60 + 24, tl)); s.wait(.005)
        s.key(0, True); a = s.t; s.wait(.15); s.key(0, False); s.wait(.02)
        s.add(f"直線 TL {tl:02X}", "level", on=a, off=a + .15, tl=tl)
    if s.z:
        for sens, v, hold in ((0, 0x40, .15), (1, 0x40, .15), (2, 0x40, .15), (3, 0x40, .15), (3, 0x20, .15), (3, 0x60, .15), (3, 0xA0, 1.0)):
            s.w((0x38, 0), (0x1E, 0)); s.op(0, "C2", mul=8, tl=0x08, a0=sens << 5)
            s.wait(.05); s.key(0, True); a = s.t; s.wait(.1); b = s.t
            s.w((0x1E, v)); s.wait(hold); c = s.t
            s.key(0, False); s.wait(.03); s.w((0x1E, 0))
            s.add(f"Z20 感度 {sens} 1Eh = {v:02X}", "swell", on=a, mid=b, off=c, v=v)
        s.w((0x1E, 0)); s.wait(.05)
        # 2 つ目の LFO を、のこぎり波の AM で
        s.op(0, "C2", mul=8, tl=0x08, am=1)
        s.w((0x19, 0), (0x17, 0x7F), (0x38, 5), (0x1B, 0), (0x16, 0x90))
        for v in (0x10, 0x20, 0x00):
            s.w((0x09, 2)); s.wait(.01); s.w((0x09, 0))
            s.key(0, True); a = s.t; s.wait(.8); b = s.t
            s.w((0x1B, v)); s.wait(.3); s.key(0, False); s.wait(.03)
            s.add(f"同期 LFO2 1Bh = {v:02X}", "jump", on=a, mid=b, off=b + .3)
        s.w((0x17, 0), (0x38, 0), (0x1B, 0))
    s.ev.sort(key=lambda e: e[0])
    return s.ev, s.seg, s.t + .2


def measure(r, s):
    a, b, fs = s["on"], s["off"], r.fs
    if s["kind"] == "pair":
        f = O.peak(r.cut(a + .005, b - .004), fs, 6000, 7200)
        return {c: 10 ** (tone_db(r.cut(a + .006, b - .004, k), fs, f) / 20) for k, c in enumerate("LR")}
    if s["kind"] == "level":
        return {"dB": tone_db(r.cut(a + .02, b - .01), fs, 3519.55 * r.scale)}
    if s["kind"] == "swell":
        e = db(np.sqrt(smooth(np.abs(band(r.cut(a - .002, b), fs, 2500, 5000)) ** 2, fs, 4e-3)))
        at = lambda t: float(e[int((t - a + .002) * fs)])
        base = at(s["mid"] - .02)
        return {k: at(s["mid"] + t) - base for k, t in ((".03 s", .03), (".1 s", .1), (".3 s", .3), (".6 s", .6), (".95 s", .95)) if s["mid"] + t < b - .005}
    return O.measure(r, s)


def tally(C, paths):
    seg = build(C)[1]
    chip, recs, sims = O.recordings("opmq2", C, paths)
    print(f"{chip}: 録音 {len(recs)} 本、模型 {' '.join(sims)}")
    src = [("実機", recs)] + [(m, [r]) for m, r in sims.items()]
    got = {n: {} for n, _ in src}
    for n, rs in src:
        for r in rs:
            for s in seg:
                if r.ok(s["on"] - .03, s["off"] + .005):
                    got[n].setdefault(s["name"], []).append(measure(r, s))
    step = 360 * 6599.15 / (3579545 / 64)
    for s in {s["name"]: s for s in seg}.values():
        line = []
        for n, _ in src:
            v = got[n].get(s["name"])
            if not v:
                line.append(f"{n} 無し"); continue
            if s["kind"] == "pair" and s["ref"]:
                one = {c: np.mean([np.mean([x[c] for x in got[n][f"鍵 {o} だけ"]]) for o in s["ref"]]) for c in "LR"}
                t = []
                for c in "LR":
                    a = np.array([2 * np.degrees(np.arccos(np.clip(x[c] / one[c] / 2, -1, 1))) / step for x in v])
                    t.append(f"{c} {np.median(a):.2f} ({a.min():.2f}〜{a.max():.2f})")
                line.append(f"{n} {'、'.join(t)} 標本 [{len(v)}]")
            elif s["kind"] == "pair":
                line.append(f"{n} {np.mean([db(x['L']) for x in v]):.2f} dB")
            elif s["kind"] == "level":
                z = np.mean([x["dB"] for x in got[n]["直線 TL 10"]])
                y = [x["dB"] for x in v]
                line.append(f"{n} {np.mean(y):.2f} (TL 10 から {np.mean(y) - z:+.2f}、式 {-.75 * (s['tl'] - 16):+.2f})")
            else:
                line.append(f"{n} " + " ".join(f"{k} {np.median([x[k] for x in v]):.2f}" for k in v[0]))
        print(f"  {s['name']}：" + "  | ".join(line))


def judge(C, path):
    r = Rec(path)
    print(P.about(path, r.m, r.fs, r.late))
    for s in build(C)[1]:
        print(f"  {s['name']}：" + "  ".join(f"{k} {v:.4f}" for k, v in measure(r, s).items()) + ("" if r.ok(s["on"] - .03, s["off"] + .005) else "  遅れ"))


class Tune:
    name, file, model_gain = 'opmq2', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    O.main(Tune, ['opm', 'opp', 'opz'])
