"""YM2164（OPP）と YM2414（OPZ）の、TL を少しずつ動かす機能を実機で測る。

    py tlramp.py plan opz                       書き込みの列を出す
    py tlramp.py model opz YMFMSIM DIR          ymfm に同じ書き込みを流し、測る（YMFMSIM は pgref/ymfmsim.cpp を組んだ exe）
    py tlramp.py take opz DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける
    py tlramp.py show opz WAV ...               録音 1 本ずつの、区間ごとの測定値
    py tlramp.py tally opz DIR                  DIR の録音をまとめ、書き込みの遅れなかった区間だけで数える

3520Hz の正弦波を伸ばしたまま、TL だけを書き換える。bit7 = 1 で書いた TL は、00h の値 + 1 標本ごとに 1/8 段（0.094 dB）ずつ動く。

速さ：書いてから 1/4 と 3/4 まで進んだ時刻の差を、1/8 段あたりの標本の数に直す。
止まる位置：動き終わった後の大きさと、続けて同じ TL を bit7 = 0 で書いた大きさの差。OPP は、音が大きくなる向きで 7/8 段（0.66 dB）手前に止まる。
行き来：目標に着いた後も目標と 1/8 段下を行き来するなら、00h の値 + 1 標本の 2 倍の周期で大きさが揺れ、正弦波の両側に側帯が出る
（計算では −49.2 dB）。同じ TL を bit7 = 0 で書いた音を対照にする。

最後の区間は、D1R 31・D1L 5 で音を 15 dB 下げてから、目標を TL 00h にする。1/8 段下が無い所なので、行き来する作りなら音が切れる。

数え方：00h を FFh から 00h に書き換えて、速く動き出すまでの時間を見る。標本の数えを 00h の値と「等しいか」で比べるなら、数えが一周して
0 に戻るまで（0〜4.6 ms、書いた時刻しだい）動き出さない。「以上か」で比べるなら、すぐに動き出す。10 ms 後に bit7 = 0 で書いた TL の
段差を、時刻の目印にする。

最初の区間は、00h を一度も書かないで動かす。チップのリセットで 00h が 0 に戻るなら最も速く動き、戻らないなら、前の回の最後に書いた FFh
の速さになる。

鳴らす部分は pgstop.py と共通。
"""
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

C2 = 24
CARRIER = 8 * P.OPM.f1
CHIP_FS = 3579545 / 64
SETTLE, TAIL, REF = .07, .1, .07        # 動かす前、動き終わった後、bit7 = 0 で書いた後の長さ（秒）
LONG = 1.0                              # 側帯を見る音の長さ（秒）
# (00h の値（None は書かない）, 前の TL, 目標, 15h の値)
RAMP = [(None, 0x10, 0x28, 1), (None, 0x28, 0x10, 1),
        (0x00, 0x10, 0x28, 1), (0x00, 0x28, 0x10, 1), (0x0F, 0x10, 0x28, 1), (0x0F, 0x28, 0x10, 1),
        (0x1F, 0x10, 0x28, 1), (0x1F, 0x28, 0x10, 1), (0x3F, 0x10, 0x28, 1), (0x3F, 0x28, 0x10, 1),
        (0xFF, 0x10, 0x18, 1), (0xFF, 0x18, 0x10, 1), (0x1F, 0x10, 0x28, 0), (0x1F, 0x28, 0x10, 0)]
ZERO = [(0x00, 0x18, 0x00, 1), (0x1F, 0x18, 0x00, 1), (0x1F, 0x00, 0x18, 1), (0xFF, 0x08, 0x00, 1)]
HOVER = [(0x7F, 0x10), (0x3F, 0x10)]
WRAP, WRAP_FROM, WRAP_TO, EDGE = 24, 0x10, 0x28, .010


