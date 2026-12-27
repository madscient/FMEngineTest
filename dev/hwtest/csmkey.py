"""CSM（タイマー A のあふれで自動的にキーオンする）の働きを、FM のチップごとに実機で測る。

    py csmkey.py plan CHIP                         書き込みの列を出す
    py csmkey.py model CHIP YMFMSIM DIR            ymfm に同じ書き込みを流し、判定に通す（YMFMSIM は pgref/ymfmsim.cpp を組んだ exe）
    py csmkey.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける
    py csmkey.py show CHIP WAV ...                 録音 1 本ずつの、区間ごとの測定値
    py csmkey.py tally CHIP DIR                    DIR の録音をまとめ、書き込みの遅れなかった区間だけで数える

正弦波を、アタックが最大の速さで、すぐ消える設定にしておき、タイマーを始動した後は何も書かずに待つ。CSM が働けば、あふれのたびに
短く鳴る。働かなければ無音のまま。CSM のビットを立てない区間は対照で、どのチップでも無音になる。ところどころの、レジスタの
キーオンの区間が鳴ることで、鳴らす設定と録音の経路が生きていることを見る。

CSM のあるチップでは、ほかに 4 つが分かる。
  最初の音の時刻：始動の書き込みと同時（0 ms）なら、始動でもキーオンする。1 周期の後なら、あふれだけでキーオンする
  「動いているタイマーに」の区間：最初の音が 0 ms なら、CSM のビットを立てるだけでもキーオンする。次のあふれ（1 周期から 5 ms を
    引いた時刻）なら、しない
  周期が 1〜4 標本の区間：キーオンが周期より短ければ、鳴り直すたびに位相が 0 に戻って音にならない。周期と同じ長さなら、つながって
    鳴り続ける
  リリースの遅い（RR 3）、周期 40 標本の区間：アタックが最大の速さでなくても、キーオンの標本でアタックが進むなら、鳴って大きく
    なっていく。進まないなら無音。OPM の AR 30 は、音程による加算で最大の速さになるので、見分けには使えない

鳴らす部分は pgstop.py と共通。
"""
import sys
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

HOLD = .4
PRE = 5e-3              # 「動いているタイマーに」の区間で、タイマーを先に始動しておく時間
ON = None               # 始動の書き込みの代わりに置くと、レジスタのキーオンの区間になる


def label(regs):
    return '、'.join(f'{r:02X}h = {v:02X}h' for r, v in regs)


class Opm:
    """SEG は (名前, 始動の書き込み, 周期（タイマーの刻み）, AR, RR, 20h に足すビット, 先に書くもの)。CSM は全チャンネルに効く"""
    stop, tick = [(0x14, 0x30)], 64
    SEG = [
        ('08h', ON, 559, 31, 12, 0),
        ('CSM', [(0x14, 0x81)], 559, 31, 12, 0), ('対照', [(0x14, 0x01)], 559, 31, 12, 0),
        ('CSM、割り込みも許す', [(0x14, 0x85)], 559, 31, 12, 0), ('対照、割り込みも許す', [(0x14, 0x05)], 559, 31, 12, 0),
        ('CSM、両方のタイマー', [(0x14, 0x8F)], 559, 31, 12, 0), ('CSM、b6-b4 も 1', [(0x14, 0xF1)], 559, 31, 12, 0),
        ('CSM、20h の b6', [(0x14, 0x81)], 559, 31, 12, 0x40),
        ('CSM、毎標本', [(0x14, 0x81)], 1, 31, 12, 0), ('対照、毎標本', [(0x14, 0x01)], 1, 31, 12, 0),
        ('CSM、最長の周期', [(0x14, 0x81)], 1024, 31, 12, 0),
        ('CSM、AR 24', [(0x14, 0x81)], 559, 24, 12, 0),
        ('08h', ON, 559, 31, 12, 0),
        ('CSM、RR 3', [(0x14, 0x81)], 40, 31, 3, 0),
        ('CSM、AR 30・RR 3', [(0x14, 0x81)], 40, 30, 3, 0), ('CSM、AR 28・RR 3', [(0x14, 0x81)], 40, 28, 3, 0),
        ('CSM、AR 24・RR 3', [(0x14, 0x81)], 40, 24, 3, 0), ('対照、AR 24・RR 3', [(0x14, 0x01)], 40, 24, 3, 0),
        ('08h、AR 24', ON, 40, 24, 3, 0),
        ('CSM、周期 2 標本', [(0x14, 0x81)], 2, 31, 12, 0), ('CSM、周期 3 標本', [(0x14, 0x81)], 3, 31, 12, 0),
        ('CSM、周期 4 標本', [(0x14, 0x81)], 4, 31, 12, 0),
        ('08h', ON, 559, 31, 12, 0),
        ('動いているタイマーに CSM', [(0x14, 0x81)], 1024, 31, 12, 0, [(0x14, 0x01)]),
    ]

    @staticmethod
    def init(C):
        return C.init() + [(0x60 + c + o, 0x7F) for c in range(1, 7) for o in (0, 8, 16, 24)]

    @staticmethod
    def prep(C, n, ar, rr, extra):
        ta = 1024 - n
        return ([(0x10, ta >> 2), (0x11, ta & 3), (0x12, 0xF0)] + [x for c in C.CH for x in ((0x98 + c, ar), (0xF8 + c, rr))]
                + [(0x20 + c, C.PAN | extra) for c in C.CH])

    @staticmethod
    def quiet(C):
        return [(0xF8 + c, 0x0F) for c in C.CH]

    @staticmethod
    def key(C, on, both=True):
        return C.key(0, on) + (C.key(1, on) if both else [])


