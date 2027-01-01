"""テストレジスタの「位相を 0 に戻し続ける」ビットを、FM のチップごとに実機で測る。

    py pgstop.py plan CHIP                         書き込みの列を出す
    py pgstop.py synth CHIP DIR                    見込みの 3 通り（reset・freeze・none）を計算で描き、判定に通す
    py pgstop.py model CHIP YMFMSIM DIR            ymfm に同じ書き込みを流し、判定に通す（YMFMSIM は pgref/ymfmsim.cpp を組んだ exe）
                                                   --takes N で、書き込みの時刻を揺らした N 本を、録音と同じ名前で DIR に置く
    py pgstop.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける。
                                                   RE1 のマザーは --port "RE1:デスクリプション"
    py pgstop.py show CHIP WAV ...                 録音 1 本ずつの、区間ごとの測定値
    py pgstop.py tally CHIP DIR                    DIR の録音をまとめ、書き込みの遅れなかった区間だけで数える

FMEngineTest とパッチを使わない。理由は opptest.py と同じ（送った時刻を残し、遅れた区間を外すため）。

2 つのチャンネルを正弦波で、周波数を 1 対 3 にして鳴らし、途中でビットを立てて戻す。位相を p1・p3 とすると、p3 - 3 * p1 は、
両方の位相が同時に 0 に戻れば（reset）毎回同じ値になり、止まった所で凍るなら（freeze）止める前の値のまま残り、効かなければ
（none）何も変わらない。出力の極性にも、録音の時刻にも依らない。鳴り始めの差（GAP）を区間ごとに変えて、止める前の値を散らす。
対照に、00h と、同じレジスタの別のビットを書く区間を混ぜる。後ろの 4 区間は減衰する音で、エンベロープも止まるかを見る。

ビットを戻す書き込みが 2 つのチャンネルの間に入ると、片方が 1 標本早く戻り、p3 - 3 * p1 が 1 標本ぶん（8.5〜9.5 度）ずれる。

曲（build・judge・tally）のほかの部分は dt2key.py も使う。
"""
import argparse, ctypes, json, math, subprocess, sys, tempfile, time, wave
from pathlib import Path
import numpy as np
import opptest
from mkhw import CATALOGS, INPUTS, RECORDER, check_fresh, provenance

HERE = Path(__file__).resolve().parent
FS = 48000
STEP = 1.5e-3           # 書き込み 1 件の間隔（秒）
MARK = 0.4              # 目印の音の時刻（秒）
TL = 0x18
LATE = 3e-3             # これより遅れた書き込みのある区間は、鳴り方を見ずに外す
GAP = (3.0, 3.7, 4.3, 3.4, 5.1, 4.7, 5.4, 4.1)     # 2 音の鳴り始めの差（ms）


class OPNA:
    clock, test, stop, other = 8000000, 0x21, 0x08, 0x04
    module, fnum, block = 'RE1-YM2608', 1031, 4
    f1 = fnum * 2 ** (block - 1) * (clock / 144) / 2 ** 20
    CH = (0, 0x102)                          # CH1 と CH6
    KEY = (0, 6)

    @classmethod
    def init(cls):
        ev = [(0x29, 0x80), (0x27, 0), (0x22, 0), (cls.test, 0)]
        for c, mul in zip(cls.CH, (1, 3)):
            ev += [(0xB0 + c, 0x07), (0xB4 + c, 0xC0)]
            for o in (0, 4, 8, 12):
                ev += [(0x30 + c + o, mul), (0x40 + c + o, TL if o == 12 else 0x7F), (0x50 + c + o, 0x1F),
                       (0x60 + c + o, 0), (0x70 + c + o, 0), (0x80 + c + o, 0x0F), (0x90 + c + o, 0)]
            ev += [(0xA4 + c, cls.block << 3 | cls.fnum >> 8), (0xA0 + c, cls.fnum & 255)]
        return ev

    @classmethod
    def decay(cls, on):
        return [(0x6C, 12 if on else 0), (0x8C, 0xFF if on else 0x0F)]

    @classmethod
    def key(cls, i, on):
        return [(0x28, (0x80 if on else 0) | (0, 6)[i])]


