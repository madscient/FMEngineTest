"""YM2414 の左右の和が 16 ビットを越えたとき、頭打ちになるか、回り込むか。使い方は opmq.py と同じ（opz だけ）。

32 個のオペレータを同じ位相で重ね、TL を変えて和の大きさを動かす。220 Hz の正弦波なので、頭打ちなら奇数倍音が少し、
回り込みなら高い倍音まで強く出る。左だけを使う（pgstop.py の read と同じ理由）。大きい区間は録音機の側でも頭打ちになりやすいので、
-3 dBFS を越えないところまで利得を下げて録る。
"""
import sys
from pathlib import Path
import numpy as np
import opmq as O
import pgstop as P
from opmq import ALL, MARK, Rec, Song, tone_db

TLS = (0x1E, 0x18, 0x17, 0x15, 0x12, 0x10, 0x0E, 0x0A, 0x04, 0x00)


def build(C):
    s = Song(C)
    s.w(*C.init())
    s.w((0x40 + 24, 8))
    s.at(MARK); s.key(0, True)
    s.at(MARK + .1); s.key(0, False)
    s.at(MARK + .25)
    for c in range(8):
        s.con(c, 7); s.kc(c, 0x3A)
    for tl in TLS:
        for c in range(8):
            for o in ALL:
                s.op(c, o, mul=1, tl=tl)
        s.w((C.test, 8))
        for c in range(8):
            s.key(c, True, ALL)
        s.w((C.test, 0)); a = s.t
        s.wait(.2)
        for c in range(8):
            s.key(c, False)
        s.wait(.03)
        s.add(f"32 個 TL {tl:02X}", "stack", on=a, off=a + .2, tl=tl)
    s.ev.sort(key=lambda e: e[0])
    return s.ev, s.seg, s.t + .2


def measure(r, s):
    x = r.cut(s["on"] + .03, s["off"] - .02, 0)
    f = 220 * r.scale * 219.97 / 220
    return np.array([tone_db(x, r.fs, f * (i + 1)) for i in range(30)])


def tally(C, paths):
    seg = build(C)[1]
    chip, recs, sims = O.recordings("opmq4", C, paths)
    for r in sims.values():     # 模型は、0.5 秒が曲の 0 秒。大きい音が早く来るので、目印からは探せない
        r.t0, r.scale = .5, 55930 / (3579545 / 64)
    src = [("実機", recs)] + [(m, [r]) for m, r in sims.items()]
    for s in seg:
        v = {n: np.mean([measure(r, s) for r in rs], axis=0) for n, rs in src if rs}
        print(f"{s['name']}（和の最大 {32 * 8188 * 10 ** (-.75 * s['tl'] / 20):.0f}）")
        for n, h in v.items():
            e = ""
            if "実機" in v and n != "実機":
                q = v["実機"]; use = (q > q.max() - 45) | (h > h.max() - 45)
                g = (q - h)[use]; e = f"  実機との差 rms {np.sqrt(np.mean((g - np.median(g)) ** 2)):.1f} dB"
            print(f"    {n:12} 基音 {h[0]:6.1f} dB  倍音 " + " ".join(f"{x - h[0]:5.0f}" for x in h[1:12]) + e)


def judge(C, path):
    r = Rec(path)
    print(P.about(path, r.m, r.fs, r.late))
    for s in build(C)[1]:
        h = measure(r, s)
        print(f"  {s['name']}：基音 {h[0]:.1f} dB  倍音 " + " ".join(f"{x - h[0]:.0f}" for x in h[1:12]) + ("" if r.ok(s["on"] - .03, s["off"] + .005) else "  遅れ"))


class Tune:
    name, file, model_gain = 'opmq4', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    O.main(Tune, ['opz'])
