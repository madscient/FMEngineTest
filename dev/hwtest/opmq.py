"""OPM・OPP・OPZ の、エミュレータどうしで答えが分かれる所を、1 本の曲にまとめて実機で測る。

    py opmq.py plan CHIP                         書き込みの列
    py opmq.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                 実機で鳴らして録る（pgstop.py と同じ）。走らせる前に利用者に一声かける
    py opmq.py sim CHIP DIR OPMSIM               模型に同じ書き込みを流し、DIR に sim_<CHIP>_<模型>.wav を置く
                                                 （OPMSIM は pgref/opmsim.cpp を組んだ exe）
    py opmq.py tally CHIP DIR                    DIR の録音と模型の、区間ごとの値を並べる
    py opmq.py show CHIP WAV ...                 録音 1 本ずつの、区間ごとの値

区間の名前の頭の番号（M6・Z9 など）は、fmgen-fix の doc/plan.md の項目の番号。続きの曲は opmq2.py（オペレータの鳴り始めの順、
TL の直線性）、opmq3.py（同じことを CSM と別のチャンネルで）、opmq4.py（YM2414 の左右の和の頭打ち）。曲の組み立てと測り方は、
ここのものを使う。

左だけを読む（pgstop.py の read と同じ理由）。左右を比べる区間だけ、両方を読む。
"""
import json
import subprocess
import sys
import wave
from pathlib import Path
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

OPS = {"M1": 0, "M2": 8, "C1": 16, "C2": 24}


class Song:
    """曲を組み立てる。時刻は self.t"""

    def __init__(self, C):
        self.C, self.ev, self.seg, self.t = C, [], [], .02
        self.z = C is P.OPZ
        self.bit = {"M1": 8, "C1": 32, "M2": 16, "C2": 64} if self.z else {"M1": 8, "C1": 16, "M2": 32, "C2": 64}

    def w(self, *regs):
        for r, v in regs:
            self.ev.append((self.t, r, v))
            self.t += STEP

    def at(self, t):
        self.t = t

    def wait(self, s):
        self.t += s

    def op(self, c, op, mul=1, tl=0x7F, ar=31, ks=0, d1r=0, am=0, d2r=0, dt2=0, d1l=0, rr=15, dt1=0, a0=0):
        r = OPS[op] + c
        regs = [(0x40 + r, dt1 << 4 | mul), (0x60 + r, tl), (0x80 + r, ks << 6 | ar), (0xA0 + r, am << 7 | a0 | d1r), (0xC0 + r, dt2 << 6 | d2r), (0xE0 + r, d1l << 4 | rr)]
        self.w(*regs)

    def key(self, c, on, ops=("C2",)):
        self.w((0x08, (sum(self.bit[o] for o in ops) if on else 0) | c))

    def con(self, c, alg, fb=0):
        self.w((0x20 + c, (0x80 if self.z else 0xC0) | fb << 3 | alg))

    def kc(self, c, kc, kf=0):
        self.w((0x28 + c, kc), (0x30 + c, kf << 2 | (1 if self.z else 0)))

    def add(self, name, kind, **k):
        self.seg.append(dict(name=name, kind=kind, **k))


ALL = ("M1", "M2", "C1", "C2")


