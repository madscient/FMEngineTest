"""YM2414 のリリースの速さ 0（RR 0）とリバーブの働きを実機で測る。

    py opzrel.py plan opz                       書き込みの列を出す
    py opzrel.py model opz YMFMSIM DIR          ymfm に同じ書き込みを流し、測る（YMFMSIM は pgref/ymfmsim.cpp を組んだ exe）
    py opzrel.py take opz DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける
    py opzrel.py show opz WAV ...               録音 1 本ずつの、区間ごとの測定値
    py opzrel.py tally opz DIR                  DIR の録音をまとめ、書き込みの遅れなかった区間だけで数える

3520Hz の正弦波を最大の大きさで 0.1 秒鳴らし、キーオフした後の下がり方を見る。

RR 0：「速さ 11 に置き換わる」なら RR 11 と同じ速さで消え、「速さ 0」なら 0.4 秒のあいだほとんど下がらない。15h の b0（YM2414 の
追加の機能を使う）を 0 にした区間と、RR 1・10・11・12 を並べる。

リバーブ：リリースの途中から遅くなる機能。どこまで下がると遅くなるか（C0h の b5 = 1 の書き込みの b3 で変わるか）と、それを
どのオペレータの大きさで決めるかを見る。M1 を鳴らし、C2 だけを速く消すか、C2 だけを遅く消す区間を並べる。M1 自身で決まるなら
どちらも同じになる。C2 で決まるなら、速いときは M1 がほとんど下がらずに残り、遅いときは M1 が遅くならずに消える。
最後の 6 区間は、キーを押したままの減衰にもリバーブが効くかを見る。時刻はキーオンから数える。

鳴らす部分は pgstop.py と共通。
"""
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

ON, WATCH = .1, .4
M1, M2, C1, C2 = 0, 8, 16, 24
NAME = {M1: 'M1', M2: 'M2', C1: 'C1', C2: 'C2'}
# C2 だけを鳴らす区間：(RR, リバーブ, 15h の b0, KS, C0h の b3, EG シフト)
ONE = [(11, 0, 1, 0, 0, 0), (0, 0, 1, 0, 0, 0), (0, 0, 0, 0, 0, 0), (11, 0, 0, 0, 0, 0), (1, 0, 1, 0, 0, 0), (10, 0, 1, 0, 0, 0), (12, 0, 1, 0, 0, 0),
       (11, 3, 1, 0, 0, 0), (0, 3, 1, 0, 0, 0), (11, 3, 0, 0, 0, 0), (11, 0, 1, 2, 0, 0), (0, 0, 1, 2, 0, 0), (0, 0, 1, 0, 0, 0),
       (11, 3, 1, 0, 1, 0), (11, 3, 1, 0, 0, 1), (11, 3, 1, 0, 1, 1)]
# M1 を RR 11・リバーブ 3 で聞く区間：({オペレータ: RR}, M1 の C0h の b3, C2 の C0h の b3)
ALL = [({M2: 1, C1: 1, C2: 15}, 0, 0), ({M2: 15, C1: 15, C2: 1}, 0, 0), ({M2: 11, C1: 11, C2: 11}, 0, 0),
       ({M2: 11, C1: 11, C2: 11}, 1, 0), ({M2: 11, C1: 11, C2: 11}, 0, 1)]
# C2 をキーオンしたまま減衰させる区間：(D1R, D2R, D1L, リバーブ, 15h の b0, RR, 'hold')
HELD = [(23, 0, 15, 0, 1, 15, 'hold'), (23, 0, 15, 3, 1, 15, 'hold'), (23, 0, 15, 3, 0, 15, 'hold'), (23, 0, 15, 3, 1, 0, 'hold'),
        (0, 23, 0, 0, 1, 15, 'hold'), (0, 23, 0, 3, 1, 15, 'hold')]
SEG = ONE + ALL + HELD


def build(C):
    ev, seg, t = [], [], .02

    def put(at, regs):
        for r, v in regs:
            ev.append((at, r, v))
            at += STEP
        return at

    t = put(t, C.init() + [(0x40 + C2, 0x08)])
    assert t < MARK - .02
    put(MARK, C.key(0, True))
    put(MARK + .1, C.key(0, False))
    t = MARK + .3
    for i, s in enumerate(SEG):
        if len(s) == 6:
            rr, rev, new, ks, sel, shift = s
            t = put(t, [(0x15, 1), (0xC0 + C2, shift << 6 | 0x20 | sel << 3 | rev), (0x80 + C2, ks << 6 | 0x1F), (0xE0 + C2, rr), (0x15, new)]) + .02
            on, quiet = C.key(0, True), [(0x15, 1), (0xE0 + C2, 0x0F), (0xC0 + C2, 0x20)]
        elif len(s) == 7:
            d1r, d2r, d1l, rev, new, rr = s[:6]
            first = [(0x60 + M1, 0x7F), (0x60 + C2, P.TL)] if i == len(ONE + ALL) else []
            t = put(t, first + [(0x15, 1), (0xA0 + C2, d1r), (0xC0 + C2, d2r), (0xC0 + C2, 0x20 | rev), (0xE0 + C2, d1l << 4 | rr), (0x15, new)]) + .02
            on, quiet = C.key(0, True), C.key(0, False) + [(0x15, 1), (0xE0 + C2, 0x0F), (0xC0 + C2, 0x20)]
        else:
            rr, sel1, sel2 = s
            first = [(0x60 + C2, 0x7F), (0x40 + M1, 0x08), (0x60 + M1, P.TL), (0xE0 + M1, 11)] if i == len(ONE) else []
            t = put(t, first + [(0xC0 + M1, 0x23 | sel1 << 3), (0xC0 + C2, 0x20 | sel2 << 3)] + [(0xE0 + o, v) for o, v in rr.items()]) + .02
            on, quiet = [(0x08, 0x78)], [(0xC0 + M1, 0x20), (0xE0 + M1, 15), (0xE0 + M2, 15), (0xE0 + C1, 15), (0xE0 + C2, 15)]
        put(t, on)
        off = t
        if len(s) != 7:
            off = t + ON
            put(off, C.key(0, False))
        seg.append((s, t, off))
        t = put(off + WATCH, quiet) + .04
        if len(s) == 3:
            t = put(t, [(0xE0 + M1, 11)])
    ev.sort(key=lambda e: e[0])
    return ev, seg, t


