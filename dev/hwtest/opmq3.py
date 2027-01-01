"""opmq2.py の「鍵」の続き。CSM の鍵と、ほかのチャンネルでも、M1 の鳴り始めが 1 標本遅いか。使い方は opmq.py と同じ（opz は無い）。"""
import sys
from pathlib import Path
import numpy as np
import opmq as O
import pgstop as P
from opmq import ALL, MARK, Rec, Song, band

PAIRS = (("M1", "C2"), ("M2", "C2"), ("M1", "M2"), ("C1", "C2"))
STEP_DEG = 360 * 6599.15 / (3579545 / 64)


def build(C):
    s = Song(C)
    s.w(*C.init())
    s.w((0x40 + 24, 8))
    s.at(MARK); s.key(0, True)
    s.at(MARK + .1); s.key(0, False)
    s.at(MARK + .25)
    for c in (0, 3, 7):
        s.con(c, 7); s.kc(c, 0x4A)
        for o in ALL:
            s.op(c, o)
    for c in (3, 7):
        for who in [(o,) for o in ALL] + list(PAIRS):
            for o in ALL:
                s.op(c, o, mul=15, tl=0x10 if o in who else 0x7F)
            for i in range(4):
                s.key(c, True, ALL); a = s.t; s.wait(.045 + .00137 * i); s.key(c, False); s.wait(.015)
                s.add(f"ch{c + 1} {'+'.join(who)}", "amp", on=a, off=a + .045, grp=f"ch{c + 1}", who=who)
        for o in ALL:
            s.op(c, o)
    # CSM。ほかのチャンネルは AR 31・TL 7Fh のまま、いっしょに鍵が入る。タイマー A は 18.3 ms
    for who in [(o,) for o in ALL] + list(PAIRS):
        for o in ALL:
            s.op(0, o, mul=15, tl=0x10 if o in who else 0x7F, rr=1)
        s.w((0x10, 0), (0x11, 0), (0x14, 0x95)); a = s.t
        s.wait(.4)
        s.w((0x14, 0x30)); s.add(f"CSM {'+'.join(who)}", "amp", on=a + .02, off=a + .4, grp="CSM", who=who)
        for o in ALL:
            s.op(0, o)
        s.wait(.03)
    s.ev.sort(key=lambda e: e[0])
    return s.ev, s.seg, s.t + .2


def measure(r, s):
    return [float(np.median(np.abs(band(r.cut(s["on"] + .004, s["off"] - .004, c), r.fs, 5500, 7700))[40:-40])) for c in (0, 1)]


def tally(C, paths):
    seg = build(C)[1]
    chip, recs, sims = O.recordings("opmq3", C, paths)
    for n, rs in [("実機", recs)] + [(m, [r]) for m, r in sims.items()]:
        got = {}
        for r in rs:
            for s in seg:
                if r.ok(s["on"] - .03, s["off"] + .005):
                    got.setdefault((s["grp"], s["who"]), []).append(measure(r, s))
        print(f"{chip} {n}（{len(rs)} 本）")
        for grp in ("ch4", "ch8", "CSM"):
            line = []
            for who in PAIRS:
                t = []
                for c in (0, 1):
                    one = np.mean([np.mean([x[c] for x in got[grp, (o,)]]) for o in who])
                    a = np.array([2 * np.degrees(np.arccos(np.clip(x[c] / one / 2, -1, 1))) / STEP_DEG for x in got[grp, who]])
                    t.append(f"{'LR'[c]} {np.median(a):.2f} ({a.min():.2f}〜{a.max():.2f})")
                line.append(f"{'+'.join(who)} {' '.join(t)}")
            print(f"  {grp}：" + "  ".join(line))


def judge(C, path):
    r = Rec(path)
    print(P.about(path, r.m, r.fs, r.late))
    for s in build(C)[1]:
        v = measure(r, s)
        print(f"  {s['name']}：L {v[0]:.4f} R {v[1]:.4f}" + ("" if r.ok(s["on"] - .03, s["off"] + .005) else "  遅れ"))


class Tune:
    name, file, model_gain = 'opmq3', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    O.main(Tune, ['opm', 'opp'])
