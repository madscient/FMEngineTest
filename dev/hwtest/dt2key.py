"""DT2 を使う音のキーコードと、速さ 62 のアタックを、OPM・OPP・OPZ の実機で測る。

    py dt2key.py plan CHIP
    py dt2key.py model CHIP YMFMSIM DIR            ymfm に同じ書き込みを流し、判定に通す（YMFMSIM は pgref/ymfmsim.cpp を組んだ exe）
    py dt2key.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける
    py dt2key.py show CHIP WAV ...
    py dt2key.py tally CHIP DIR

キーコードは KSR と DT1 の両方を決めるので、KS 3 の減衰の速さと、DT1 3 の音の高さのずれの 2 通りで読む。DT2 0 の音 5 つ
（キーコード 18〜22）で物差しを作り、DT2 1〜3 の音がどの目盛りに当たるかを見る。式の値には頼らない。

アタックは、KS 0・AR 31 で、キーコード 7（速さ 62）と 8（速さ 63）の音を交互に鳴らし、鳴り始めの波形を比べる。速さ 63 は
即座に最大になる。
"""
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

MUL, D1R = 4, 3
SEMI = {0: 0, 1: 1, 2: 2, 4: 3, 5: 4, 6: 5, 8: 6, 9: 7, 10: 8, 12: 9, 13: 10, 14: 11}
CENTS = (0, 600, 781, 950)
REF = (0x4A, 0x4C, 0x50, 0x54, 0x58)                    # キーコード 18〜22
DT = [(0x4A, 0, d) for d in (1, 2, 3)] + [(0x4C, 0, d) for d in (1, 2, 3)] + [(0x4A, 63, 1)]


def semis(kc, kf, dt2):
    return (kc >> 4) * 12 + SEMI[kc & 15] + kf / 64 + CENTS[dt2] / 100


def build(C):
    ev, seg, t = [], [], .05

    def put(at, regs):
        for r, v in regs:
            ev.append((at, r, v))
            at += STEP
        return at

    put(t, C.init())
    put(MARK, C.key(0, True))
    put(MARK + .1, C.key(0, False))
    t = MARK + .3
    notes = [(kc, 0, 0) for kc in REF] + DT
    for kc, kf, dt2 in notes:
        for dt1 in (0, 3):
            on = put(t, [(0x28, kc), (0x30, kf << 2 | C.KF), (0x58, dt1 << 4 | MUL), (0x98, 0xDF), (0xB8, D1R), (0xD8, dt2 << 6), (0xF8, 0xFF)]) + .004
            put(on, C.key(0, True))
            put(on + .5, C.key(0, False))
            seg.append(('kc', kc, kf, dt2, dt1, on))
            t = on + .58
    t = put(t, [(0x30, C.KF), (0x58, 15), (0x98, 0x1F), (0xB8, 0), (0xD8, 0), (0xF8, 0x0F)]) + .01
    for i in range(16):
        kc = (0x1E, 0x20)[i % 2]
        on = put(t, [(0x28, kc)]) + .004
        put(on, C.key(0, True))
        put(on + .13, C.key(0, False))
        seg.append(('ar', kc, 0, 0, 0, on))
        t = on + .23
    ev.sort(key=lambda e: e[0])
    return ev, seg, t


def tone(x, fs, t0, t1, f):
    """減衰する正弦波の (傾き dB/s, 周波数)。f で落として 10 ms ずつ平均し、大きさと位相に直線を当てる"""
    i, w = int(t0 * fs), int(.01 * fs)
    n = int((t1 - t0) * fs) // w
    t = np.arange(i, i + n * w) / fs
    z = (x[i:i + n * w] * np.exp(-2j * np.pi * f * t)).reshape(n, w).mean(axis=1)
    tc = t.reshape(n, w).mean(axis=1)
    return np.polyfit(tc, 20 * np.log10(np.abs(z) + 1e-12), 1)[0], f + np.polyfit(tc, np.unwrap(np.angle(z)), 1)[0] / (2 * np.pi)