def build(C):
    s = Song(C)
    T = C.test
    s.w(*C.init())
    s.w((0x40 + 24, 8))
    assert s.t < MARK - .02, s.t
    s.at(MARK); s.key(0, True)
    s.at(MARK + .1); s.key(0, False)
    s.at(MARK + .25)

    # ---- M6 速い減衰。KC 4Ah (キーコード 18) なので、KS 0 で速さに 2 が足される
    for rate, d1r in ((48, 23), (52, 25), (56, 27), (58, 28), (60, 29), (62, 30)):
        s.op(0, "C2", mul=8, tl=0x10, d1r=d1r, d2r=d1r, d1l=15)
        for _ in range(3):
            s.key(0, True); a = s.t
            s.wait(.045)
            s.key(0, False); s.wait(.02)
            s.add(f"M6 減衰 速さ {rate}", "fastdecay", on=a, off=a + .045)
    # ---- M8 速いアタック。減衰しきってから鳴らす
    for rate, ar in ((52, 25), (56, 27), (58, 28), (60, 29), (62, 30)):
        s.op(0, "C2", mul=15, tl=0x10, ar=ar)
        s.wait(.03)
        for _ in range(4):
            s.key(0, True); a = s.t
            s.wait(.03)
            s.key(0, False); s.wait(.04)
            s.add(f"M8 アタック 速さ {rate}", "attack", on=a, off=a + .03)

    # ---- M7 遅い減衰。6 つのチャンネルを違う高さで同時に鳴らす
    slow = [(2, 1, 0x1A, 8), (3, 1, 0x2A, 5), (4, 2, 0x1A, 12), (5, 2, 0x2A, 7), (6, 3, 0x1A, 15), (7, 3, 0x2A, 9)]
    for i, (rate, d1r, kc, mul) in enumerate(slow):
        s.con(1 + i, 7); s.kc(1 + i, kc)
        s.op(1 + i, "C2", mul=mul, tl=0x18, d1r=d1r, d2r=d1r, d1l=15)
    a = s.t
    for i in range(6):
        s.key(1 + i, True)
    s.wait(9)
    for i, (rate, d1r, kc, mul) in enumerate(slow):
        f = 440 * 2 ** ((kc >> 4) - 4) * mul
        s.add(f"M7 遅い減衰 速さ {rate}", "slow", on=a + .1, off=s.t - .05, f=f)
    for i in range(6):
        s.key(1 + i, False)
    s.wait(.05)

    # ---- M23・M24・M25・Z8 揺らした音。矩形波の LFO を、上と下で止める
    def lfo(sign):
        s.w((0x19, 0xFF), (0x19, 0), (0x1B, 1), (0x18, 0xA0), (T, 2))
        s.wait(.02)
        s.w((T, 0))
        s.wait(.8 if sign < 0 else .05)
        s.w((0x18, 0x00))
        s.wait(.01)
    for sign in (+1, -1):
        lfo(sign)
        name = "上" if sign > 0 else "下"
        s.w((0x38, 0x70))
        s.kc(0, 0x3A)
        for ks in (0, 3):
            s.op(0, "C2", mul=8, tl=0x10, ks=ks, d1r=14, d2r=14, d1l=15)
            s.key(0, True); a = s.t
            s.wait(.45)
            s.key(0, False); s.wait(.03)
            s.add(f"M23 {name}に揺らした音 KS {ks}", "decay", on=a, off=a + .45)
        s.op(0, "C2", mul=8, tl=0x10)
        s.w((0x38, 0x40))
        for kc in (0x42, 0x43, 0x44, 0x47, 0x4B, 0x4F):
            s.kc(0, kc, 32)
            s.key(0, True); a = s.t
            s.wait(.12)
            s.key(0, False); s.wait(.02)
            s.add(f"M25 KC {kc:02X} を{name}に", "pitch", on=a, off=a + .12)
        s.w((0x38, 0x70)); s.kc(0, 0x3A)
        for pms in (7, 0):
            s.w((0x38, pms << 4))
            s.key(0, True); a = s.t
            s.wait(.25)
            s.key(0, False); s.wait(.02)
            s.add(f"M24 矩形波 {name} PMS {pms}", "pitch", on=a, off=a + .25)
    # ---- M24 LFO のノイズ波形の、AM と PM の向き。1 段 36.6 ms
    s.w((0x1B, 3), (0x19, 0xFF), (0x19, 0x40), (0x38, 0x51), (0x18, 0x70))
    s.kc(0, 0x4A)
    s.op(0, "C2", mul=8, tl=0x08, am=1)
    s.key(0, True); a = s.t
    s.wait(3.0)
    s.key(0, False); s.wait(.03)
    s.add("M24 ノイズ波形の AM と PM の相関", "relation", on=a, off=a + 3.0)
    s.w((0x1B, 0), (0x19, 0x80), (0x19, 0), (0x38, 0), (0x18, 0))

    # ---- M27 減衰の途中で D1L を書き換える
    for d1l, label in ((2, "通り過ぎた所"), (9, "まだ先")):
        s.op(0, "C2", mul=8, tl=0x08, d1r=12, d1l=15)
        s.key(0, True); a = s.t
        s.wait(.65)
        b = s.t
        s.w((0xE0 + 24, d1l << 4 | 15))
        s.wait(.9)
        s.add(f"M27 D1L を{label}に書き換え", "sl", on=a, mid=b, off=s.t)
        s.key(0, False); s.wait(.03)

    # ---- M12 変調した音の波形
    for alg, fb in ((0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (1, 4), (5, 4)):
        s.con(0, alg, fb); s.kc(0, 0x3A)
        car = alg >= 4
        s.op(0, "M1", mul=7, tl=0x1C)
        s.op(0, "M2", mul=11 if alg < 5 else 2, tl=0x1C if alg < 5 else 0x14)
        s.op(0, "C1", mul=5 if not car else 3, tl=0x1C if not car else 0x14)
        s.op(0, "C2", mul=1, tl=0x0C)
        s.key(0, True, ALL); a = s.t
        s.wait(.3)
        s.key(0, False); s.wait(.03)
        s.add(f"M12 ALG {alg} FB {fb}", "spectrum", on=a, off=a + .3, f=220)
    s.con(0, 7)
    for o in ("M1", "M2", "C1"):
        s.op(0, o)

    # ---- 左右の区切り。6.6 kHz の正弦波の、左と右の位相の差
    for c in (0, 7):
        s.con(c, 7); s.kc(c, 0x4A)
        for o in ALL:
            s.op(c, o)
        for o in ALL:
            s.op(c, o, mul=15, tl=0x0C)
            s.key(c, True, (o,)); a = s.t
            s.wait(.08)
            s.key(c, False); s.wait(.02)
            s.op(c, o)
            s.add(f"M10 左右の位相 ch{c + 1} {o}", "lr", on=a, off=a + .08)

    # ---- M22・Z19 ノイズ。チャンネル 8 の C2。LFO は頭で止める
    s.w((T, 2), (0x1B, 1), (0x38 + 7, 1), (0x18, 0xA0))
    s.op(7, "C2", mul=1, tl=0x08, am=1)
    for nfrq, amd in ((31, 0), (31, 32), (31, 64), (0, 0), (None, 0)):
        s.w((0x19, amd), (0x0F, 0 if nfrq is None else 0x80 | nfrq))
        s.key(7, True); a = s.t
        s.wait(.3)
        s.key(7, False); s.wait(.02)
        s.add("Z19 ノイズ無し（対照）" if nfrq is None else f"M22 ノイズ NFRQ {nfrq} AMD {amd}", "noise", on=a, off=a + .3)
    s.w((0x0F, 0), (0x19, 0), (T, 0), (0x1B, 0))

    # ---- P5 CSM。タイマー A は 18.3 ms
    s.con(0, 7); s.kc(0, 0x4A)
    s.op(0, "C2", mul=8, tl=0x10)
    s.w((0x10, 0), (0x11, 0), (0x14, 0x95))
    a = s.t
    s.wait(.3)
    s.w((0x14, 0x30))
    s.add("M13 CSM", "csm", on=a, off=a + .3)
    s.key(0, False); s.wait(.05)

    if s.z:
        opz(s)
    else:
        # ---- M10 8 音 × 4 を同じ位相で重ねる
        for tl in (0x10, 0x04):
            for c in range(8):
                s.con(c, 7); s.kc(c, 0x3A)
                for o in ALL:
                    s.op(c, o, mul=1, tl=tl)
            s.w((T, 8))
            for c in range(8):
                s.key(c, True, ALL)
            s.w((T, 0))
            a = s.t
            s.wait(.25)
            for c in range(8):
                s.key(c, False)
            s.wait(.03)
            s.add(f"M10 32 個を重ねる TL {tl:02X}", "spectrum", on=a, off=a + .25, f=220)
    s.w((T, 0))
    s.ev.sort(key=lambda e: e[0])
    return s.ev, s.seg, s.t + .2


def opz(s):
    T = 0x09
    # ---- Z9 2 つの LFO。1 つ目は 5.1 Hz、2 つ目は 12.8 Hz の三角波
    s.w((T, 0), (0x1B, 0x0A), (0x18, 0xC8), (0x16, 0xDE), (0x19, 0x40), (0x19, 0xC0), (0x17, 0x40), (0x17, 0xC0))
    s.con(0, 7); s.kc(0, 0x4A)
    s.op(0, "C2", mul=8, tl=0x08, am=1)
    f1, f2 = (24 << 12) * (3579545 / 64) / 2 ** 30, (30 << 13) * (3579545 / 64) / 2 ** 30
    for name, kind, regs in (("AM 無し", "am", [0x00, 0x04, 0x00]), ("AM 01h", "am", [0x00, 0x04, 0x01]), ("AM 01h の後 05h", "am", [0x01, 0x05]), ("AM 05h の後 01h", "am", [0x05, 0x01]), ("AM 01h の後 04h", "am", [0x01, 0x04]),
                             ("PM 50h", "pm", [0x80, 0x50]), ("PM 50h の後 D0h", "pm", [0x50, 0xD0]), ("PM D0h の後 50h", "pm", [0xD0, 0x50]), ("PM 50h の後 80h", "pm", [0x50, 0x80])):
        s.w(*[(0x38, v) for v in regs])
        s.key(0, True); a = s.t
        s.wait(1.0)
        s.key(0, False); s.wait(.03)
        s.add(f"Z9 {name}", "lfo2", on=a, off=a + 1.0, f1=f1, f2=f2, what=kind)
    s.w((0x38, 0x80), (0x38, 0x04), (0x38, 0x00), (0x19, 0), (0x19, 0x80), (0x17, 0), (0x17, 0x80), (0x1B, 0))

    # ---- Z20 1Ch と 1Eh の、なめらかに動く音量
    for sens, sel, reg, v in ((0, 0, 0x1C, 0x40), (1, 0, 0x1C, 0x40), (2, 0, 0x1C, 0x40), (3, 0, 0x1C, 0x40), (3, 0, 0x1C, 0x7F), (3, 0, 0x1E, 0x40), (3, 8, 0x1C, 0x40), (3, 8, 0x1E, 0x40), (3, 0, 0x1C, 0xC0), (3, 0, 0x1C, 0x10)):
        s.w((0x38, sel), (0x1C, 0), (0x1E, 0))
        s.op(0, "C2", mul=8, tl=0x08, a0=sens << 5)
        s.key(0, True); a = s.t
        s.wait(.15)
        b = s.t
        s.w((reg, v))
        s.wait(.5)
        s.w((reg, v & 0x80))
        s.wait(.25)
        s.key(0, False); s.wait(.03)
        s.add(f"Z20 感度 {sens} 38h {sel:02X} {reg:02X}h = {v:02X}", "volume", on=a, mid=b, back=b + .5, off=b + .75)
    s.w((0x1C, 0), (0x1E, 0), (0x38, 0))

    # ---- LFO の同期。のこぎり波の AM、1 周 2.3 秒
    s.op(0, "C2", mul=8, tl=0x08, am=1)
    s.w((0x38, 1), (0x19, 0x7F), (0x1B, 0), (0x18, 0x90))
    for name, regs in (("1Bh = 10h", [(0x1B, 0x10)]), ("1Bh = 00h（対照）", [(0x1B, 0x00)]), ("1Bh = 10h の後の打ち直し", None)):
        s.w((T, 2)); s.wait(.01)
        if regs is None:
            s.w((0x1B, 0x10))
        s.w((T, 0))
        s.key(0, True); a = s.t
        s.wait(.8)
        b = s.t
        if regs is None:
            s.key(0, False); s.key(0, True)
        else:
            s.w(*regs)
        s.wait(.3)
        s.key(0, False); s.wait(.03)
        s.add(f"同期 {name}", "jump", on=a, mid=b, off=b + .3)
    s.w((0x1B, 0), (0x38, 0), (0x19, 0), (0x18, 0))

    # ---- Z18 15h = 0 の間の書き込み
    for name, regs, back in (("そのまま", [], []), ("40h = 90h", [(0x58, 0x90)], [(0x58, 0x08)]), ("C0h = 60h", [(0xD8, 0x60)], [(0xD8, 0)]), ("80h = 3Fh", [(0x98, 0x3F)], [(0x98, 0x1F)]), ("30h の bit0 = 0", [(0x30, 0)], [(0x30, 1)])):
        s.op(0, "C2", mul=8, tl=0x08)
        s.w((0x15, 0), *regs)
        s.key(0, True); a = s.t
        s.wait(.12)
        s.key(0, False); s.wait(.02)
        s.w(*back, (0x15, 1), (0x58, 0x80), (0xD8, 0x20), (0x30, 1))
        s.add(f"Z18 15h = 0 で {name}", "pitch", on=a, off=a + .12)

    # ---- Z8 EG シフトの掛かった音は、離しても消えないか
    s.op(0, "C2", mul=8, tl=0x08)
    for sh in (0, 1, 2, 3):
        s.w((0xD8, sh << 6 | 0x20))
        s.key(0, True); a = s.t
        s.wait(.1)
        s.key(0, False); b = s.t
        s.wait(.25)
        s.add(f"Z8 EG シフト {sh}、離した後", "rest", on=a, mid=b, off=b + .25)
    s.w((0xD8, 0x20))


# ------------------------------------------------------------------ 測る
def band(x, fs, lo, hi):
    X = np.fft.fft(x)
    f = np.fft.fftfreq(len(x), 1 / fs)
    X[(f < lo) | (f > hi)] = 0
    return 2 * np.fft.ifft(X)           # 解析信号


def db(v):
    return 20 * np.log10(np.abs(v) + 1e-9)


def peak(x, fs, lo=60, hi=12000):
    n = 1 << 18
    X = np.abs(np.fft.rfft(x * np.hanning(len(x)), n))
    f = np.fft.rfftfreq(n, 1 / fs)
    X[(f < lo) | (f > hi)] = 0
    k = int(np.argmax(X))
    a, b, c = np.log(X[k - 1:k + 2] + 1e-12)
    return (k + .5 * (a - c) / (a - 2 * b + c)) * fs / n


def tone_db(x, fs, f):
    """周波数 f の正弦波の大きさ"""
    w = np.hanning(len(x))
    t = np.arange(len(x)) / fs
    return max(db(2 * np.sum(x * w * np.exp(-2j * np.pi * g * t)) / w.sum()) for g in f * (1 + np.arange(-4e-4, 4.1e-4, 1e-4)))


def smooth(v, fs, s):
    k = max(1, int(fs * s))
    return np.convolve(v, np.ones(k) / k, "same")


class Rec:
    def __init__(self, path, mark=3519.55):
        with wave.open(str(path), "rb") as w:
            self.X = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, w.getnchannels()).astype(float) / 32768
            self.fs = w.getframerate()
        self.X = self.X - np.median(self.X, axis=0)     # 模型の描画には直流が乗る（YM2612 の DAC、SSG）
        self.m = self.X[:, 0]
        fs, x = self.fs, self.m
        e = np.sqrt(smooth(x ** 2, fs, 1e-3))
        e[:int(.1 * fs)] = 0
        lo = e[int(.1 * fs):int(.3 * fs)].max()
        k = int(np.argmax(e > max(4 * lo, .25 * e[:int(1.6 * fs)].max())))
        self.t0 = k / fs - MARK
        self.scale = peak(self.cut(MARK + .02, MARK + .09), fs, .85 * mark, 1.15 * mark) / mark      # 録音機とチップの時計の比
        js = Path(path).with_suffix(".json")
        self.late = json.loads(js.read_text())["late"] if js.exists() else []

    def cut(self, a, b, ch=None):
        x = self.m if ch is None else self.X[:, ch]
        return x[int((self.t0 + a) * self.fs):int((self.t0 + b) * self.fs)]

    def ok(self, a, b):
        return not any(a <= t <= b and d > P.LATE for t, d in self.late)