def build(C):
    ev, seg, t = [], [], .02
    opz = C is P.OPZ

    def put(at, regs):
        for r, v in regs:
            ev.append((at, r, v))
            at += STEP
        return at

    t = put(t, [(r, v) for r, v in C.init() if r >= 8] + [(0x40 + C2, 0x08), (0x60 + C2, 0x10)])
    assert t < MARK - .02
    put(MARK, C.key(0, True))
    put(MARK + .1, C.key(0, False))
    t = put(MARK + .3, C.key(0, True)) + .05
    for speed, a, b, m15 in RAMP + ZERO:
        if m15 == 0 and not opz:
            continue
        if (speed, a, b, m15) == ZERO[0]:
            t = put(t, C.key(0, False) + [(0x60 + C2, a), (0xE0 + C2, 0x5F), (0xA0 + C2, 0x1F)]) + .05
            t = put(t, C.key(0, True)) + .05
        t = put(t, [(0x60 + C2, a)] + ([(0x15, m15)] if opz else []) + ([(0x00, speed)] if speed is not None else []))
        on = t + SETTLE
        put(on, [(0x60 + C2, 0x80 | b)])
        # 00h を書かない区間は、最も遅い場合でも動き終わるまで待つ
        end = on + (abs(a - b) * 8 + 2) * ((256 if speed is None else speed + 1)) / CHIP_FS + .008 + TAIL
        put(end, [(0x60 + C2, b)])
        seg.append(('ramp', (speed, a, b, m15), on, end))
        t = end + REF
    t = put(t, C.key(0, False) + [(0xA0 + C2, 0x00), (0x60 + C2, 0x10)] + ([(0x15, 1)] if opz else [])) + .05
    t = put(t, C.key(0, True)) + .05
    for speed, a in HOVER:
        t = put(t, [(0x00, speed), (0x60 + C2, a)]) + .02
        mid = t + LONG
        put(mid, [(0x60 + C2, 0x80 | a)])
        seg.append(('hover', (speed, a), t, mid))
        t = mid + .02 + LONG + .02
    marks = []
    for i in range(WRAP):
        t = put(t, [(0x00, 0xFF), (0x60 + C2, WRAP_FROM)]) + .02 + i * 256 / CHIP_FS / WRAP
        t = put(t, [(0x60 + C2, 0x80 | WRAP_TO)])
        put(t, [(0x00, 0x00)])
        put(t + EDGE, [(0x60 + C2, WRAP_FROM)])
        marks.append(t)
        t += EDGE + STEP
    seg.append(('wrap', tuple(marks), marks[0], t))
    t = put(t + .012, C.key(0, False) + [(0x00, 0xFF)])
    ev.sort(key=lambda e: e[0])
    return ev, seg, t + .1


def tone(x, fs, a, b, f):
    """[a, b) の、周波数 f の成分の大きさ（ハン窓）"""
    i, j = int(a * fs), int(b * fs)
    w = np.hanning(j - i)
    return 2 * abs(np.sum(w * x[i:j] * np.exp(-2j * np.pi * f * np.arange(i, j) / fs))) / w.sum()


def db(v):
    return 20 * np.log10(v + 1e-9)


def pitch(x, fs, a, b):
    """長い区間から、録音の時計で見た正弦波の周波数を決める"""
    f = CARRIER * (1 + np.arange(-6e-4, 6e-4, 1e-5))
    return f[np.argmax([tone(x, fs, a, b, v) for v in f])]


def track(x, fs, a, b, f):
    """[a, b) の大きさ dB。1 ms の平均"""
    pad = int(.002 * fs)
    i, j = int(a * fs) - pad, int(b * fs) + pad
    z = x[i:j] * np.exp(-2j * np.pi * f * np.arange(i, j) / fs)
    w = int(round(1e-3 * fs))
    return db(2 * np.abs(np.convolve(z, np.ones(w) / w, 'same')))[pad:-pad]