class Opn:
    """CSM は CH3 だけに効くので、CH3 の OP4 だけを鳴らす"""
    stop, tick = [(0x27, 0x30)], 144
    SEG = [
        ('28h', ON, 555, 31, 12, 0),
        ('CSM', [(0x27, 0x81)], 555, 31, 12, 0), ('対照', [(0x27, 0x01)], 555, 31, 12, 0),
        ('CSM、割り込みも許す', [(0x27, 0x85)], 555, 31, 12, 0), ('対照、割り込みも許す', [(0x27, 0x05)], 555, 31, 12, 0),
        ('CSM、両方のタイマー', [(0x27, 0x8F)], 555, 31, 12, 0), ('b7-b6 = 11', [(0x27, 0xC1)], 555, 31, 12, 0),
        ('CSM、毎標本', [(0x27, 0x81)], 1, 31, 12, 0), ('対照、毎標本', [(0x27, 0x01)], 1, 31, 12, 0),
        ('CSM、最長の周期', [(0x27, 0x81)], 1024, 31, 12, 0),
        ('28h', ON, 555, 31, 12, 0),
        ('CSM、RR 3', [(0x27, 0x81)], 40, 31, 3, 0), ('CSM、AR 28・RR 3', [(0x27, 0x81)], 40, 28, 3, 0),
        ('CSM、AR 24・RR 3', [(0x27, 0x81)], 40, 24, 3, 0), ('対照、AR 24・RR 3', [(0x27, 0x01)], 40, 24, 3, 0),
        ('28h、AR 24', ON, 40, 24, 3, 0),
        ('CSM、周期 2 標本', [(0x27, 0x81)], 2, 31, 12, 0), ('CSM、周期 3 標本', [(0x27, 0x81)], 3, 31, 12, 0),
        ('CSM、周期 4 標本', [(0x27, 0x81)], 4, 31, 12, 0),
        ('動いているタイマーに CSM', [(0x27, 0x81)], 1024, 31, 12, 0, [(0x27, 0x01)]),
        ('28h', ON, 555, 31, 12, 0),
    ]

    @staticmethod
    def init(C):
        return type('Ch3', (C,), {'CH': (2,)}).init()

    @staticmethod
    def prep(C, n, ar, rr, extra):
        ta = 1024 - n
        return [(0x24, ta >> 2), (0x25, ta & 3), (0x26, 0xF0), (0x5E, ar), (0x8E, rr)]

    @staticmethod
    def quiet(C):
        return [(0x8E, 0x0F)]

    @staticmethod
    def key(C, on, both=True):
        return [(0x28, (0xF0 if on else 0) | 2)]


class Opl:
    """CSM のビットは 08h、始動は 04h。タイマー 1 の刻みは 4 標本。CSM は全チャンネルに効く"""
    stop, tick = [(0x04, 0x00), (0x08, 0x00)], 288
    CSM, START = (0x08, 0x80), (0x04, 0x01)
    SEG = [
        ('B0h', ON, 124, 15, 12, 0),
        ('CSM', [START], 124, 15, 12, 1), ('対照', [START], 124, 15, 12, 0),
        ('CSM、フラグを隠す', [(0x04, 0x41)], 124, 15, 12, 1), ('CSM、両方のタイマー', [(0x04, 0x03)], 124, 15, 12, 1),
        ('CSM、最長の周期', [START], 256, 15, 12, 1), ('対照、最長の周期', [START], 256, 15, 12, 0),
        ('B0h', ON, 124, 15, 12, 0),
        ('CSM、RR 3', [START], 10, 15, 3, 1), ('CSM、AR 13・RR 3', [START], 10, 13, 3, 1), ('CSM、AR 12・RR 3', [START], 10, 12, 3, 1),
        ('対照、AR 12・RR 3', [START], 10, 12, 3, 0),
        ('B0h、AR 12', ON, 10, 12, 3, 0),
        ('CSM、周期 4 標本', [START], 1, 15, 12, 1), ('CSM、周期 8 標本', [START], 2, 15, 12, 1),
        ('動いているタイマーに CSM', [CSM], 256, 15, 12, 0, [START]),
        ('B0h', ON, 124, 15, 12, 0),
    ]

    @staticmethod
    def init(C):
        return [(0x40 + o, 0x3F) for b in (0, 8, 16) for o in range(b, b + 6)] + C.init()

    @staticmethod
    def prep(C, n, ar, rr, extra):
        return ([(0x02, 256 - n), (0x03, 0x10), (0x08, 0x80 if extra else 0)]
                + [x for m in C.MOD for x in ((0x63 + m, ar << 4), (0x83 + m, rr))])

    @staticmethod
    def quiet(C):
        return [(0x83 + m, 0x0F) for m in C.MOD]

    @staticmethod
    def key(C, on, both=True):
        return C.key(0, on) + (C.key(1, on) if both else [])