def keys(kc, kf, dt2):
    """(DT2 を足した後のキーコード, 足す前)"""
    return int(semis(kc, kf, dt2) // 3), int(semis(kc, kf, 0) // 3)


def pitch(C, kc, kf, dt2):
    return 8248 * (C.clock / 64) / 2 ** 20 * 2 ** ((semis(kc, kf, dt2) - 56) / 12)      # 8248 は KC 4Ah の増分


def unit(C):
    return (C.clock / 64) / 2 ** 20 * MUL


def nearest(ref, i, v):
    return min(ref, key=lambda c: abs(np.log(abs(ref[c][i] / v))))


def judge(C, path):
    seg = build(C)[1]
    x, fs, t0, late = P.read(path)
    print(P.about(path, x, fs, late))
    got, ok = {}, {}
    for kind, kc, kf, dt2, dt1, on in seg:
        if kind == 'kc':
            got[kc, kf, dt2, dt1] = tone(x, fs, t0 + on + .06, t0 + on + .46, pitch(C, kc, kf, dt2) * MUL)
            ok[kc, kf, dt2] = ok.get((kc, kf, dt2), True) and P.on_time(late, on - .02, on + .49)
    ref = {}
    print('   物差し（DT2 0）      減衰 dB/s（DT1 0・3）  DT1 3 のずれ（位相の増分の刻み）')
    for kc in REF:
        a, b = got[kc, 0, 0, 0], got[kc, 0, 0, 3]
        code = keys(kc, 0, 0)[0]
        ref[code] = ((a[0] + b[0]) / 2, (b[1] - a[1]) / unit(C))
        print(f'   KC {kc:02X}h キーコード {code}   {a[0]:7.2f} {b[0]:7.2f}        {ref[code][1]:6.2f}{"" if ok[kc, 0, 0] else "  遅れ"}')
    print('   DT2 を使う音              減衰 dB/s            ずれ     減衰から / ずれから読んだキーコード（足した後なら・足す前なら）')
    for kc, kf, dt2 in DT:
        a, b = got[kc, kf, dt2, 0], got[kc, kf, dt2, 3]
        d = (b[1] - a[1]) / unit(C)
        after, before = keys(kc, kf, dt2)
        print(f'   KC {kc:02X}h KF {kf:2d} DT2 {dt2}   {a[0]:7.2f} {b[0]:7.2f}        {d:6.2f}     {nearest(ref, 0, (a[0] + b[0]) / 2)} / {nearest(ref, 1, d)}'
              f'（{after}・{before}）{"" if ok[kc, kf, dt2] else "  遅れ"}')
    print('   鳴り始め。落ち着いた後の正弦波に対する大きさ（0.10 ms ごとの区間の、正弦波への当てはめの比）')
    for kc, name in ((0x1E, '速さ 62（KC 1Eh）'), (0x20, '速さ 63（KC 20h）')):
        f = pitch(C, kc, 0, 0) * 15
        acc = []
        for kind, k2, kf, dt2, dt1, on in seg:
            if kind != 'ar' or k2 != kc:
                continue
            i, j = int((t0 + on + .02) * fs), int((t0 + on + .11) * fs)
            f1 = tone(x, fs, t0 + on + .02, t0 + on + .12, f)[1]
            t = np.arange(i, j) / fs
            A = np.stack([np.sin(2 * np.pi * f1 * t), np.cos(2 * np.pi * f1 * t), np.ones_like(t)], axis=1)
            c = np.linalg.lstsq(A, x[i:j], rcond=None)[0]
            amp, ph = np.hypot(c[0], c[1]), np.arctan2(c[1], c[0])
            # 鳴り始めの近くで、当てた正弦波の位相が 0 か半周になる時刻のうち、波形が立ち上がる所に一番近いもの
            m0 = int((t0 + on - .02) * fs)
            cross = (m0 + int(np.argmax(np.abs(x[m0:j] - c[2]) > .15 * amp))) / fs
            half = np.round((2 * np.pi * f1 * cross + ph) / np.pi - .25)
            z = (half * np.pi - ph) / (2 * np.pi * f1)
            tt = np.arange(int((z - 2e-4) * fs), int((z + 2.2e-3) * fs)) / fs
            s = amp * np.sin(2 * np.pi * f1 * tt + ph)
            acc.append((tt - z, (x[int((z - 2e-4) * fs):int((z + 2.2e-3) * fs)] - c[2]) / amp, s / amp))
        T, Y, Z = (np.concatenate(v) for v in zip(*acc))
        out = []
        for a in np.arange(0, 1.6e-3, 1e-4):
            m = (T >= a) & (T < a + 1e-4)
            out.append((Y[m] * Z[m]).sum() / (Z[m] ** 2).sum())
        print(f'   {name}  ' + ' '.join(f'{v:5.2f}' for v in out))


def tally(C, paths):
    slope, freq, dropped = {}, {}, 0
    for n, path in enumerate(paths):
        x, fs, t0, late = P.read(path)
        if not P.on_time(late, MARK - .001, MARK + .001):
            continue
        for kind, kc, kf, dt2, dt1, on in build(C)[1]:
            if kind != 'kc':
                continue
            if not P.on_time(late, on - .02, on + .49):
                dropped += 1
                continue
            s, g = tone(x, fs, t0 + on + .06, t0 + on + .46, pitch(C, kc, kf, dt2) * MUL)
            slope.setdefault((kc, kf, dt2), []).append(s)
            freq[n, kc, kf, dt2, dt1] = g
    print(f'録音 {len(paths)} 本、遅れで外した音 {dropped}')
    shift = lambda key: [(freq[(n, *key, 3)] - freq[(n, *key, 0)]) / unit(C) for n in range(len(paths)) if (n, *key, 0) in freq and (n, *key, 3) in freq]
    ref = {keys(kc, 0, 0)[0]: (np.mean(slope[kc, 0, 0]), np.mean(shift((kc, 0, 0)))) for kc in REF if (kc, 0, 0) in slope and shift((kc, 0, 0))}
    print('   物差し ' + '、'.join(f'{c}: {a:.2f} dB/s・{b:.2f}' for c, (a, b) in ref.items()))
    if len(ref) < len(REF):
        print('   物差しが揃わない。録り足す')
        return
    count = {'足した後': 0, '足す前': 0, 'どちらでもない': 0}
    for key in DT:
        after, before = keys(*key)
        for i, vals in enumerate((slope.get(key, []), shift(key))):
            for v in vals:
                c = nearest(ref, i, v)
                count['足した後' if c == after else '足す前' if c == before else 'どちらでもない'] += 1
    print('   DT2 を使う音の読み：' + '、'.join(f'{k} {v}' for k, v in count.items()))


class Song:
    name, file, model_gain = 'kc', __file__, 8
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, ['opm', 'opp', 'opz'])