def look(C, path):
    x, fs, t0, late = P.read(path)
    ev, seg, end = build(C)
    X = np.fft.rfft(x)
    X[np.fft.rfftfreq(len(x), 1 / fs) < 1500] = 0
    x = np.fft.irfft(X, len(x))
    hov = [s for s in seg if s[0] == 'hover'][0]
    f = pitch(x, fs, t0 + hov[2], t0 + hov[3])
    out = []
    for kind, s, on, stop in seg:
        if kind == 'ramp':
            speed, a, b, m15 = s
            before = db(tone(x, fs, t0 + on - .05, t0 + on - .004, f))
            after = db(tone(x, fs, t0 + stop - .08, t0 + stop - .004, f))
            ref = db(tone(x, fs, t0 + stop + .006, t0 + stop + REF - .004, f))
            v = track(x, fs, t0 + on - .004, t0 + stop, f) - before
            sign, span = (1, ref - before) if ref > before else (-1, before - ref)
            q = [next((k for k in range(len(v)) if sign * v[k] >= g * span), None) for g in (.25, .75)]
            steps = abs(a - b) * 8 / 2
            rate = (q[1] - q[0]) / fs * CHIP_FS / steps if None not in q else None
            out.append((kind, s, rate, after - ref, ref - before, P.on_time(late, on - .03, stop + .03)))
        elif kind == 'wrap':
            wait = []
            for m in s:
                if not P.on_time(late, m - .003, m + EDGE + .002):
                    continue
                v = track(x, fs, t0 + m - .004, t0 + m + EDGE + .008, f)
                lo, hi = v.min(), v[:int(.002 * fs)].mean()
                half = (lo + hi) / 2
                down = next(k for k in range(len(v)) if v[k] < half)
                up = next(k for k in range(down + int(.003 * fs), len(v)) if v[k] > half)
                wait.append(1000 * (EDGE - (up - down) / fs - (WRAP_TO - WRAP_FROM) * 4 / CHIP_FS))
            out.append((kind, (0xFF, 0x00), wait, None, None, bool(wait)))
        else:
            speed, a = s
            d = CHIP_FS * f / CARRIER / (2 * (speed + 1))
            row = []
            for p in (on, stop + .02):
                p, q = t0 + p, t0 + p + LONG
                c = tone(x, fs, p, q, f)
                row.append((db((tone(x, fs, p, q, f - d) + tone(x, fs, p, q, f + d)) / 2) - db(c),
                            db(np.mean([tone(x, fs, p, q, f + k * d) for k in (-1.37, -.63, .63, 1.37)])) - db(c)))
            out.append((kind, s, d, row[0], row[1], P.on_time(late, on - .03, stop + LONG)))
    return out, f, (x, fs, late)


def waits(w):
    q = np.percentile(w, [0, 25, 50, 75, 100])
    return f'{len(w)} 回の待ち {q[0]:.2f}〜{q[4]:.2f} ms、四分位 {q[1]:.2f}・{q[2]:.2f}・{q[3]:.2f}'


def name(kind, s):
    if kind == 'wrap':
        return '   00h = FFh → 00h'
    if kind == 'hover':
        return f'   00h = {s[0]:02X}h、TL {s[1]:02X}h のまま'
    return f'   00h = {"書かない" if s[0] is None else f"{s[0]:02X}h    "}、TL {s[1]:02X}h → {s[2]:02X}h' + ('' if s[3] else '、15h = 0')


def judge(C, path):
    out, f, about = look(C, path)
    print(P.about(path, *about) + f'、{f:.2f} Hz')
    for kind, s, a, b, c, ok in out:
        tag = '' if ok else '  遅れ'
        if kind == 'ramp':
            print(f'{name(kind, s)}：1/8 段あたり {"--" if a is None else f"{a:7.2f}"} 標本、止まる位置 {b:+.3f} dB（動いた幅 {c:+.2f} dB）{tag}')
        elif kind == 'wrap':
            print(f'{name(kind, s)}：{waits(a) if a else "--"}{tag}')
        else:
            print(f'{name(kind, s)}：±{a:.1f} Hz の側帯  bit7 = 0 で {b[0]:.1f}（周り {b[1]:.1f}）、bit7 = 1 で {c[0]:.1f}（周り {c[1]:.1f}）dB{tag}')


def tally(C, paths):
    got, dropped = {}, 0
    for path in paths:
        for i, (kind, s, a, b, c, ok) in enumerate(look(C, path)[0]):
            if ok:
                got.setdefault((i, kind, s), []).append((a, b, c))
            else:
                dropped += 1
    print(f'録音 {len(paths)} 本、遅れで外した区間 {dropped}')
    span = lambda v, d: f'{min(v):.{d}f}〜{max(v):.{d}f}'
    for (i, kind, s), g in sorted(got.items(), key=lambda e: e[0][0]):
        if kind == 'ramp':
            r = [v[0] for v in g if v[0] is not None]
            print(f'{name(kind, s)}：1/8 段あたり {span(r, 2) if r else "--"} 標本、止まる位置 {span([v[1] for v in g], 3)} dB（{len(g)} 本）')
        elif kind == 'wrap':
            print(f'{name(kind, s)}：{waits(sum((v[0] for v in g), []))}（{len(g)} 本）')
        else:
            print(f'{name(kind, s)}：±{g[0][0]:.1f} Hz の側帯  bit7 = 0 で {span([v[1][0] for v in g], 1)}、bit7 = 1 で {span([v[2][0] for v in g], 1)} dB（{len(g)} 本）')


class Song:
    name, file, model_gain = 'ramp', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, ['opp', 'opz'])