class Y8950:
    clock, test, stop, other = 3579545, 0x01, 0x04, 0x08
    module, fnum, block = 'RE1-Y8950', 577, 4
    f1 = fnum * 2 ** block * (clock / 72) / 2 ** 20
    CH = (0, 8)                              # CH1 と CH9
    MOD = (0x00, 0x12)

    @classmethod
    def init(cls):
        ev = [(cls.test, 0), (0x08, 0), (0xBD, 0)]
        for c, m, mul in zip(cls.CH, cls.MOD, (1, 3)):
            ev += [(0xC0 + c, 0x01), (0x20 + m, 0x21), (0x40 + m, 0x3F), (0x60 + m, 0xF0), (0x80 + m, 0x0F),
                   (0x23 + m, 0x20 | mul), (0x43 + m, TL), (0x63 + m, 0xF0), (0x83 + m, 0x0F),
                   (0xA0 + c, cls.fnum & 255), (0xB0 + c, cls.block << 2 | cls.fnum >> 8)]
        return ev

    @classmethod
    def decay(cls, on):
        return [(0x63, 0xF5 if on else 0xF0), (0x83, 0xFF if on else 0x0F)]

    @classmethod
    def key(cls, i, on):
        return [(0xB0 + cls.CH[i], (0x20 if on else 0) | cls.block << 2 | cls.fnum >> 8)]


class OPLL:
    # ユーザー音色は 1 つしか無く、倍率はチャンネルごとに変えられない。3 倍は F ナンバーで作る（145 と 435）
    clock, test, stop, other = 3579545, 0x0F, 0x04, 0x08
    module, mga, re1, fnum, block = None, ('MSE', 'MSE/OPLL'), 'RE1-YM2413', 145, 5
    f1 = fnum * 2 ** (block - 1) * (clock / 72) / 2 ** 18
    CH = (0, 8)                              # CH1 と CH9

    @staticmethod
    def pitch(c, block, fnum, flags=0):
        """音程と、2xh の上位（b4 がキー、b5 がサスティン）。2xh を後に書く"""
        return [(0x10 + c, fnum & 255), (0x20 + c, flags | block << 1 | fnum >> 8)]

    @classmethod
    def init(cls):
        ev = [(cls.test, 0), (0x0E, 0), (0x00, 0x21), (0x01, 0x21), (0x02, 0x3F), (0x03, 0), (0x04, 0), (0x05, 0xF0), (0x06, 0x0F), (0x07, 0x0F)]
        for c, mul in zip(cls.CH, (1, 3)):
            ev += [(0x30 + c, 0)] + cls.pitch(c, cls.block, cls.fnum * mul)
        return ev

    @classmethod
    def decay(cls, on):
        return [(0x05, 0xF5 if on else 0xF0), (0x07, 0xFF if on else 0x0F)]

    @classmethod
    def key(cls, i, on):
        return cls.pitch(cls.CH[i], cls.block, cls.fnum * (1, 3)[i], 0x10 if on else 0)[1:]


class OPLL2(OPLL):
    module, alt = 'RE1-YM2413', 'OPLL2'      # YM2420。モジュールの石を替えて測る

    @staticmethod
    def pitch(c, block, fnum, flags=0):
        return [(0x10 + c, block << 5 | fnum >> 4), (0x20 + c, flags | fnum & 15)]


class OPL2(Y8950):
    module = 'RE1-YM3812_3526'


class OPL(OPL2):
    alt = 'OPL'                              # YM3526。モジュールの石を替えて測る


class OPL3(Y8950):
    clock, module = 14318180, 'RE1-YMF262-M'
    f1 = Y8950.fnum * 2 ** Y8950.block * (clock / 288) / 2 ** 20

    @classmethod
    def init(cls):
        # 105h の b0 が 1 なら、C0h の b4・b5 を立てないと左右に出ない
        return [(0x105, 1)] + [(r, v | 0x30 if r in (0xC0, 0xC8) else v) for r, v in super().init()]