def slope(v, fs, hi, lo):
    """減衰の曲線 v (dB、最大が 0) が hi から lo まで下がる間の傾き (dB/s)"""
    i = int(np.argmax(v))
    a = next((k for k in range(i, len(v)) if v[k] < hi), None)
    b = next((k for k in range(a or 0, len(v)) if v[k] < lo), None) if a is not None else None
    if b is None or b - a < 4:
        return float("nan")
    t = np.arange(a, b) / fs
    return float(np.polyfit(t, v[a:b], 1)[0])


def harmonic_rms(a, b, use):
    """倍音の列 a・b（dB）の、use の倍音での差の rms。録音の側の高域の落ち方（周波数の 2 乗と 4 乗）を当てて除いてから測る"""
    k = np.flatnonzero(use) + 1.
    e = np.asarray(a)[use] - np.asarray(b)[use]
    A = np.stack([np.ones_like(k), (k / 20) ** 2, (k / 20) ** 4], axis=1)[:, :3 if len(k) > 8 else 1]
    c, *_ = np.linalg.lstsq(A, e, rcond=None)
    return float(np.sqrt(np.mean((e - A @ c) ** 2)))


def measure(r, s):
    k, fs, a, b = s["kind"], r.fs, s["on"], s["off"]
    if k == "fastdecay":
        x = r.cut(a - .004, b - .002)
        e = db(np.sqrt(smooth(np.abs(band(x, fs, 1500, 7000)) ** 2, fs, 2.5e-4)))
        return {"dB/ms": slope(e - e.max(), fs, -4, -30) / 1000}
    if k == "attack":
        x = r.cut(a - .006, b - .004)
        e = np.abs(band(x, fs, 3500, 11000))
        e = np.sqrt(smooth(e ** 2, fs, 1.5e-4))
        top = np.median(e[int(.6 * len(e)):])
        i9 = int(np.argmax(e > .85 * top))
        i1 = next((i for i in range(i9, 0, -1) if e[i] < .1 * top), 0)
        return {"立ち上がり ms": 1000 * (i9 - i1) / fs}
    if k == "slow":
        f = s["f"] * r.scale
        p, q = tone_db(r.cut(a + .2, a + 1.2), fs, f), tone_db(r.cut(b - 1.2, b - .2), fs, f)
        return {"dB/s": (q - p) / (b - a - 1.4)}
    if k == "decay":
        x = r.cut(a - .002, b)
        f = peak(r.cut(a + .003, a + .035), fs, 500, 6000)
        e = db(np.sqrt(smooth(np.abs(band(x, fs, .6 * f, 1.6 * f)) ** 2, fs, 2e-3)))
        return {"Hz": f / r.scale, "dB/s": slope(e - e.max(), fs, -3, -24)}
    if k == "pitch":
        return {"Hz": peak(r.cut(a + .02, b - .01), fs) / r.scale}
    if k == "relation":
        x = r.cut(a + .05, b - .05)
        z = band(x, fs, 2500, 5000)
        w = int(.004 * fs)
        fr = np.array([np.angle(np.sum(z[i + 1:i + w] * np.conj(z[i:i + w - 1]))) * fs / 2 / np.pi for i in range(0, len(z) - w, w)])
        am = np.array([db(np.sqrt(np.mean(np.abs(z[i:i + w]) ** 2))) for i in range(0, len(z) - w, w)])
        # 段の変わり目の窓を外す
        good = np.r_[False, (np.abs(np.diff(fr)) < 4) & (np.abs(np.diff(am)) < .6)]
        return {"相関": float(np.corrcoef(fr[good], am[good])[0, 1]), "窓": float(good.sum())}
    if k == "sl":
        e = db(np.sqrt(smooth(np.abs(band(r.cut(a - .002, b), fs, 2500, 5000)) ** 2, fs, 5e-3)))
        at = lambda t: float(e[int((t - a + .002) * fs)])
        top = e.max()
        return {"書く前 dB": at(s["mid"] - .01) - top, "0.4 s 後": at(s["mid"] + .4) - top, "0.8 s 後": at(s["mid"] + .8) - top}
    if k == "spectrum":
        x = r.cut(a + .05, b - .02)
        f = s["f"] * r.scale * 219.97 / 220
        return {"倍音": [tone_db(x, fs, f * (i + 1)) for i in range(45)]}
    if k == "lr":
        z = [band(r.cut(a + .01, b - .01, c), fs, 5500, 7700) for c in (0, 1)]
        return {"左-右 度": float(np.degrees(np.angle(np.sum(z[0] * np.conj(z[1]))))), "dB": float(db(np.sqrt(np.mean(np.abs(z[0]) ** 2))))}
    if k == "noise":
        x = r.cut(a + .03, b - .03)
        tot = db(np.sqrt(np.mean(np.abs(band(x, fs, 200, 20000)) ** 2)))
        return {"dB": float(tot), "440Hz の割合 dB": float(tone_db(x, fs, 439.94 * r.scale) - tot)}
    if k == "csm":
        e = np.abs(band(r.cut(a - .01, b), fs, 2500, 5000))
        e = np.sqrt(smooth(e ** 2, fs, 1e-3))
        on = e > .3 * np.percentile(e, 99.5)
        quiet = on.mean() < .9
        return {"鳴り始め 回": float(np.sum(np.diff(on.astype(int)) == 1)) if quiet and e.max() > .003 else 0., "dB": float(db(e.max()))}
    if k == "lfo2":
        z = band(r.cut(a + .03, b), fs, 2000, 5200)
        y = np.abs(z) if s["what"] == "am" else np.r_[np.angle(z[1:] * np.conj(z[:-1])), 0]
        y = smooth(20 * np.log10(y + 1e-6) if s["what"] == "am" else 1200 * np.log2(np.maximum(y, 1e-3) * fs / 2 / np.pi / 3519.55), fs, 3e-3)[int(.01 * fs):-int(.01 * fs)]
        y = y - y.mean()
        t = np.arange(len(y)) / fs
        A = np.stack([g(2 * np.pi * f * t) for f in (s["f1"], s["f2"]) for g in (np.sin, np.cos)], axis=1)
        c, *_ = np.linalg.lstsq(A, y, rcond=None)
        return {"5.1Hz": float(np.hypot(c[0], c[1])), "12.8Hz": float(np.hypot(c[2], c[3]))}
    if k == "volume":
        e = db(np.sqrt(smooth(np.abs(band(r.cut(a - .002, b), fs, 2500, 5000)) ** 2, fs, 4e-3)))
        at = lambda t: float(e[int((t - a + .002) * fs)])
        base = at(s["mid"] - .02)
        return {"0.05 s": at(s["mid"] + .05) - base, "0.45 s": at(s["mid"] + .45) - base, "戻して 0.2 s": at(s["back"] + .2) - base}
    if k == "jump":
        e = db(np.sqrt(smooth(np.abs(band(r.cut(a - .002, b), fs, 2500, 5000)) ** 2, fs, 8e-3)))
        at = lambda t: float(e[int((t - a + .002) * fs)])
        base = at(a + .05)
        return {"書く前": at(s["mid"] - .02) - base, "0.05 s 後": at(s["mid"] + .05) - base, "0.25 s 後": at(s["mid"] + .25) - base}
    if k == "rest":
        e = lambda p, q: float(db(np.sqrt(np.mean(np.abs(band(r.cut(p, q), fs, 2500, 5000)) ** 2))))
        return {"鳴っている間を 0 とした dB": e(s["mid"] + .12, b - .01) - e(a + .02, s["mid"] - .005)}
    raise ValueError(k)