def family(C):
    return Opn if C is P.OPNA else Opl if issubclass(C, P.Y8950) else Opm


def build(C):
    """(時刻, 番地, 値) の列と、区間 [(SEG の行, 始動の時刻, 周期（秒）)]"""
    F = family(C)
    ev, seg, t = [], [], .02

    def put(at, regs):
        for r, v in regs:
            ev.append((at, r, v))
            at += STEP
        return at

    t = put(t, F.init(C))
    assert t < MARK - .02
    put(MARK, F.key(C, True, False))
    put(MARK + .1, F.key(C, False, False))
    t = MARK + .3
    for s in F.SEG:
        name, start, n, ar, rr, extra, *before = s
        t = put(t, F.stop + F.prep(C, n, ar, rr, extra)) + .03
        if start is ON:
            put(t, F.key(C, True))
            put(t + HOLD, F.key(C, False) + F.quiet(C))
        else:
            for regs in before:
                put(t - PRE, regs)
            put(t, start)
            put(t + HOLD, F.stop + F.quiet(C))
        seg.append((s, t, n * F.tick / C.clock))
        t += HOLD + .08
    put(t, F.stop)
    ev.sort(key=lambda e: e[0])
    return ev, seg, t


def envelope(x, fs):
    """1 ms の実効値（正弦波の大きさ、dBFS）。300Hz より下の揺れを除く"""
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / fs)
    X[(f < 300) | (f > 6000)] = 0
    y = np.fft.irfft(X, n)
    w = int(fs * 1e-3)
    return 10 * np.log10(2 * np.convolve(y ** 2, np.ones(w) / w, 'same') + 1e-12)


def look(C, path):
    """録音 1 本の [(SEG の行, 周期, 大きさ dB（目印の音が 0）, 鳴り始めの回数, 最初の音 ms, 遅れが無いか)] と床"""
    x, fs, t0, late = P.read(path)
    e = envelope(x, fs)
    at = lambda t: int((t0 + t) * fs)
    power = lambda a, b: 10 * np.log10(np.mean(10 ** (e[at(a):at(b)] / 10)))
    mark = power(MARK + .02, MARK + .09)
    floor = power(MARK + .2, MARK + .28) - mark
    out = []
    for s, on, period in build(C)[1]:
        # SEG の後ろに区間を足しても、足す前の録音を読めるように、録ったときに無かった区間を飛ばす
        if late and not any(abs(t - on) < 1e-6 for t, d in late):
            continue
        v = e[at(on - .002):at(on + HOLD - .002)] - mark
        # 鳴り始め：大きさの山の -10 dB より下から上へ。床に近い区間では数えない
        top, count, first = v.max(), 0, None
        if top > floor + 15:
            up = np.flatnonzero((v[1:] > top - 10) & (v[:-1] <= top - 10))
            gap, keep = max(2e-3, .6 * period) * fs, []
            for k in up:
                if not keep or k - keep[-1] > gap:
                    keep.append(k)
            count, first = len(keep), (1000 * keep[0] / fs - 2 if keep else None)
        out.append((s, period, power(on + .005, on + HOLD - .005) - mark, count, first, P.on_time(late, on - .06, on + HOLD + .01)))
    return out, floor, (x, fs, late)


def head(s, period):
    return f'   {s[0]}（{"キーオン" if s[1] is ON else label(s[1])}、周期 {1000 * period:.2f} ms、AR {s[3]}・RR {s[4]}）：'


def cell(level, count, first):
    return f'{level:.1f} dB {count} 回' + (f' {first:.1f} ms' if first is not None else '')


def judge(C, path):
    out, floor, about = look(C, path)
    print(P.about(path, *about) + f'、鳴っていない所 {floor:.1f} dB')
    print('   目印の音を 0 dB とした大きさ、鳴り始めの回数、始動から最初の音まで')
    for s, period, level, count, first, ok in out:
        print(head(s, period) + cell(level, count, first) + ('' if ok else '  遅れ'))


def tally(C, paths):
    got, dropped, floors = {}, 0, []
    for path in paths:
        out, floor, (x, fs, late) = look(C, path)
        if not P.on_time(late, MARK - .001, MARK + .001):
            dropped += len(out)
            continue
        floors.append(floor)
        for i, (s, period, level, count, first, ok) in enumerate(out):
            if ok:
                got.setdefault(i, []).append((level, count, first))
            else:
                dropped += 1
    print(f'録音 {len(paths)} 本、遅れで外した区間 {dropped}、鳴っていない所 ' + ' '.join(f'{v:.1f}' for v in floors) + ' dB')
    for i, (s, on, period) in enumerate(build(C)[1]):
        print(head(s, period) + '、'.join(cell(*r) for r in got.get(i, [])))


class Song:
    name, file, model_gain = 'csm', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, ['opm', 'opp', 'opz', 'opna', 'opl2', 'opl', 'y8950'])