class OPL4(Y8950):
    clock, module, mga = 33868800, None, ('MSE+MoonSound', 'MoonSound/OPL4')
    f1 = Y8950.fnum * 2 ** Y8950.block * (clock / 684) / 2 ** 20

    @classmethod
    def init(cls):
        return [(0x105, 0)] + super().init()


class OPM:
    clock, test, stop, other = 3579545, 0x01, 0x08, 0x04
    module = 'RE1-YM2151'
    f1 = 8248 * (clock / 64) / 2 ** 20       # KC 4Ah、KF 0 の増分（ymfm_fm.ipp の表の 65984 / 8）
    CH = (0, 7)                              # CH1 と CH8
    PAN, KF, PRE = 0xC7, 0, []

    @classmethod
    def init(cls):
        ev = [(cls.test, 0), (0x0F, 0), (0x14, 0x30), (0x18, 0), (0x19, 0), (0x19, 0x80), (0x1B, 0)] + cls.PRE
        for c, mul in zip(cls.CH, (1, 3)):
            ev += [(0x08, c), (0x20 + c, cls.PAN), (0x28 + c, 0x4A), (0x30 + c, cls.KF), (0x38 + c, 0)] + cls.channel(c)
            for o in (0, 8, 16, 24):
                r = c + o
                ev += [(0x40 + r, mul), (0x60 + r, TL if o == 24 else 0x7F), (0x80 + r, 0x1F), (0xA0 + r, 0), (0xC0 + r, 0), (0xE0 + r, 0x0F)]
                ev += cls.slot(r)
        return ev

    @classmethod
    def channel(cls, c):
        return []

    @classmethod
    def slot(cls, r):
        return []

    @classmethod
    def decay(cls, on):
        return [(0xB8, 12 if on else 0), (0xF8, 0xFF if on else 0x0F)]

    @classmethod
    def key(cls, i, on):
        return [(0x08, (0x40 if on else 0) | cls.CH[i])]


class OPP(OPM):
    test, alt = 0x09, 'OPP'


class OPZ(OPM):
    test, alt = 0x09, 'OPZ'
    PAN, KF = 0x87, 1                        # 20h の b7 と 30h の b0 が左右の出力、20h の b6 は割り込みの許可
    PRE = [(0x0A, 0x04), (0x15, 0x01), (0x16, 0), (0x17, 0), (0x17, 0x80)]

    @classmethod
    def channel(cls, c):
        return [(c, 0x10), (0x38 + c, 0x84)]

    @classmethod
    def slot(cls, r):
        return [(0x40 + r, 0x80), (0xC0 + r, 0x20)]


CHIPS = {'opna': OPNA, 'y8950': Y8950, 'opll': OPLL, 'opll2': OPLL2, 'opl2': OPL2, 'opl': OPL, 'opl3': OPL3, 'opl4': OPL4, 'opm': OPM, 'opp': OPP, 'opz': OPZ}


def build(C):
    """(時刻, 番地, 値) の列と、区間 [(名前, 種類, 鳴り始め, 止める, 戻す, 離す, 書く値)]"""
    ev, seg, t = [], [], 0.05

    def put(at, regs):
        for r, v in regs:
            ev.append((at, r, v))
            at += STEP
        return at

    put(t, C.init())
    put(MARK, C.key(0, True))
    put(MARK + 0.1, C.key(0, False))
    t = MARK + 0.4
    plan = zip(('stop', '00h', 'stop', 'other', 'stop', 'stop', '00h', 'other'), GAP, (.300, .300, .333, .300, .257, .411, .300, .300))
    value = {'stop': C.stop, '00h': 0, 'other': C.other}
    for name, gap, hold in plan:
        v = value[name]
        put(t, C.key(0, True))
        put(t + gap * 1e-3, C.key(1, True))
        a, b = t + .3, t + .3 + hold
        ev += [(a, C.test, v), (b, C.test, 0)]
        put(b + .3, C.key(0, False) + C.key(1, False))
        seg.append((name, 'two', t, a, b, b + .3, v))
        t = b + .45
    put(t, C.decay(True))
    t += .02
    for name, v in (('stop', C.stop), ('00h', 0), ('stop', C.stop), ('00h', 0)):
        put(t, C.key(0, True))
        a, b = t + .2, t + .5
        ev += [(a, C.test, v), (b, C.test, 0)]
        put(b + .25, C.key(0, False))
        seg.append((name, 'decay', t, a, b, b + .25, v))
        t = b + .45
    put(t, C.decay(False) + [(C.test, 0)])
    ev.sort(key=lambda e: e[0])
    return ev, seg, t + .2


