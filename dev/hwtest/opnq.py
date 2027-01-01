"""OPN 系（YM2203・YM2608・YM2612・YM3438・YMF276）の、エミュレータどうしで答えが分かれる所を、1 本の曲にまとめて実機で測る。

    py opnq.py plan CHIP                         書き込みの列
    py opnq.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                 実機で鳴らして録る（pgstop.py と同じ）。走らせる前に利用者に一声かける
    py opnq.py sim CHIP DIR OPNSIM               模型に同じ書き込みを流し、DIR に sim_opnq_<CHIP>_<模型>.wav を置く
                                                 （OPNSIM は pgref/opnsim.cpp を組んだ exe）
    py opnq.py tally CHIP DIR                    DIR の録音と模型の、区間ごとの値を並べる
    py opnq.py show CHIP WAV ...                 録音 1 本ずつの、区間ごとの値

CHIP は opn（YM2203）、opna（YM2608）、opn2（YM2612）、opn2c（YM3438）、opn2l（YMF276）。N と S の番号は、fmgen-fix の doc/plan.md の項目。

音程は F-Number 1024 を基にする。1 周がちょうど 128 標本（YM2203 は 256 標本）なので、DAC の丸めの誤差も同じ周期で繰り返し、
倍音として測れる。YM2203 は 8 MHz のオシレータで、ほかのチップの 2 倍の速さで動く。オクターブを 1 つ下げて高さを揃えてある。

SSG と FM の大きさの比は測らない。モジュールの回路で決まるため。SSG の値は、音量 15 を 0 dB とする。
"""
import sys
from pathlib import Path
import numpy as np
import opmq as O
import pgstop as P
from opmq import MARK, Rec, band, db, peak, smooth, tone_db

ALL = ('S1', 'S2', 'S3', 'S4')
OFF = {'S1': 0, 'S2': 8, 'S3': 4, 'S4': 12}
FN = 1024
F0 = 8192 * (8000000 / 144) / 2 ** 20       # FN、BLOCK、MUL 1 の高さ


class OPNA:
    clock, test, module = 8000000, 0x21, 'RE1-YM2608'
    fs, block, channels = clock / 144, 4, 6
    stereo = lfo = ssg = mixed = True        # mixed は、チャンネルをデジタルで足して出す

    @staticmethod
    def key(i, on):
        return [(0x28, (0xF0 if on else 0) | (0, 1)[i])]


class OPN(OPNA):
    module = 'RE1-YM2203'
    fs, block, channels = OPNA.clock / 72, 3, 3
    stereo = lfo = mixed = False


class OPN2(OPNA):
    module, ssg, mixed = 'RE1-YM2612/3438', False, False


class OPN2C(OPN2):
    alt = 'OPN2C'


class OPN2L(OPN2):
    module, alt, mixed = 'RE1-YMF288M+', 'OPN2L', True      # 変換基板で載せる


CHIPS = {'opn': OPN, 'opna': OPNA, 'opn2': OPN2, 'opn2c': OPN2C, 'opn2l': OPN2L}
P.CHIPS = CHIPS
O.MODELS.update({k: ('nuked', 'ymfm', 'fmgen') for k in CHIPS})
O.MODELS['opn2l'] += ('opnb',)


