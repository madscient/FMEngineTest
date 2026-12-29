"""OPL 系のビブラートが、F ナンバーの下位の端数を捨てるかを実機で測る。

    py oplvib.py plan CHIP                         書き込みの列を出す（CHIP は y8950・opl2・opl・opl3・opl4）
    py oplvib.py model CHIP SIM DIR [--takes 3]    模型に同じ書き込みを流す（SIM は pgref/ymfmsim.cpp を組んだ exe）
    py oplvib.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける。
                                                   RE1 のマザーは --port "RE1:デスクリプション"
    py oplvib.py show CHIP WAV ...                 録音 1 本ずつの、音ごとの 8 つの段
    py oplvib.py tally CHIP DIR                    DIR の録音をまとめ、書き込みの遅れなかった音だけで数える

ビブラートは、8192 標本を 8 つの段に分け、F ナンバーに 1・1/2・0・-1/2・-1・-1/2・0・1/2 倍の深さを足す。深さは F ナンバーの上位
3 ビット d で決まり、BDh の b6 が 0 なら半分になる。d に半端が出たときに、端数のまま足す（keep）か、捨てる（cut）かを見る。
d = 1 で BDh の b6 = 0 なら、cut ではビブラートが全く掛からない。F ナンバーが 1019 の音では、足した値が 10 ビットを超えたときに、
0 の側へ折り返すかも見る。

キャリアだけの正弦波を d = 1〜7 × BDh の b6 = 0・1 で鳴らし、段ごとの周波数のずれを F ナンバーの単位で出す。段の切れ目の時刻は、
深さの大きい音から決めて、全部の音に使う（全く掛からない音からは決められないため）。

鳴らす部分は pgstop.py と共通。
"""
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

LEN = 8192                               # LFO の 1 周の標本数
SCALE = np.array([1, .5, 0, -.5, -1, -.5, 0, .5])
HOLD = .74                               # 1 つの音の長さ（秒）。LFO の 4 周分より少し長い
WIDTH = .004                             # 段の切れ目の、使わない長さ（秒）
CHIPS = ('y8950', 'opl2', 'opl', 'opl3', 'opl4')

# (d, F ナンバー, オクターブ, BDh の b6, ビブラートを掛けるか)。d は F ナンバーの上位 3 ビット
NOTES = [(7, 943, 5, 1, 1), (7, 943, 5, 1, 0)] + [(d, f, b, deep, 1) for deep in (0, 1)
         for d, f, b in ((1, 131, 7), (2, 263, 7), (3, 389, 6), (4, 521, 6), (5, 655, 6), (6, 773, 5), (7, 943, 5))] + [(1, 251, 7, 0, 1), (1, 131, 7, 0, 0), (7, 1019, 5, 1, 1)]


def rate(C):
    return C.f1 * 2 ** 20 / (C.fnum * 2 ** C.block)


def hz(C, block, fnum):
    return 2 * fnum * 2 ** block * rate(C) / 2 ** 20       # 倍率は 2


def expect(d, deep, vib, how):
    """段ごとの、F ナンバーに足す値の見込み"""
    v = SCALE * d * (1 if deep else .5) * vib
    return v if how == 'keep' else np.trunc(v)


def build(C):
    """(時刻, 番地, 値) の列と、区間 [(音, 鳴り始め, 離す)]"""
    ev, seg = [], []

    def put(at, regs):
        for r, v in regs:
            ev.append((at, r, v))
            at += STEP
        return at

    put(.05, C.init())
    put(MARK, C.key(0, True))
    put(MARK + .1, C.key(0, False))
    t = MARK + .25
    for note in NOTES:
        d, fnum, block, deep, vib = note
        assert fnum >> 7 == d
        on = put(t, [(0xBD, deep << 6), (0x23, vib << 6 | 0x22), (0xA0, fnum & 255), (0xB0, 0x20 | block << 2 | fnum >> 8)])
        put(on + HOLD, [(0xB0, block << 2 | fnum >> 8)])
        seg.append((note, on, on + HOLD))
        t = on + HOLD + .05
    put(t, [(0xBD, 0)])
    return ev, seg, t + .1


# ---- 測る

def phase(x, fs, a, b, f):
    """[a, b) 秒の、f からずれた分の位相（周）。録音の全標本"""
    w = np.hanning(int(.003 * fs))
    m, i, j = len(w), int(a * fs), int(b * fs)
    n = np.arange(i - m, j + m)
    z = np.convolve(x[i - m:j + m] * np.exp(-2j * np.pi * f * n / fs), w / w.sum(), 'same')[m:-m]
    return n[m:-m] / fs, np.unwrap(np.angle(z)) / (2 * np.pi)