def synth(C, how):
    """見込み。エンベロープは平らな音と、50 dB/s の減衰だけ"""
    ev, seg, end = build(C)
    n = int((end + 1.0) * FS)
    x = np.random.default_rng(1).normal(0, 1e-3, n)
    tt = np.arange(n) / FS - 0.5
    f = (C.f1, 3 * C.f1)
    m = (tt >= MARK) & (tt < MARK + .1)
    x[m] += .2 * np.sin(2 * np.pi * f[0] * (tt[m] - MARK))
    for k, (name, kind, on, a, b, off, v) in enumerate(seg):
        starts = (on, on + GAP[k] * 1e-3 if kind == 'two' else on)
        for i in ((0, 1) if kind == 'two' else (0,)):
            m = (tt >= starts[i]) & (tt < off)
            u = tt[m]
            ph = 2 * np.pi * f[i] * (u - starts[i])
            if v == C.stop and how != 'none':
                h, r = (u >= a) & (u < b), u >= b
                pa = 2 * np.pi * f[i] * (a - starts[i])
                ph[h] = 0 if how == 'reset' else pa
                ph[r] = 2 * np.pi * f[i] * (u[r] - b) + (0 if how == 'reset' else pa)
            g = .2 * (10 ** (-50 * (u - on) / 20) if kind == 'decay' else 1)
            x[m] += g * np.sin(ph)
    return x


def save(path, x):
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(FS)
        w.writeframes(np.repeat((x * 32767).astype('<i2')[:, None], 2, axis=1).tobytes())


def read(path):
    """録音の (読むチャンネル, 標本化周波数, 曲の 0 秒が録音の何秒か, 書き込みの遅れの列)

    左を読む。目印の音が左より 0.3 dB 以上大きいチャンネルがあれば、それを読む。録音全体の最大値では選ばない。片方の出力だけ
    段がそろわない基板があり（YM2414 の右）、最大値はそちらの方が大きいことがある。左右のそろった基板の差は 0.12 dB まで。
    """
    with wave.open(str(path), 'rb') as w:
        X, fs = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, w.getnchannels()) / 32768, w.getframerate()
    got = []
    for x in X.T:
        e = np.sqrt(np.convolve(x ** 2, np.ones(48) / 48, 'same'))
        e[:int(.1 * fs)] = 0                     # 録音の頭に、口を開いたときの雑音が入ることがある
        lo = e[int(.1 * fs):int(.3 * fs)].max()
        k = int(np.argmax(e > max(4 * lo, .25 * e[:int(3 * fs)].max())))
        tone = x[k + int(.02 * fs):k + int(.09 * fs)]
        got.append((tone.std() if len(tone) else 0, x.copy(), k))
    best = max(got, key=lambda g: g[0])
    _, x, k = best if best[0] > got[0][0] * 10 ** (.3 / 20) else got[0]
    js = Path(path).with_suffix('.json')
    late = [(t, d) for t, d in json.loads(js.read_text())['late']] if js.exists() else []
    return x, fs, k / fs - MARK, late


def on_time(late, a, b):
    return not any(a <= t <= b and d > LATE for t, d in late)


