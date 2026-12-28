"""YM2414 のリバーブ（途中から消え方が変わる機能）の、opzrel.py で見なかった所を実機で測る。

    py opzrev.py plan opz                       書き込みの列を出す
    py opzrev.py model opz YMFMSIM DIR          ymfm に同じ書き込みを流し、測る（YMFMSIM は pgref/ymfmsim.cpp を組んだ exe）
    py opzrev.py take opz DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける
    py opzrev.py show opz WAV ...               録音 1 本ずつの、区間ごとの測定値
    py opzrev.py tally opz DIR                  DIR の録音をまとめ、書き込みの遅れなかった区間だけで数える

3520Hz の正弦波を最大の大きさで 0.1 秒鳴らし、キーオフした後の下がり方を見る（opzrel.py と同じ測り方）。

速い：リバーブの速さがリリースより速いとき。リバーブの速さに切り替わるなら、−12 dB から急に消える。遅い方を選ぶなら、同じ速さで下がり続ける。
キーを押したままの減衰でも同じことを見る。
速さ：リバーブ 1・2・4〜7 の、切り替わった後の傾き。
C2：M1 を鳴らし、リバーブの途中で C2 だけを鳴らし直す。C2 の大きさを毎回見る作りなら、M1 は元の速さで消える。切り替わったことを
覚えている作りなら、遅いまま残る。
シフト：リバーブの途中で EG シフトを 0 から 1 に書き換える。大きさは半分の −6 dB に戻る。毎回見る作りなら、−12 dB まで元の速さで下がる。
15h = 3：チャンネル 7・8 の M1・C1 と M2・C2 を分けるモード（YM2414-LLE による）。28h の b7 で、どちらの半分のキーコードを書くかを選ぶか、
C1 のリバーブを C1 と C2 のどちらの大きさで決めるか、アルゴリズム 7 でも M1 の音が出なくなるかを見る。

鳴らす部分は pgstop.py と共通。
"""
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

ON, WATCH = .1, .4
M1, M2, C1, C2 = 0, 8, 16, 24
CH = P.OPZ.CH[1]                        # 15h = 3 で分かれるチャンネル
NOTE, LOW = 0x4A, 0x3A                  # 3520Hz と、1 オクターブ下
F = 8 * P.OPM.f1
QUIET = 0x7F


def new(rev, sel=0, shift=0):
    """C0h の b5 = 1 の書き込みの値"""
    return shift << 6 | 0x20 | sel << 3 | rev


def one(rr, rev, ks=0, sel=0):
    return [(0xC0 + C2, new(rev, sel)), (0x80 + C2, ks << 6 | 0x1F), (0xE0 + C2, rr)]


def held(d1r, rev):
    return [(0xC0 + C2, new(rev)), (0x80 + C2, 0x9F), (0xA0 + C2, d1r), (0xE0 + C2, 0xFF)]


def four(c, rr, heard=M1):
    """heard だけを RR 11・リバーブ 3 で鳴らす。ほかの 3 つは、大きさだけを rr で決めて聞こえなくする"""
    return ([(0x60 + c + C2, QUIET), (0x40 + c + heard, 0x08), (0x60 + c + heard, P.TL), (0xC0 + c + heard, new(3)), (0xE0 + c + heard, 11)]
            + [(0xE0 + c + o, v) for o, v in rr.items()])


ALL = (0x08, 0x78)
EVEN = {M2: 11, C1: 11, C2: 11}
FAST = (50, 100, 130, 150, 200)
# (見ること, 名前, 用意, 鳴らす, キーオフ（None は押したまま）, [(キーオフからの秒, 書き込み)], 読む時刻 ms)
SEG = [
    ('速い', 'RR 5・リバーブ 0', one(5, 0, 2), P.OPZ.key(0, 1), 1, [], FAST),
    ('速い', 'RR 5・リバーブ 7', one(5, 7, 2), P.OPZ.key(0, 1), 1, [], FAST),
    ('速い', 'RR 5・リバーブ 7・C0h b3 = 1', one(5, 7, 2, 1), P.OPZ.key(0, 1), 1, [], FAST),
    ('速い', '押したまま、D1R 11・リバーブ 0', held(11, 0), P.OPZ.key(0, 1), 0, [], FAST),
    ('速い', '押したまま、D1R 11・リバーブ 7', held(11, 7), P.OPZ.key(0, 1), 0, [], FAST),
] + [('速さ', f'RR 11・リバーブ {n}', one(11, n), P.OPZ.key(0, 1), 1, [], (40, 100, 200, 350)) for n in (1, 2, 3, 4, 5, 6, 7)] + [
    ('C2', '4 つを離したまま', four(0, EVEN), [ALL], 1, [], (90, 110, 130, 160, 350)),
    ('C2', '100 ms 後に C2 だけを鳴らす', four(0, EVEN), [ALL], 1, [(.1, [(0x08, 0x40)])], (90, 110, 130, 160, 350)),
    ('C2', '100 ms 後に M1 以外を鳴らす', four(0, EVEN), [ALL], 1, [(.1, [(0x08, 0x70)])], (90, 110, 130, 160, 350)),
    ('シフト', '0 のまま', one(11, 3), P.OPZ.key(0, 1), 1, [], (90, 110, 130, 160, 350)),
    ('シフト', '100 ms 後に 0 → 1', one(11, 3), P.OPZ.key(0, 1), 1, [(.1, [(0xC0 + C2, new(3, 0, 1))])], (90, 110, 130, 160, 350)),
] + [('15h = 3', f'15h = {m}、C1（RR 11・リバーブ 3）を鳴らす。C2 は RR {b}', four(CH, {M1: 11, M2: b, C2: b}, C1) + [(0x15, m)], [(0x08, 0x78 | CH)], 1,
      [(.35, [(0x15, 1)])], (10, 40, 100, 200, 340)) for m in (1, 3) for b in (15, 1)]
