"""キーを打ち直したときのエンベロープの始まりと、YM2414 だけの機能のビットを、OPM・OPP・OPZ の実機で測る。

    py rekey.py plan CHIP                       書き込みの列を出す
    py rekey.py model CHIP YMFMSIM DIR          ymfm に同じ書き込みを流し、測る（YMFMSIM は pgref/ymfmsim.cpp を組んだ exe）
    py rekey.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける
    py rekey.py show CHIP WAV ...               録音 1 本ずつの、区間ごとの測定値
    py rekey.py tally CHIP DIR                  DIR の録音をまとめ、書き込みの遅れなかった区間だけで数える

打ち直し：3520Hz の正弦波を最大の大きさで 60 ms 鳴らし、RR 8 で離し、途中で打ち直す。打ち直した所から大きくなるだけ
（続きから）か、一度 -60 dB の近くまで落ちてから大きくなる（ダンプ）かを見る。AR 31 はどちらでも一度に最大になるので、対照。
打ち直さない区間は、離した後の下がり方の対照。4 つのオペレータを 1 つずつ見る。

機能のビット：15h の b0 を立ててから、YM2414 なら別のレジスタになる書き方で書き、音の高さを見る。
  80h の b5 = 1  YM2414 は固定周波数。ほかは変わらない
  40h に 90h     YM2414 は波形だけが変わる。ほかは DT1 1・MUL 0 になり、4 オクターブ下がる
  C0h に 60h     YM2414 は EG シフト。ほかは DT2 1 になり、6 半音上がる
  E0h に 00h     RR 0 で離す。YM2414 は速さ 11 で消える。ほかはほとんど下がらない
  09h・01h に 08h  位相を 0 に戻し続けるビット。09h で音が消えれば OPP か OPZ、01h で消えれば OPM。載っている石の確かめ

鳴らす部分は pgstop.py と共通。
"""
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

ON, WATCH = .06, .06
NAME = {0: 'M1', 8: 'M2', 16: 'C1', 24: 'C2'}
# 番地の順（M1・M2・C1・C2）の、08h のビット。YM2414 だけ b4 と b5 が逆（konmap.py）
KEYBIT = {0: 0x08, 8: 0x20, 16: 0x10, 24: 0x40}
KEYBIT_OPZ = {0: 0x08, 8: 0x10, 16: 0x20, 24: 0x40}
C2 = 24
# (オペレータ, 打ち直すときの AR、離してから打ち直すまで ms)。AR が None なら打ち直さない
RE = [(C2, None, 40)] + [(C2, ar, w) for w in (20, 80) for ar in (31, 24, 20, 16) if (ar, w) != (24, 80)] + [(o, 20, 40) for o in (0, 8, 16, 24)]
BITS = [('そのまま', None), ('80h b5', (0x80 + C2, 0x3F)), ('40h = 90h', (0x40 + C2, 0x90)), ('C0h = 60h', (0xC0 + C2, 0x60)), ('RR 0', (0xE0 + C2, 0x00)), ('09h = 08h', (0x09, 0x08)), ('01h = 08h', (0x01, 0x08))]
BACK = {'80h b5': [(0x80 + C2, 0x1F)], '40h = 90h': [(0x40 + C2, 0x80), (0x40 + C2, 0x08)], 'C0h = 60h': [(0xC0 + C2, 0x20), (0xC0 + C2, 0x00)], 'RR 0': [(0xE0 + C2, 0x0F)], '09h = 08h': [(0x09, 0)], '01h = 08h': [(0x01, 0)]}


def build(C):
    ev, seg, t = [], [], .02
    bit = KEYBIT_OPZ if C is P.OPZ else KEYBIT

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
    last = C2
    for op, ar, wait in RE:
        if op != last:
            t = put(t, [(0x60 + last, 0x7F), (0x60 + op, P.TL), (0x40 + op, 0x08), (0xE0 + last, 0x0F)])
            last = op
        t = put(t, [(0x80 + op, 0x1F), (0xE0 + op, 0x08)]) + .01
        on = t
        off = on + ON
        put(on, [(0x08, bit[op])])
        put(off, [(0x08, 0)])
        if ar is not None:
            put(off + .004, [(0x80 + op, ar)])
        again = off + wait * 1e-3
        if ar is not None:
            put(again, [(0x08, bit[op])])
        seg.append(('re', op, ar, wait, on, off, again))
        t = put(again + WATCH, [(0xE0 + op, 0x0F), (0x08, 0)]) + .04
    if last != C2:
        t = put(t, [(0x60 + last, 0x7F), (0x60 + C2, P.TL)])
    t = put(t, [(0x15, 1), (0x80 + C2, 0x1F), (0xE0 + C2, 0x0F)]) + .01
    for name, w in BITS:
        t = put(t, [w] if w else []) + .01
        on, off = t, t + .1
        put(on, C.key(0, True))
        put(off, C.key(0, False))
        seg.append(('bit', name, on, off))
        t = put(off + .1, BACK.get(name, [])) + .03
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