def about(path, x, fs, late):
    db = lambda v: 20 * np.log10(v + 1e-9)
    return (f'== {Path(path).name}：最大 {db(np.abs(x).max()):.1f} dBFS、床 {db(np.sqrt(2) * x[int(.1 * fs):int(.3 * fs)].std()):.1f} dBFS、'
            f'書き込みの遅れ 最大 {1000 * max((d for t, d in late), default=0):.1f} ms')


def fit(x, fs, t0, t1, f):
    """[t0, t1) を f と 3f の正弦波と直流で当てる。(大きさ dBFS × 2, 位相 × 2, 残差 dBFS)。位相は sin の、時刻 0 での値"""
    i, j = int(t0 * fs), int(t1 * fs)
    t, y = np.arange(i, j) / fs, x[i:j]
    A = np.stack([g(2 * np.pi * k * f * t) for k in (1, 3) for g in (np.sin, np.cos)] + [np.ones_like(t)], axis=1)
    c, *_ = np.linalg.lstsq(A, y, rcond=None)
    r = y - A @ c
    db = lambda v: 20 * np.log10(max(v, 1e-7))
    return [db(np.hypot(c[0], c[1])), db(np.hypot(c[2], c[3]))], [np.arctan2(c[1], c[0]), np.arctan2(c[3], c[2])], db(np.sqrt(2) * r.std())


def tune(C, x, fs, t0, s):
    """周波数はチップと録音機の時計の比で少しずれるので、区間 s の音から決める"""
    return C.f1 * (1 + min((fit(x, fs, t0 + s[2] + .05, t0 + s[5] - .02, C.f1 * (1 + p))[2], p) for p in np.arange(-6e-4, 6e-4, 1e-5))[1])


def relation(p):
    return math.degrees((p[1] - 3 * p[0] + np.pi) % (2 * np.pi) - np.pi)


def look(x, fs, t0, f, s):
    """2 音の区間は、止める前・止めている間・戻した後の fit。減衰する音は、同じ 3 つの大きさ"""
    name, kind, on, a, b, off, v = s
    if kind == 'two':
        return [fit(x, fs, t0 + p, t0 + q, f) for p, q in ((a - .15, a - .02), (a + .05, b - .02), (b + .05, off - .03))]
    return [fit(x, fs, t0 + on + p, t0 + on + q, f)[0][0] for p, q in ((.05, .19), (.25, .48), (.55, .73))]


def judge(C, path):
    ev, seg, end = build(C)
    x, fs, t0, late = read(path)
    f = tune(C, x, fs, t0, seg[1])
    print(about(path, x, fs, late) + f'、{f:.3f} Hz（計算 {C.f1:.3f}）')
    print('   書いた値  鳴り始めから ms | 止める前 f1 / 3f1 dB | 書いている間 f1 / 3f1 / 残り dB | 戻した後 f1 / 3f1 dB | 位相の関係 前 → 後（度）')
    for s in seg:
        name, kind, on, a, b, off, v = s
        W = look(x, fs, t0, f, s)
        mark = '' if on_time(late, on - .02, off + .01) else '  遅れ'
        if kind == 'two':
            print(f'   {C.test:02X}h = {v:02X}h  {1000 * (a - on):.0f}〜{1000 * (b - on):.0f} | {W[0][0][0]:6.1f} {W[0][0][1]:6.1f} | {W[1][0][0]:6.1f} {W[1][0][1]:6.1f} {W[1][2]:6.1f} |'
                  f' {W[2][0][0]:6.1f} {W[2][0][1]:6.1f} | {relation(W[0][1]):+7.1f} → {relation(W[2][1]):+7.1f}{mark}')
        else:
            print(f'   {C.test:02X}h = {v:02X}h  減衰する音 50〜190 ms {W[0]:6.1f}、250〜480 ms（書いている間）{W[1]:6.1f}、550〜730 ms {W[2]:6.1f} dB{mark}')