# (15h, 2Fh に書く値, C2 と一緒に鳴らすオペレータ)。そのオペレータは C2 より 6 dB 大きい。書く前はどちらも 3520Hz
SPLIT = [(1, LOW, C1), (1, 0x80 | LOW, C1), (3, LOW, C1), (3, 0x80 | LOW, C1), (1, NOTE, M1), (3, NOTE, M1)]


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
    for i, (kind, name, first, on, release, later, reads) in enumerate(SEG):
        # 前の区間の音を消してから、この区間で変える所を元に戻す
        back = [(0xA0 + C2, 0), (0x80 + C2, 0x1F), (0xC0 + M1, 0x20), (0xC0 + CH + C1, 0x20)]
        if kind in ('速い', '速さ', 'シフト'):
            back += [(0x60 + M1, QUIET), (0x60 + C2, P.TL)]
        t = put(t, back + first) + .02
        put(t, on)
        off = t
        if release:
            off = t + ON
            put(off, [(0x08, on[0][1] & 7)])
        for at, regs in later:
            put(off + at, regs)
        seg.append((i, t, off))
        c = on[0][1] & 7
        t = put(off + WATCH, [(0x08, c)] + [(0xC0 + c + o, 0x20) for o in (M1, C2)] + [(0xE0 + c + o, 15) for o in (M1, M2, C1, C2)]) + .03
    t = put(t, [(0x40 + CH + o, 0x08) for o in (M1, C1, C2)] + [(0x60 + CH + C2, P.TL + 8)] + [(0xC0 + CH + C1, 0x20)])
    for k, (m, v, o) in enumerate(SPLIT):
        t = put(t, [(0x60 + CH + M1, P.TL if o == M1 else QUIET), (0x60 + CH + C1, P.TL if o == C1 else QUIET), (0x15, m), (0x28 + CH, v), (0x08, 0x78 | CH)]) + .02
        seg.append((len(SEG) + k, t, t + .15))
        t = put(t + .15, [(0x08, CH), (0x15, 1), (0x28 + CH, NOTE)]) + .03
    ev.sort(key=lambda e: e[0])
    return ev, seg, t


def envelope(x, fs):
    """1 ms の実効値（dBFS）。3520Hz のまわりだけ"""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / fs)
    X[(f < 2000) | (f > 5000)] = 0
    y = np.fft.irfft(X, len(x))
    w = int(fs * 1e-3)
    return 10 * np.log10(2 * np.convolve(y ** 2, np.ones(w) / w, 'same') + 1e-12)


def look(C, path):
    """[(区間の番号, 測った値の列, 遅れが無いか)]。値は、目印の音を 0 dB とした大きさ。SPLIT の区間は 1760Hz と 3520Hz の大きさ"""
    x, fs, t0, late = P.read(path)
    e = envelope(x, fs)
    at = lambda t: int((t0 + t) * fs)
    mean = lambda a, b: 10 * np.log10(np.mean(10 ** (e[at(a):at(b)] / 10)))
    mark = mean(MARK + .02, MARK + .09)

    def tone(a, b, f):
        i, j = at(a), at(b)
        w = np.hanning(j - i)
        return 20 * np.log10(2 * abs(np.sum(w * x[i:j] * np.exp(-2j * np.pi * f * np.arange(i, j) / fs))) / w.sum() + 1e-9) - mark

    out = []
    for i, on, off in build(C)[1]:
        if i < len(SEG):
            v = [mean(off + r / 1000 - .004, off + r / 1000 + .004) - mark for r in SEG[i][6]]
            ok = P.on_time(late, on - .08, off + WATCH - .01)
        else:
            v = [tone(on, off - .01, F / 2), tone(on, off - .01, F)]
            ok = P.on_time(late, on - .03, off)
        out.append((i, v, ok))
    return out, mean(MARK + .2, MARK + .28) - mark, (x, fs, late)


def head(i):
    if i < len(SEG):
        kind, name, *_, reads = SEG[i]
        return f'   {kind}：{name}。{"・".join(map(str, reads))} ms 後：'
    m, v, o = SPLIT[i - len(SEG)]
    return f'   15h = {m}、2Fh に {v:02X}h。1760・3520 Hz（{"M1" if o == M1 else "C1"} は 0 dB、C2 は −6 dB で鳴る）：'


def judge(C, path):
    out, floor, about = look(C, path)
    print(P.about(path, *about) + f'、鳴っていない所 {floor:.1f} dB')
    for i, v, ok in out:
        print(head(i) + ' '.join(f'{a:6.1f}' for a in v) + ('' if ok else '  遅れ'))


def tally(C, paths):
    got, dropped = {}, 0
    for path in paths:
        for i, v, ok in look(C, path)[0]:
            if ok:
                got.setdefault(i, []).append(v)
            else:
                dropped += 1
    print(f'録音 {len(paths)} 本、遅れで外した区間 {dropped}')
    span = lambda a: f'{min(a):.1f}' if max(a) - min(a) < .05 else f'{min(a):.1f}〜{max(a):.1f}'
    for i, g in sorted(got.items()):
        print(head(i) + ' / '.join(span([v[k] for v in g]) for k in range(len(g[0]))) + f'（{len(g)} 本）')


class Song:
    name, file, model_gain = 'rev', __file__, 4
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, ['opz'])