MODELS = {"opm": ("nuked", "ymfm", "fmgen"), "opp": ("nuked", "ymfm", "fmgen"), "opz": ("lle", "ymfm", "fmgen")}


def timeline(C, build, path):
    ev, seg, end = build(C)
    Path(path).write_text("\n".join(f"{t:.6f} {r:02x} {v:02x}" for t, r, v in ev) + "\n")
    return end


def sim(tune, chip, out, exe):
    """模型ごとに別のプロセスで、並べて走らせる"""
    Path(out).mkdir(parents=True, exist_ok=True)
    tl = Path(out) / f"{tune.name}_{chip}.txt"
    end = timeline(P.CHIPS[chip], tune.build, tl)
    run = [(m, subprocess.Popen([exe, f"{m}:{chip}", str(tl), str(Path(out) / f"sim_{tune.name}_{chip}_{m}.wav"), f"{end:.2f}"])) for m in MODELS[chip]]
    bad = [m for m, p in run if p.wait(900)]
    tl.unlink()
    if bad:
        sys.exit(f"{' '.join(bad)} が失敗した")


def recordings(tune, C, paths, mark=3519.55):
    """(チップ, 録音, {模型: 描画})"""
    chip = next(k for k, v in P.CHIPS.items() if v is C)
    d = Path(paths[0]).parent
    return chip, [Rec(p, mark) for p in paths], {p.stem.rsplit("_", 1)[1]: Rec(p, mark) for p in sorted(d.glob(f"sim_{tune}_{chip}_*.wav"))}