def tally(C, paths):
    stop, keep, dec, used, dropped, silent = [], [], {True: [], False: []}, 0, 0, 0
    for path in paths:
        x, fs, t0, late = read(path)
        if np.abs(x[int(.2 * fs):]).max() < .02:
            silent += 1
            continue
        seg = build(C)[1]
        if not on_time(late, MARK - .001, MARK + .001):
            continue
        good = [s for s in seg if on_time(late, s[2] - .02, s[5] + .01)]
        ref = [s for s in good if s[1] == 'two' and s[0] != 'stop']
        if not ref:
            continue
        f = tune(C, x, fs, t0, ref[0])
        used += len(good)
        dropped += len(seg) - len(good)
        for s in good:
            W = look(x, fs, t0, f, s)
            if s[1] == 'two':
                (stop if s[0] == 'stop' else keep).append((max(W[0][0]), max(W[1][0]), relation(W[0][1]), relation(W[2][1])))
            else:
                dec[s[0] == 'stop'].append(W[2] - W[0])
    wrap = lambda d: (d + 180) % 360 - 180
    print(f'録音 {len(paths)} 本（無音 {silent}）、使った区間 {used}、遅れで外した区間 {dropped}')
    if stop and keep:
        print(f'   止める {len(stop)} 回：止めている間の大きい方の成分 {min(r[1] for r in stop):.1f}〜{max(r[1] for r in stop):.1f} dBFS（止める前 {np.mean([r[0] for r in stop]):.1f}）')
        print(f'   位相の関係（度）：止める前 {" ".join(f"{r[2]:+.0f}" for r in stop)} → 後 {" ".join(f"{r[3]:+.1f}" for r in stop)}')
        print(f'   対照 {len(keep)} 回：大きさの変化 最大 {max(abs(r[1] - r[0]) for r in keep):.2f} dB、位相の関係の変化 最大 {max(abs(wrap(r[3] - r[2])) for r in keep):.2f} 度')
        print(f'   減衰の進み：止めた音 {" ".join(f"{v:.2f}" for v in dec[True])}、止めない音 {" ".join(f"{v:.2f}" for v in dec[False])} dB')


# ---- 鳴らして録る（dt2key.py と共通）

class Mga(opptest.Plugin):
    """fitom_hw.dll で、MSXGCA に挿したカートリッジのチップを開く"""

    def __init__(self, plugin_dir, port, cartridge, chip):
        self.dll = ctypes.CDLL(str(plugin_dir / 'fitom_hw.dll'))
        H = ctypes.c_void_p
        for name, args, res in (('Init', [ctypes.c_char_p], ctypes.c_int), ('Open', [ctypes.c_char_p, ctypes.POINTER(H)], ctypes.c_int),
                                ('GetClock', [H], ctypes.c_int), ('Write', [H, ctypes.c_uint16, ctypes.c_uint8], ctypes.c_int),
                                ('Close', [H], None), ('Shutdown', [], None)):
            f = getattr(self.dll, 'HWPlugin_' + name)
            f.argtypes, f.restype = args, res
        self.h = H()
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'mga.json'
            slot = {'slot': 0, 'cartridge': cartridge, 'chip': chip}
            p.write_text(json.dumps({'interfaces': [{'type': 'MSXGCA', 'port': port, 'slots': [slot]}]}), encoding='utf-8')
            self.check('Init', self.dll.HWPlugin_Init(str(p).encode('utf-8')))
        r = self.dll.HWPlugin_Open(json.dumps({'type': 'MSXGCA', 'port': port, 'slot': 0}).encode('utf-8'), ctypes.byref(self.h))
        if r != 0:
            self.dll.HWPlugin_Shutdown()
        self.check('Open', r)