class Song(O.Song):
    def __init__(self, C):
        self.C, self.ev, self.seg, self.t = C, [], [], .02

    @staticmethod
    def ch(c):
        return c // 3 * 0x100 + c % 3

    def op(self, c, op, mul=1, tl=0x7F, ar=31, ks=0, dr=0, am=0, sr=0, sl=0, rr=15, ssg=0):
        r = self.ch(c) + OFF[op]
        self.w((0x30 + r, mul), (0x40 + r, tl), (0x50 + r, ks << 6 | ar), (0x60 + r, am << 7 | dr), (0x70 + r, sr), (0x80 + r, sl << 4 | rr), (0x90 + r, ssg))

    def key(self, c, on, ops=('S4',)):
        self.w((0x28, (sum(16 << ALL.index(o) for o in ops) if on else 0) | c // 3 * 4 | c % 3))

    def con(self, c, alg, fb=0):
        self.w((0xB0 + self.ch(c), fb << 3 | alg))

    def pitch(self, c, up=0, fn=FN):
        b = self.C.block + up
        self.w((0xA4 + self.ch(c), b << 3 | fn >> 8), (0xA0 + self.ch(c), fn & 255))

    def play(self, name, kind, hold, rest=.03, c=0, ops=('S4',), **k):
        self.key(c, True, ops)
        a = self.t
        self.wait(hold)
        self.key(c, False)
        self.wait(rest)
        self.add(name, kind, on=a, off=a + hold, **k)


def build(C):
    s = Song(C)
    s.w((0x2D, 0), (0x27, 0), (C.test, 0))
    if C.ssg:
        s.w((0x07, 0x3F), *[(r, 0) for r in (8, 9, 10)])
    if C.lfo:
        s.w((0x29, 0x80), (0x22, 0), (0x2B, 0))
    for c in range(C.channels):
        r = s.ch(c)
        for o in OFF.values():
            s.w((0x40 + r + o, 0x7F), (0x80 + r + o, 0x0F))
        s.w((0xB0 + r, 7), (0xB4 + r, 0xC0))
        s.pitch(c)
    s.op(0, 'S4', mul=8, tl=0x18)
    assert s.t < MARK - .02, s.t
    s.at(MARK); s.key(0, True)
    s.at(MARK + .1); s.key(0, False)
    s.at(MARK + .25)

    # ---- N4 鍵。2 つのオペレータの和の大きさから、鳴り始めの標本の差を読む。1 標本がどのチップでも 42 度になる高さ
    who = [(o,) for o in ALL] + [('S1', 'S4'), ('S2', 'S4'), ('S3', 'S4'), ('S1', 'S3')]
    up = C.block == 3
    s.pitch(0, up)
    for w in who:
        for o in ALL:
            s.op(0, o, mul=15, tl=0x10 if o in w else 0x7F)
        for i in range(6):
            s.play(f"N4 鍵 {'+'.join(w)}", 'pair', .045 + .00137 * i, .015 + .0007 * i, ops=w, who=w, grp='鍵')
    for o in ALL:
        s.op(0, o)
    s.pitch(0)
    # CSM の鍵。タイマー A は 1024 標本。CH3 の 4 つに同時に入る
    s.pitch(2, up)
    for r in (0, 1, 2):
        s.w((0xAC + r, (C.block + up) << 3 | FN >> 8), (0xA8 + r, FN & 255))
    for w in who:
        for o in ALL:
            s.op(2, o, mul=15, tl=0x10 if o in w else 0x7F, rr=1)
        s.w((0x24, 0), (0x25, 0), (0x27, 0x95))
        a = s.t
        s.wait(.3)
        s.w((0x27, 0x30))
        s.add(f"N4 CSM {'+'.join(w)}", 'pair', on=a + .05, off=a + .3, who=w, grp='CSM')
        for o in ALL:
            s.op(2, o)
        s.wait(.02)
    s.pitch(2)
    # ---- N3 CSM の間、CH3 の TL が効くか。鍵はレジスタで入れる
    s.op(2, 'S4', mul=8, tl=0x20)
    for mode in (0, 0x80, 0x40):
        for r in (0, 1, 2):
            s.w((0xAC + r, C.block << 3 | FN >> 8), (0xA8 + r, FN & 255))
        s.w((0x27, mode))
        s.play(f'N3 27h = {mode:02X} の TL 20h', 'level', .1, c=2, ref='N3 27h = 00 の TL 20h')
    s.w((0x27, 0))
    s.op(2, 'S4')
    # ---- N13 A4h〜A6h の使い回し。CH2 の上位を書いた後に、CH1 の下位だけを書く
    s.op(0, 'S4', mul=8, tl=0x10)
    s.w((0xA4, C.block << 3 | FN >> 8), (0xA5, (C.block - 1) << 3 | FN >> 8), (0xA0, FN & 255))
    s.play('N13 CH2 の上位の後に CH1 の下位', 'pitch', .12)
    s.pitch(0)

    # ---- M12 変調した音の倍音
    for alg, fb in ((0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (1, 4), (5, 6)):
        s.con(0, alg, fb); s.pitch(0, -1)
        car = alg >= 4
        s.op(0, 'S1', mul=7, tl=0x1C)
        s.op(0, 'S3', mul=11 if alg < 5 else 2, tl=0x1C if alg < 5 else 0x14)
        s.op(0, 'S2', mul=3 if car else 5, tl=0x14 if car else 0x1C)
        s.op(0, 'S4', mul=1, tl=0x0C)
        s.play(f'M12 ALG {alg} FB {fb}', 'harmonics', .3, ops=ALL, f=F0 / 2, n=45, floor=40)
    s.con(0, 7); s.pitch(0)
    for o in ALL:
        s.op(0, o)

    # ---- M7 遅い減衰。違う高さで、鳴らせるだけ同時に鳴らす。速さ = DR * 2 + キーコードの上の桁
    slow = [(2, 1, 1, 8), (3, 1, 2, 5), (4, 2, 1, 12), (5, 2, 2, 7), (6, 3, 1, 15), (7, 3, 2, 9)]
    for k in range(0, 6, C.channels):
        part = slow[k:k + C.channels]
        for c, (rate, dr, block, mul) in enumerate(part):
            s.pitch(c, block - C.block)
            s.op(c, 'S4', mul=mul, tl=0x18, dr=dr, sr=dr, sl=15)
        a = s.t
        for c in range(len(part)):
            s.key(c, True)
        s.wait(5 if C.channels == 3 else 9)
        for c, (rate, dr, block, mul) in enumerate(part):
            s.add(f'M7 遅い減衰 速さ {rate}', 'slow', on=a + .1, off=s.t - .05, f=1024 * 2 ** (block - 1) * mul * C.fs / 2 ** 20)
        for c in range(len(part)):
            s.key(c, False)
        s.wait(.05)
    for c in range(C.channels):
        s.op(c, 'S4'); s.pitch(c)
    # ---- M6 速い減衰
    for rate in (48, 52, 56, 57, 58, 59, 60, 62):
        ksr = (C.block << 2 | 2) >> 3
        # 奇数の速さは、KS を上げてキーコードの下の桁まで使う
        ks, more = next((ks, v) for ks in (0, 1, 2, 3) for v in [(C.block << 2 | 2) >> (3 - ks)] if (rate - v) % 2 == 0)
        d = (rate - more) // 2
        s.op(0, 'S4', mul=8, tl=0x10, ks=ks, dr=d, sr=d, sl=15)
        for _ in range(3):
            s.play(f'M6 減衰 速さ {rate}', 'fastdecay', .045, .02)
    # ---- M27 減衰の途中で SL を書き換える
    for sl, label in ((2, '通り過ぎた所'), (9, 'まだ先')):
        s.op(0, 'S4', mul=8, tl=0x08, dr=12 - (C.block == 3), sl=15)
        s.key(0, True); a = s.t
        s.wait(.65); b = s.t
        s.w((0x8C, sl << 4 | 15))
        s.wait(.9)
        s.add(f'M27 SL を{label}に書き換え', 'sl', on=a, mid=b, off=s.t)
        s.key(0, False); s.wait(.03)

    # ---- N1・N2 SSG-EG。AR が最大でない形は、時計の位相で変わるので、何回も鳴らす
    for mode in range(8, 16):
        for ar, times in ((31, 1), (22, 3)):
            s.op(0, 'S4', mul=8, tl=0x08, ar=ar, dr=14, sr=10, sl=4, rr=9, ssg=mode)
            for _ in range(times):
                s.play(f'N2 SSG-EG {mode:X} AR {ar}', 'curve', .22, .05, off_=.05)
    # ---- #50 鳴っている途中の書き換え。上下の反転が裏返るか
    for a0, b0 in ((8, 12), (13, 9), (10, 14)):
        s.op(0, 'S4', mul=8, tl=0x08, dr=12, sr=12, sl=15, ssg=a0)
        s.key(0, True); a = s.t
        s.wait(.1)
        s.w((0x9C, b0))
        s.wait(.15)
        s.key(0, False); s.wait(.03)
        s.add(f'N2 SSG-EG {a0:X} から {b0:X} に書き換え', 'curve', on=a, off=a + .25, off_=0)
    s.op(0, 'S4')

    if C.lfo:
        lfo(s)
    if C.ssg:
        ssg(s)
    if C.mixed:
        mixed(s)
    if C is not OPNA:
        dac(s)
    s.w((C.test, 0))
    s.ev.sort(key=lambda e: e[0])
    return s.ev, s.seg, s.t + .2


def lfo(s):
    # ---- N6 速さ。AM の周期で測る。LFO を切って入れると、頭から始まる
    s.op(0, 'S4', mul=8, tl=0x08, am=1)
    s.w((0xB4, 0xF0))
    for freq, hold in ((0, 3.0), (3, 1.5), (5, 1.0), (6, .5), (7, .5)):
        s.w((0x22, 0), (0x22, 8 | freq))
        s.play(f'N6 LFO の速さ {freq}', 'lfospeed', hold, hz=s.C.fs / 128 / (108, 77, 71, 67, 62, 44, 8, 5)[freq])
    # ---- N6 AM と PM の形
    s.w((0x22, 0), (0x22, 8))
    s.play('N6 AM の形', 'track', .55, what='am')
    s.op(0, 'S4', mul=8, tl=0x08)
    for pms in (7, 5, 2):
        s.w((0xB4, 0xC0 | pms), (0x22, 0), (0x22, 8))
        s.play(f'N6 PM の形 PMS {pms}', 'track', .55, what='pm')
    # ---- N7 LFO を切っている間の AM
    for am in (0, 1):
        s.op(0, 'S4', mul=8, tl=0x08, am=am)
        s.w((0x22, 0), (0xB4, 0xF0))
        s.play(f'N7 LFO を切って AMON {am}', 'level', .1, ref='N7 LFO を切って AMON 0')
    s.w((0xB4, 0xC0))
    s.op(0, 'S4')


def stack(s, chans, tl, name, **k):
    """chans の 4 つずつを、位相を揃えて重ねる"""
    for c in chans:
        s.pitch(c, -1)
        for o in ALL:
            s.w((0x40 + s.ch(c) + OFF[o], tl))
    s.w((s.C.test, 8))
    for c in chans:
        s.key(c, True, ALL)
    s.w((s.C.test, 0))
    a = s.t
    s.wait(.25)
    s.add(name, 'harmonics', on=a, off=a + .25, f=F0 / 2, n=30, floor=50, **k)
    return a


def release(s, chans):
    for c in chans:
        s.key(c, False)
    s.wait(.03)


def mixed(s):
    # ---- N8 24 個の和の頭打ち
    chans = range(6)
    for c in chans:
        for o in ALL:
            s.op(c, o, mul=1)
    for tl in (0x18, 0x14, 0x10, 0x0E, 0x0C, 0x08, 0x00):
        stack(s, chans, tl, f'N8 24 個を重ねる TL {tl:02X}')
        release(s, chans)
    # ---- リズムとの和。FM だけでは頭打ちにならない大きさに、リズムを全部足す。奇数倍音が増えれば、同じ所で頭打ちになる
    if s.C is OPNA:
        s.w((0x11, 0x3F), *[(0x18 + i, 0xDF) for i in range(6)])
    for name, hit in (('FM だけ', 0), ('FM とリズム', 0x3F)) if s.C is OPNA else ():
        for c in chans:
            s.pitch(c, -1)
            for o in ALL:
                s.w((0x40 + s.ch(c) + OFF[o], 0x0F))
        s.w((s.C.test, 8))
        for c in chans:
            s.key(c, True, ALL)
        s.w((s.C.test, 0), (0x10, hit))
        a = s.t
        s.wait(.12)
        release(s, chans)
        s.w((0x10, 0x80 | 0x3F))
        s.wait(.1)
        s.add(f'頭打ち {name}', 'odd', on=a, off=a + .12, f=F0 / 2)
    for c in chans:
        for o in ALL:
            s.op(c, o)
        s.pitch(c)
    # ---- N8 左右のずれ。6.5 kHz の正弦波の、左と右の位相の差
    for c in (0, 5):
        for o in ALL:
            s.op(c, o, mul=15, tl=0x0C)
            s.play(f'N8 左右の位相 ch{c + 1} {o}', 'lr', .08, .02, c=c, ops=(o,))
            s.op(c, o)


def dac(s):
    # ---- N8 DAC の丸めと段差。1 周が標本の整数倍の正弦波の、倍音の列
    for o in ALL:
        s.op(0, o, mul=1)
    for n, tl in ((4, 0), (1, 0), (1, 8), (1, 16), (1, 24), (1, 32), (1, 40)):
        for o in ALL:
            s.w((0x40 + OFF[o], tl if ALL.index(o) >= 4 - n else 0x7F))
        s.w((s.C.test, 8)); s.key(0, True, ALL); s.w((s.C.test, 0))
        a = s.t
        s.wait(.5)
        s.key(0, False); s.wait(.03)
        # 2 倍音と 3 倍音は、録音の側の歪みが重なるので外す
        s.add(f'N8 DAC {n} 個 TL {tl:02X}', 'harmonics', on=a, off=a + .5, f=F0, n=40, floor=90 - .75 * tl, skip=(1, 2))
    if s.C.stereo:
        # 出さない側に、段差の分だけが漏れるか
        for pan, label in ((0x80, '左だけ'), (0x40, '右だけ')):
            s.w((0xB4, pan), (0x40 + OFF['S4'], 0))
            s.play(f'N8 {label}に出したときの、もう片方', 'mute', .2, side=int(pan == 0x80), f=F0)
        s.w((0xB4, 0xC0))
    for o in ALL:
        s.op(0, o)


def ssg(s):
    half = s.C.channels == 3        # YM2203 は 2 倍の速さ
    tp = 125 * (2 if half else 1)   # 1 kHz
    s.w((0x00, tp & 255), (0x01, tp >> 8), (0x07, 0x3E))
    # ---- S4 固定音量の 16 段
    for v in range(15, 0, -1):
        s.w((0x08, v))
        a = s.t
        s.wait(.08)
        s.add(f'S4 音量 {v}', 'ssglevel', on=a, off=a + .08, v=v)
    # ---- S7 エンベロープの 32 段。1 段 30 ms
    ep = 7500 * (2 if half else 1)
    s.w((0x0B, ep & 255), (0x0C, ep >> 8), (0x08, 0x10), (0x0D, 0))
    a = s.t
    s.wait(.96)
    s.add('S7 エンベロープの 32 段', 'stairs', on=a, off=a + .96, step=.03)
    # ---- S8 エンベロープの周期 0。三角波を音として聞く
    s.w((0x07, 0x3F), (0x0C, 0))
    for p in (0, 1, 2):
        s.w((0x0B, p), (0x0D, 0x0A))
        a = s.t
        s.wait(.1)
        s.add(f'S8 エンベロープの周期 {p}', 'pitch', on=a, off=a + .1)
    s.w((0x08, 0), (0x07, 0x3F))
    s.wait(.03)


# ------------------------------------------------------------------ 測る
def harmonics(x, fs, f, n):
    return [tone_db(x, fs, f * (i + 1)) if f * (i + 1) < min(fs / 2, 21000) else -200. for i in range(n)]


def measure(r, s):
    k, fs, a, b = s['kind'], r.fs, s['on'], s['off']
    if k == 'pair':
        return {c: float(np.median(np.abs(band(r.cut(a + .006, b - .006, i), fs, 5000, 15500))[40:-40])) for i, c in enumerate('LR')}
    if k == 'level':
        return {'dB': tone_db(r.cut(a + .02, b - .01), fs, 8 * F0 * r.scale)}
    if k == 'harmonics':
        return {'倍音': harmonics(r.cut(a + .04, b - .02), fs, s['f'] * r.scale, s['n'])}
    if k == 'odd':
        h = harmonics(r.cut(a + .02, b - .01), fs, s['f'] * r.scale, 7)
        return {f'{i} 倍音 dB': h[i - 1] - h[0] for i in (3, 5, 7)}
    if k == 'mute':
        x = [tone_db(r.cut(a + .02, b - .01, c), fs, s['f'] * r.scale) for c in (0, 1)]
        return {'dB': x[s['side']] - x[1 - s['side']]}
    if k == 'curve':
        b += s['off_']
        e = db(np.sqrt(smooth(np.abs(band(r.cut(a - .01, b), fs, 2000, 5000)) ** 2, fs, 1e-3)))
        e = e[(np.arange(0, b - a + .005, 1e-4) * fs).astype(int)]
        return {'曲線': list(np.maximum(e - e.max(), -45))}
    if k == 'track':
        z = band(r.cut(a - .005, b), fs, 1500, 5500)
        y = np.abs(z) if s['what'] == 'am' else np.r_[np.angle(z[1:] * np.conj(z[:-1])), 0]
        y = smooth(20 * np.log10(y + 1e-6) if s['what'] == 'am' else 1200 * np.log2(np.maximum(y, 1e-3) * fs / 2 / np.pi / (8 * F0 * r.scale)), fs, 2e-3)
        y = y[(np.arange(.015, b - a - .005, 1e-3) * fs).astype(int)]
        return {'曲線': list(y - y.mean() if s['what'] == 'am' else y)}
    if k == 'lfospeed':
        y = smooth(db(np.abs(band(r.cut(a + .02, b - .01), fs, 1500, 5500))), fs, 1e-3)
        y = y - y.mean()
        return {'Hz': peak(y, fs, .7 * s['hz'], 1.4 * s['hz']) / r.scale}
    if k == 'ssglevel':
        return {'dB': tone_db(r.cut(a + .01, b - .005), fs, 1000 * r.scale)}
    if k == 'stairs':
        return {'32 段': [tone_db(r.cut(a + (i + .25) * s['step'] / r.scale, a + (i + .9) * s['step'] / r.scale), fs, 1000 * r.scale) for i in range(32)]}
    return O.measure(r, s)


def distance(a, b, lag):
    """2 つの曲線の差（rms）。時刻のずれを lag 点まで除き、急な変わり目で跳ぶ点（大きい方の 1 割）は外す"""
    a, b = np.array(a), np.array(b)
    n = min(len(a), len(b))
    diff = lambda k: np.sort(np.abs(a[max(k, 0):n + min(k, 0)] - b[max(-k, 0):n + min(-k, 0)]))
    return min(float(np.sqrt(np.mean(d[:int(.9 * len(d))] ** 2))) for d in map(diff, range(-lag, lag + 1)))


def recordings(C, paths):
    return O.recordings('opnq', C, paths, 8 * F0)


def tally(C, paths):
    seg = build(C)[1]
    chip, recs, sims = recordings(C, paths)
    print(f"{chip}: 録音 {len(recs)} 本、模型 {' '.join(sims)}")
    src = {'実機': recs, **{m: [r] for m, r in sims.items()}}
    got = {n: {} for n in src}
    for n, rs in src.items():
        for r in rs:
            for s in seg:
                if r.ok(s['on'] - .03, s['off'] + .005):
                    got[n].setdefault(s['name'], []).append(measure(r, s))
    deg = 360 * 15 * F0 * (2 if C.block == 3 else 1) / C.fs
    for s in {s['name']: s for s in seg}.values():
        name, kind, line = s['name'], s['kind'], []
        real = got['実機'].get(name)
        for n in src:
            v = got[n].get(name)
            if not v:
                line.append(f'{n} 無し'); continue
            if kind == 'pair':
                if len(s['who']) == 1:
                    continue
                t = []
                for c in 'LR' if C.stereo else 'L':
                    one = np.mean([np.mean([x[c] for x in got[n][f"N4 {s['grp']} {o}"]]) for o in s['who']])
                    a = 2 * np.degrees(np.arccos(np.clip(np.array([x[c] for x in v]) / one / 2, -1, 1))) / deg
                    t.append(f'{np.median(a):.2f} ({a.min():.2f}〜{a.max():.2f})')
                line.append(f"{n} {' / '.join(t)} 標本")
            elif kind == 'harmonics':
                h = np.mean([x['倍音'] for x in v], axis=0)
                if n == '実機':
                    base = h
                    line.append(f'基音 {h[0]:.1f} dB' + (f"、揺れ {np.mean(np.std([x['倍音'] for x in v], axis=0)[h > h.max() - s['floor']]):.2f}" if len(v) > 1 else ''))
                elif real:
                    use = (base > base.max() - s['floor']) | (h > h.max() - s['floor'])
                    use[list(s.get('skip', ()))] = False
                    cut = lambda v: np.maximum(v - v.max(), -s['floor'] - 5)
                    line.append(f'{n} との差 {O.harmonic_rms(cut(base), cut(h), use):.2f} dB（{use.sum()} 本）')
            elif kind in ('curve', 'track'):
                if n != '実機' and real:
                    d = [min(distance(x['曲線'], y['曲線'], 40 if kind == 'curve' else 8) for y in v) for x in real]
                    line.append(f"{n} との差 {np.median(d):.2f} ({min(d):.2f}〜{max(d):.2f}) {'セント' if s.get('what') == 'pm' else 'dB'}")
            elif kind in ('level', 'ssglevel'):
                ref = np.median([x['dB'] for x in got[n][s.get('ref', 'S4 音量 15')]])
                line.append(f"{n} {np.median([x['dB'] for x in v]) - ref:+.2f} dB")
            elif kind == 'stairs':
                h = np.median([x['32 段'] for x in v], axis=0)
                line.append(f'\n      {n:6}' + ' '.join(f'{x - h[0]:6.2f}' for x in h[:30]))
            else:
                line.append(f'{n} ' + ' '.join(f'{k} {np.nanmedian([x[k] for x in v]):.3f}' for k in v[0]))
        if line:
            print(f'  {name}：' + '  | '.join(line))


def judge(C, path):
    r = Rec(path, 8 * F0)
    print(P.about(path, r.m, r.fs, r.late))
    for s in build(C)[1]:
        v = measure(r, s)
        print(f"  {s['name']}：" + '  '.join(f"{k} {' '.join(f'{x:.1f}' for x in y[:12]) if isinstance(y, list) else f'{y:.4f}'}" for k, y in v.items())
              + ('' if r.ok(s['on'] - .03, s['off'] + .005) else '  遅れ'))


class Tune:
    name, file, model_gain = 'opnq', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    O.main(Tune, list(CHIPS))