def pitch(x, fs, a, b):
    """いちばん大きい成分の周波数"""
    y = x[int(a * fs):int(b * fs)]
    X = np.abs(np.fft.rfft(y * np.hanning(len(y)), 1 << 17))
    f = np.fft.rfftfreq(1 << 17, 1 / fs)
    X[f < 60] = 0
    return f[int(np.argmax(X))]


def look(C, path):
    x, fs, t0, late = P.read(path)
    e = envelope(x, fs)
    wide = 10 * np.log10(2 * np.convolve(x ** 2, np.ones(480) / 480, 'same') + 1e-12)
    at = lambda t: int((t0 + t) * fs)
    mean = lambda v, a, b: 10 * np.log10(np.mean(10 ** (v[at(a):at(b)] / 10)))
    mark = mean(e, MARK + .02, MARK + .09)
    floor = mean(e, MARK + .2, MARK + .28) - mark
    out = []
    for s in build(C)[1]:
        if s[0] == 're':
            kind, op, ar, wait, on, off, again = s
            top = mean(e, on + .02, off - .005)
            heard = top - mark
            v = e[at(again - .003):at(again + WATCH - .003)] - top
            k0 = int(.003 * fs)
            before = np.mean(v[:int(.002 * fs)])
            low = v[k0:k0 + int(.015 * fs)].min()
            up = next((i for i in range(k0, len(v)) if v[i] > -1), None)
            val = (before, low, 1000 * (up - k0) / fs if up is not None else None, heard)
            ok = P.on_time(late, on - .03, again + .005)
        else:
            kind, name, on, off = s
            top = mean(wide, on + .02, off - .01)
            val = (pitch(x, fs, t0 + on + .015, t0 + off - .005), mean(wide, off + .05, off + .09) - top, top - mark)
            ok = P.on_time(late, on - .02, off + .09)
        out.append((s, val, ok))
    return out, floor, mark, (x, fs, late)


def head(s):
    if s[0] == 're':
        return f'   {NAME[s[1]]}、離して {s[3]:2} ms、' + (f'AR {s[2]} で打ち直し' if s[2] is not None else '打ち直さない    ') + '：'
    return f'   {s[1]}：'


def verdict(s, val):
    if s[0] != 're':
        return ''
    if val[3] < -10:
        return '鳴っていない'
    if s[2] in (None, 31):
        return ''
    # 1 ms の窓なので、落ちた底は -60 dB より浅く読める
    return 'ダンプ' if val[1] < val[0] - 6 else '続きから' if val[1] > val[0] - 2 else '決まらない'


def judge(C, path):
    out, floor, mark, about = look(C, path)
    print(P.about(path, *about) + f'、目印の音 {mark:.1f} dBFS、鳴っていない所 {floor:.1f} dB')
    for s, val, ok in out:
        if s[0] == 're':
            print(head(s) + f'直前 {val[0]:6.1f} dB、15 ms の間の底 {val[1]:6.1f} dB、-1 dB まで ' + (f'{val[2]:4.1f} ms' if val[2] is not None else '届かない') + f' {verdict(s, val)}' + ('' if ok else '  遅れ'))
        else:
            print(head(s) + f'{val[0]:7.1f} Hz、{val[2]:6.1f} dB、離して 50〜90 ms {val[1]:6.1f} dB' + ('' if ok else '  遅れ'))


def tally(C, paths):
    got, dropped = {}, 0
    takes = [(path, *look(C, path)[:3]) for path in paths]
    # 目印の音が小さく、変調が乗っている録音が出ることがある（README）
    weak = [path for path, out, floor, mark in takes if mark < max(m for *_, m in takes) - 3]
    for path, out, floor, mark in takes:
        for i, (s, val, ok) in enumerate(out if path not in weak else []):
            if ok:
                got.setdefault(i, []).append(val)
            else:
                dropped += 1
    print(f'録音 {len(paths)} 本、遅れで外した区間 {dropped}' + ''.join(f'、{path.name} は目印の音が小さいので外した' for path in weak))
    span = lambda a, d=1: f'{min(a):.{d}f}〜{max(a):.{d}f}'
    for i, s in enumerate(build(C)[1]):
        g = got.get(i, [])
        if not g:
            print(head(s) + '無し')
        elif s[0] == 're':
            up = [v[2] for v in g if v[2] is not None]
            print(head(s) + f'直前 {span([v[0] for v in g])} dB、底 {span([v[1] for v in g])} dB、-1 dB まで {span(up) + " ms" if up else "届かない"}  {" ".join(sorted({verdict(s, v) for v in g}))}（{len(g)} 本）')
        else:
            print(head(s) + f'{span([v[0] for v in g])} Hz、大きさ {span([v[2] for v in g])} dB、離した後 {span([v[1] for v in g])} dB（{len(g)} 本）')


class Song:
    name, file, model_gain = 'rekey', __file__, 4
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, ['opm', 'opp', 'opz'])