def cmd_one(song, a):
    """1 回鳴らして録る。装置は開いたプロセスが終わるまで放されないので、take が 1 回ずつ別のプロセスで呼ぶ"""
    C = CHIPS[a.chip]
    ev, seg, end = song.build(C)
    mm, k32 = ctypes.windll.winmm, ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    late = []
    with tempfile.TemporaryDirectory() as tmp:
        module = C.re1 if (a.re1 or a.port.startswith('RE1:')) and hasattr(C, 're1') else C.module
        if module:
            pl = opptest.Plugin(Path(a.plugin_dir), a.port, {'slot': a.slot, 'module': module, **({'chip': C.alt} if hasattr(C, 'alt') else {})})
        else:
            pl = Mga(Path(a.plugin_dir), a.port, *C.mga)
        try:
            clock = pl.dll.HWPlugin_GetClock(pl.h)
            if clock != C.clock:
                sys.exit(f'装置のクロックが {clock}。見込みは {C.clock}')
            rec = subprocess.Popen(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', a.recorder, '-Device', a.device,
                                    '-OutDir', tmp, '-RecordOnly', str(math.ceil(end + 2))], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
            said = b''
            for line in rec.stdout:             # この行を出した直後に録り始める
                said += line
                if b'capture device ' in line:
                    break
            else:
                sys.exit('録音が始まらない：' + said.decode('mbcs', 'replace'))
            k32.SetPriorityClass(k32.GetCurrentProcess(), 0x80)
            mm.timeBeginPeriod(1)
            t0 = time.perf_counter() + 1.0
            try:
                for t, r, v in ev:
                    while (d := t0 + t - time.perf_counter()) > 0:
                        if d > .003:
                            time.sleep(d - .002)
                    pl.write(r, v)
                    late.append((t, time.perf_counter() - (t0 + t)))
            finally:
                mm.timeEndPeriod(1)
                for r, v in [(C.test, 0)] + C.key(0, False) + C.key(1, False):
                    pl.write(r, v)
            rec.stdout.read()
            if rec.wait() != 0:
                sys.exit('録音に失敗した')
        finally:
            pl.close()
        out = Path(a.dir) / f'{song.name}_{a.chip}_{a.take}'
        out.with_suffix('.wav').write_bytes((Path(tmp) / 'tones-mga.wav').read_bytes())
    out.with_suffix('.json').write_text(json.dumps({'late': late}), encoding='utf-8')
    song.judge(C, out.with_suffix('.wav'))


def cmd_take(song, a):
    out, repos = Path(a.dir), Path(a.repos)
    if a.re1 and not hasattr(CHIPS[a.chip], 're1'):
        sys.exit(f'--re1 は {a.chip} には無い')
    out.mkdir(parents=True, exist_ok=True)
    hwif = Path(a.plugin_repo) if a.plugin_repo else repos / 'FitomHwIF'
    plugin_dir = Path(a.plugin_dir) if a.plugin_dir else hwif / 'build' / 'Release'
    rec = repos / RECORDER[0] / RECORDER[1]
    if not a.allow_stale:
        stale = check_fresh(plugin_dir / 'fitom_hw.dll', hwif, INPUTS['fitom_hw.dll'])
        if stale:
            sys.exit(stale + '（--allow-stale で通す）')
        for f in CATALOGS:
            if (plugin_dir / f).read_bytes() != (hwif / f).read_bytes():
                sys.exit(f'{plugin_dir / f} が {hwif.name} の {f} と違う（--allow-stale で通す）')
    record = [provenance('fitom_hw.dll', plugin_dir / 'fitom_hw.dll', hwif, INPUTS['fitom_hw.dll']),
              provenance(rec.name, rec, repos / RECORDER[0], [RECORDER[1]])]
    (out / 'binaries.txt').write_text('\n'.join(record) + '\n', encoding='utf-8', newline='\n')
    print('\n'.join(record), flush=True)
    n = 0
    for _ in range(a.takes):
        n += 1
        while (out / f'{song.name}_{a.chip}_{n}.wav').exists():
            n += 1
        r = subprocess.run([sys.executable, song.file, 'one', a.chip, str(out), '--take', str(n), '--port', a.port, '--device', a.device,
                            '--slot', str(a.slot), '--plugin-dir', str(plugin_dir), '--recorder', str(rec)] + ['--re1'] * a.re1).returncode
        if r != 0:
            sys.exit(f'{n} 回目が録れない（{r}）')