def judge(C, path):
    r = Rec(path)
    print(P.about(path, r.m, r.fs, r.late))
    for s in build(C)[1]:
        v = measure(r, s)
        print(f"  {s['name']}：" + "  ".join(f"{k} {' '.join(f'{x:.1f}' for x in y[:12]) if isinstance(y, list) else f'{y:.3f}'}" for k, y in v.items()) + ("" if r.ok(s["on"] - .03, s["off"] + .005) else "  遅れ"))


def tally(C, paths):
    seg = build(C)[1]
    chip, recs, sims = recordings("opmq", C, paths)
    rows = {}
    for s in seg:
        rows.setdefault(s["name"], []).append(s)
    print(f"{chip}: 録音 {len(recs)} 本、模型 {' '.join(sims)}")
    fmt = lambda v: f"{v:.2f}" if abs(v) < 100 else f"{v:.1f}"
    for name, ss in rows.items():
        kind = ss[0]["kind"]
        real = [measure(r, s) for r in recs for s in ss if r.ok(s["on"] - .03, s["off"] + .005)]
        ref = {m: [measure(r, s) for s in ss] for m, r in sims.items()}
        if kind == "spectrum":
            line = []
            base = np.mean([v["倍音"] for v in real], axis=0) if real else None
            for m, v in ref.items():
                h = np.mean([x["倍音"] for x in v], axis=0)
                if base is None:
                    continue
                use = (h > h.max() - 40) & (base > base.max() - 40)
                line.append(f"{m} {harmonic_rms(base, h, use):.2f}")
            sp = np.mean(np.std([v["倍音"] for v in real], axis=0)[base > base.max() - 40]) if len(real) > 1 else 0
            print(f"  {name}：実機との倍音の差 rms dB  " + "  ".join(line) + f"  （録音どうしの揺れ {sp:.2f}、{len(real)} 本）")
            continue
        for key in (real or next(iter(ref.values())))[0]:
            v = [x[key] for x in real]
            v = [x for x in v if x == x]
            left = f"{fmt(np.median(v))} ({fmt(min(v))}〜{fmt(max(v))}, {len(v)})" if v else "無し"
            print(f"  {name} {key}：実機 {left}  | " + "  ".join(f"{m} {fmt(np.nanmedian([x[key] for x in y]))}" for m, y in ref.items()))


def main(tune, chips, models=True):
    """pgstop.py の口に、sim を足す"""
    if models and len(sys.argv) == 5 and sys.argv[1] == "sim" and sys.argv[2] in chips:
        sim(tune, *sys.argv[2:])
    else:
        P.main(tune, chips)


class Tune:
    name, file, model_gain = 'opmq', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    main(Tune, ['opm', 'opp', 'opz'])