def steps(t, p, edge, period):
    """段の切れ目を edge に置いたときの、段ごとの周波数のずれ（Hz）と、残り（周）。段の中の位相を直線で当てる"""
    u = (t - edge) / (period / 8)
    k, inside = np.floor(u).astype(int), (u % 1) * period / 8
    ok = (inside > WIDTH) & (inside < period / 8 - WIDTH)
    use = [q for q in np.unique(k) if (ok & (k == q)).sum() > .8 * (period / 8 - 2 * WIDTH) / (t[1] - t[0])]
    val, err = [[] for _ in range(8)], []
    for q in use:
        m = ok & (k == q)
        c = np.polyfit(t[m] - t[m].mean(), p[m], 1)
        val[q % 8].append(c[0])
        err.append((p[m] - np.polyval(c, t[m] - t[m].mean())).std())
    return np.array([np.mean(v) if v else np.nan for v in val]), np.sqrt(np.mean(np.square(err)))


def look(C, path):
    """[(音, 段ごとの F ナンバーのずれ, 残り, 遅れが無いか)] と、見出し"""
    x, fs, t0, late = P.read(path)
    seg, period = build(C)[1], LEN / rate(C)
    tone = [phase(x, fs, t0 + on + .02, t0 + off - .01, hz(C, note[2], note[1])) for note, on, off in seg]
    # 切れ目は、BDh の b6 = 1 で d が 5 以上の音の、当てはめの残りが最も小さくなる所
    deep = [k for k, (note, *_) in enumerate(seg) if note[4] and note[3] and note[0] >= 5]
    want = expect(1, 1, 1, 'keep')

    def cost(edge):
        s = 0
        for k in deep:
            v, e = steps(*tone[k], edge, period)
            v = v - v.mean()
            s += (e * 100) ** 2 + 1 - v @ want / np.sqrt((v @ v) * (want @ want) + 1e-12)
        return s
    grid = np.arange(0, period, .004)
    edge = min(grid, key=cost)
    edge = min(edge + np.arange(-.005, .005, .0005), key=cost)
    out = []
    for (note, on, off), (t, p) in zip(seg, tone):
        v, e = steps(t, p, edge, period)
        # 鳴らした高さは、深さ 0 の 2 つの段から決める
        base = (v[2] + v[6]) / 2
        out.append((note, (v - base) / hz(C, note[2], 1), e, P.on_time(late, on - 5 * STEP, off + .001), 1e6 * base / hz(C, note[2], note[1])))
    return out, P.about(path, x, fs, late) + f'、段の切れ目 {1000 * edge:.1f} ms'


def name(note):
    d, fnum, block, deep, vib = note
    return f'd = {d}、F {fnum:4}、BDh b6 = {deep}' + ('' if vib else '、掛けない')


def verdict(v, note):
    d, fnum, block, deep, vib = note
    over = fnum + expect(d, deep, vib, 'cut') > 1023       # 足した値が 10 ビットに入らない段は、別に見る
    r = {how: np.abs(v - expect(d, deep, vib, how))[~over].max() < .2 for how in ('keep', 'cut')}
    if np.array_equal(expect(d, deep, vib, 'keep'), expect(d, deep, vib, 'cut')):
        got = '（端数は出ない）' if r['cut'] else 'どちらでもない'
    else:
        got = {(True, False): '端数のまま足す', (False, True): '端数を捨てる'}.get((r['keep'], r['cut']), 'どちらでもない')
    if over.any():
        got += '。10 ビットを超えた段は、' + ('そのまま高くなる' if np.abs(v - expect(d, deep, vib, 'cut'))[over].max() < .6 else '高くならない')
    return got


def judge(C, path):
    out, head = look(C, path)
    print(head)
    for note, v, e, ok, ppm in out:
        print(f'   {name(note)}：' + ' '.join(f'{q:+6.2f}' for q in v) + f'  残り {360 * e:.1f} 度、高さ {ppm:+.0f} ppm  {verdict(v, note)}' + ('' if ok else '  遅れ'))


def tally(C, paths):
    got, dropped = {}, 0
    for path in paths:
        for k, (note, v, e, ok, ppm) in enumerate(look(C, path)[0]):
            dropped += not ok
            if ok:
                got.setdefault(k, []).append(v)
    print(f'録音 {len(paths)} 本、遅れで外した音 {dropped}')
    print('   F ナンバーに足された値（8 つの段。録音の平均）')
    for k, note in enumerate(NOTES):
        if k in got:
            V = np.array(got[k])
            print(f'   {name(note)}：' + ' '.join(f'{q:+6.2f}' for q in V.mean(axis=0)) + f'  録音ごとの幅 {np.ptp(V, axis=0).max():.2f}（{len(V)} 本）  '
                  + ' / '.join(sorted({verdict(v, note) for v in V})))


class Song:
    name, file, model_gain = 'oplvib', __file__, 4
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, CHIPS)