def cmd_plan(song, a):
    ev, seg, end = song.build(CHIPS[a.chip])
    for t, r, v in ev:
        print(f'{t:8.4f}  {r:03X}h {v:02X}h')
    print(f'{len(ev)} 件、{end:.1f} 秒')


def cmd_model(song, a):
    C, out = CHIPS[a.chip], Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    ev = song.build(C)[0]
    for n in range(1, a.takes + 1) if a.takes else ('model',):
        plan, raw = out / f'{song.name}_{a.chip}_{n}.txt', out / f'{song.name}_{a.chip}_{n}.f32'
        rng = np.random.default_rng([n, list(CHIPS).index(a.chip)] if a.takes else 1)
        back, last, rows = rng.uniform(0, .4) if a.takes else 0, 0, []
        for t, r, v in ev:
            # 実機では、LFO とノイズは曲の頭と揃わず、書き込みは 1 ms ほど揺れる
            last = max(last, t + back + (rng.exponential(4e-4) if a.takes else 0))
            rows.append(f'{last:.6f} {r:x} {v:x}\n')
        plan.write_text(''.join(rows))
        subprocess.run([str(Path(a.ymfmsim).resolve()), a.chip, str(plan), str(raw)], check=True)
        x = np.fromfile(raw, '<f4').astype(float) * song.model_gain
        raw.unlink(), plan.unlink()
        path = out / f'{song.name}_{a.chip}_{n}.wav'
        save(path, np.clip(x + rng.normal(0, 1e-3, len(x)), -1, 1))
        if not a.takes:
            song.judge(C, path)


def cmd_synth(song, a):
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    for how in ('reset', 'freeze', 'none'):
        p = out / f'{song.name}_{a.chip}_{how}.wav'
        save(p, synth(CHIPS[a.chip], how))
        song.judge(CHIPS[a.chip], p)


def cmd_show(song, a):
    for p in a.wav:
        song.judge(CHIPS[a.chip], p)


def cmd_compare(song, a):
    song.compare(Path(a.dir))


def cmd_tally(song, a):
    song.tally(CHIPS[a.chip], sorted(p for p in Path(a.dir).glob(f'{song.name}_{a.chip}_*.wav') if p.stem.rsplit('_', 1)[1].isdigit()))


def main(song, chips):
    """song は、name・file・model_gain と、build・judge・tally を持つもの"""
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('plan', 'model', 'show', 'tally', 'take', 'one') + (('synth',) if song.name == 'pg' else ()):   # one は take が呼ぶ
        p = sub.add_parser(name)
        p.add_argument('chip', choices=chips)
        if name == 'model':
            p.add_argument('ymfmsim')
            p.add_argument('--takes', type=int, default=0)
        if name == 'show':
            p.add_argument('wav', nargs='+')
        elif name != 'plan':
            p.add_argument('dir')
        if name in ('take', 'one'):
            p.add_argument('--port', required=True, help='COMn か、「RE1:デスクリプション」（RE1 のマザー）')
            p.add_argument('--device', required=True, help='録音の取り込み口（番号か、名前の一部）')
            p.add_argument('--slot', type=int, default=0, choices=range(16), metavar='N', help='SPFM Light の台は 0 か 1、RE1 のマザーは 0〜15（CN3 が 0）')
            p.add_argument('--plugin-dir')
            p.add_argument('--re1', action='store_true', help='opll を、MGA の MSE ではなく SPFM Light の台の RE1-YM2413 で鳴らす')
        if name == 'take':
            p.add_argument('--takes', type=int, default=3)
            p.add_argument('--repos', default=str(HERE.parents[2]))
            p.add_argument('--plugin-repo')
            p.add_argument('--allow-stale', action='store_true')
        if name == 'one':
            p.add_argument('--take', type=int)
            p.add_argument('--recorder')
    if hasattr(song, 'compare'):
        sub.add_parser('compare').add_argument('dir')
    a = ap.parse_args()
    globals()['cmd_' + a.cmd](song, a)


class Song:
    name, file, model_gain = 'pg', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    main(Song, list(CHIPS))