def envelope(x, fs):
    """1 ms の実効値（dBFS）。3520Hz のまわりだけ"""
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / fs)
    X[(f < 2000) | (f > 5000)] = 0
    y = np.fft.irfft(X, n)
    w = int(fs * 1e-3)
    return 10 * np.log10(2 * np.convolve(y ** 2, np.ones(w) / w, 'same') + 1e-12)


def look(C, path):
    """[(区間, 鳴っている間の大きさ, キーオフから 10・40・350 ms の下がり方, -24 dB まで ms, -6〜-24 dB の傾き dB/s, 遅れが無いか)]"""
    x, fs, t0, late = P.read(path)
    e = envelope(x, fs)
    at = lambda t: int((t0 + t) * fs)
    mean = lambda a, b: 10 * np.log10(np.mean(10 ** (e[at(a):at(b)] / 10)))
    mark = mean(MARK + .02, MARK + .09)
    floor = mean(MARK + .2, MARK + .28) - mark
    out = []
    for s, on, off in build(C)[1]:
        # SEG の後ろに区間を足しても、足す前の録音を読めるように、録ったときに無かった区間を飛ばす
        if late and not any(abs(t - off) < 1e-6 for t, d in late):
            continue
        top = mark if len(s) == 7 else mean(on + .03, off - .005)
        # 書き込みからキーオフまでの遅れは、録音ごとにずれる。1 dB 下がった所を 0 とする
        v = e[at(off + (.002 if len(s) == 7 else -.003)):at(off + WATCH - .01)] - top
        reach = lambda d: next((k for k in range(len(v)) if v[k] < -d), None)
        k0, k6, k24 = reach(1), reach(6), reach(24)
        fall = lambda t: mean(off + t - .004, off + t + .004) - top
        rate = -18000 / (1000 * (k24 - k6) / fs) if k24 and k24 > k6 else None
        out.append((s, top - mark, [fall(t) for t in (.01, .04, .35)], 1000 * (k24 - k0) / fs if k24 else None, rate,
                    P.on_time(late, on - .05, off + WATCH - .01)))
    return out, floor, (x, fs, late)


def head(s):
    if len(s) == 6:
        return f'   C2：RR {s[0]:2}・リバーブ {s[1]}・15h b0 = {s[2]}・KS {s[3]}・C0h b3 = {s[4]}・EG シフト {s[5]}：'
    if len(s) == 7:
        return f'   C2：キーオンのまま、D1R {s[0]}・D2R {s[1]}・D1L {s[2]}・リバーブ {s[3]}・15h b0 = {s[4]}・RR {s[5]}：'
    return '   M1：RR 11・リバーブ 3、' + '・'.join(f'{NAME[o]} は RR {v}' for o, v in s[0].items()) + f'、C0h b3 は M1 {s[1]}・C2 {s[2]}：'


def cell(top, fall, t24, rate):
    return (f'{top:5.1f} dB、' + ' '.join(f'{v:6.1f}' for v in fall)
            + (f'、-24 dB まで {t24:5.1f} ms' if t24 else '、-24 dB に届かない') + (f'、{rate:.0f} dB/秒' if rate else ''))


def judge(C, path):
    out, floor, about = look(C, path)
    print(P.about(path, *about) + f'、鳴っていない所 {floor:.1f} dB')
    print('   鳴っている間の大きさ（目印の音が 0 dB）、キーオフの 10・40・350 ms 後の下がり方 dB')
    for s, *v, ok in out:
        print(head(s) + cell(*v) + ('' if ok else '  遅れ'))


def tally(C, paths):
    got, dropped = {}, 0
    for path in paths:
        out, floor, (x, fs, late) = look(C, path)
        for i, (s, *v, ok) in enumerate(out):
            if ok:
                got.setdefault(i, []).append(v)
            else:
                dropped += 1
    print(f'録音 {len(paths)} 本、遅れで外した区間 {dropped}')
    print('   キーオフの 10・40・350 ms 後の下がり方 dB、-24 dB に届くまで ms')
    for i, s in enumerate(SEG):
        g = got.get(i, [])
        span = lambda a: f'{min(a):.1f}' if max(a) - min(a) < .05 else f'{min(a):.1f}〜{max(a):.1f}'
        if g:
            t24 = [v[2] for v in g if v[2]]
            print(head(s) + ' / '.join(span([v[1][k] for v in g]) for k in range(3)) + '、' + (span(t24) + ' ms' if t24 else '届かない') + f'（{len(g)} 本）')


class Song:
    name, file, model_gain = 'rel', __file__, 4
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, ['opz'])
