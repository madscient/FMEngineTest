"""08h の b3〜b6 のどれが、どのオペレータを鳴らすかを、OPM・OPP・OPZ の実機で測る。

    py konmap.py plan CHIP                      書き込みの列を出す
    py konmap.py model CHIP YMFMSIM DIR         ymfm に同じ書き込みを流し、測る（YMFMSIM は pgref/ymfmsim.cpp を組んだ exe）
    py konmap.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける
    py konmap.py show CHIP WAV ...              録音 1 本ずつの表
    py konmap.py tally CHIP DIR                 DIR の録音をまとめ、書き込みの遅れなかった音だけで表にする

1 つのオペレータだけ TL を 18h、ほかの 3 つを 7Fh にして、08h に 78h・08h・10h・20h・40h を書く。アルゴリズム 7 なので、TL の小さい
オペレータが鳴ったときだけ音が出る。15h のある OPZ では、15h = 1 と 0 の両方で見る。
ALG 4 の行は、番地の役割。C1 と C2 だけが音になるアルゴリズムで、70h と 78h だけが鳴れば、番地の並びは OPM と同じ（M1・M2・C1・C2）。
CH8 の行は、別のチャンネルでも同じかを見る。

鳴らす部分は pgstop.py と共通。
"""
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

OPS = (0, 8, 16, 24)
KEYS = (0x78, 0x08, 0x10, 0x20, 0x40)


def build(C):
    ev, seg, t = [], [], .02

    def put(at, regs):
        for r, v in regs:
            ev.append((at, r, v))
            at += STEP
        return at

    t = put(t, C.init() + [(0x40 + o, 0x08) for o in OPS])
    assert t < MARK - .02
    put(MARK, C.key(0, True))
    put(MARK + .1, C.key(0, False))
    t = MARK + .3
    for mode in ((1, 0) if C is P.OPZ else (None,)):
        if mode is not None:
            t = put(t, [(0x15, mode)])
        for op in OPS:
            t = put(t, [(0x60 + o, P.TL if o == op else 0x7F) for o in OPS]) + .01
            for key in KEYS:
                put(t, [(0x08, key)])
                put(t + .05, [(0x08, 0)])
                seg.append((mode, op, key, t))
                t += .09
    if C is P.OPZ:
        t = put(t, [(0x15, 1)])
    t = put(t, [(0x20, C.PAN & 0xF8 | 4)])
    for op in OPS:
        t = put(t, [(0x60 + o, P.TL if o == op else 0x7F) for o in OPS]) + .01
        put(t, [(0x08, 0x78)])
        put(t + .05, [(0x08, 0)])
        seg.append(('ALG 4', op, 0x78, t))
        t += .09
    t = put(t, [(0x20, C.PAN)] + [(0x60 + o, 0x7F) for o in OPS] + [(0x47 + o, 0x08) for o in OPS])
    for op in OPS:
        t = put(t, [(0x67 + o, P.TL if o == op else 0x7F) for o in OPS]) + .01
        for key in KEYS:
            put(t, [(0x08, key | 7)])
            put(t + .05, [(0x08, 7)])
            seg.append(('CH8', op, key, t))
            t += .09
    ev.sort(key=lambda e: e[0])
    return ev, seg, t + .1


def look(C, path):
    x, fs, t0, late = P.read(path)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / fs)
    X[(f < 3000) | (f > 4000)] = 0
    y = np.fft.irfft(X, len(x)) ** 2
    mean = lambda a, b: 10 * np.log10(np.mean(y[int((t0 + a) * fs):int((t0 + b) * fs)]) + 1e-12)
    mark = mean(MARK + .02, MARK + .09)
    return [(s, mean(s[3] + .015, s[3] + .045) - mark, P.on_time(late, s[3] - .03, s[3] + .05)) for s in build(C)[1]], (x, fs, late)


def table(rows):
    print('   大きさ dB（C2 を 40h で鳴らした目印が 0 dB）。列は 08h に書いた値')
    print('   15h  TL を下げた番地   ' + ''.join(f'{k:02X}h'.rjust(16) for k in KEYS))
    for mode, op in dict.fromkeys((m, o) for m, o, k in rows):
        print(f'   {"-" if mode is None else str(mode):6}{0x60 + op:02X}h           ' + ''.join(rows.get((mode, op, k), '' if mode == 'ALG 4' and k != 0x78 else '遅れ').rjust(16) for k in KEYS))


def judge(C, path):
    got, about = look(C, path)
    print(P.about(path, *about))
    table({s[:3]: f'{v:.1f}' + ('' if ok else '*') for s, v, ok in got})


def tally(C, paths):
    all_ = {}
    for p in paths:
        for s, v, ok in look(C, p)[0]:
            if ok:
                all_.setdefault(s[:3], []).append(v)
    print(f'録音 {len(paths)} 本')
    table({k: f'{min(v):.1f}〜{max(v):.1f}({len(v)})' for k, v in all_.items()})


class Song:
    name, file, model_gain = 'konmap', __file__, 4
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, ['opm', 'opp', 'opz'])
