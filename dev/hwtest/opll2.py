"""YM2420（OPLL2）が YM2413 と違う所を、実機で測る。同じ曲を YM2413（対照）と YM2420 に流し、測った値を並べる。

    py opll2.py plan CHIP                          書き込みの列を出す（CHIP は opll か opll2）
    py opll2.py model CHIP SIM DIR [--takes 3]     模型に同じ書き込みを流す（SIM は pgref/ymfmsim.cpp か pgref/opllsim.c を組んだ exe）
    py opll2.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 5] [--re1]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける。
                                                   RE1 のマザーは --port "RE1:デスクリプション"
    py opll2.py show CHIP WAV ...                  録音 1 本ずつの、区間ごとの測定値
    py opll2.py tally CHIP DIR                     DIR の録音をまとめ、書き込みの遅れなかった区間だけで数える
    py opll2.py compare DIR                        DIR にある opll と opll2 の録音を比べ、違う所を出す

曲は次の順。1 本 約 40 秒。値は、頭の目印の音（440Hz、最大の大きさ）を 0 dB とする。
  配置      10h・20h に、両方のチップに同じ生の値を書く。聞こえる音程が、どちらのレジスタの配置で読んだ値かを見る
  途中      鳴っている音の 10h だけを書き、少し後で 20h を書く。10h だけで音程が変わるかを見る
  LFO・音量・EG・音色・リズム    YM2413 と同じかを見る。内蔵の音色とリズムは、倍音と帯域の大きさで比べる
  折り返し  9 音を鳴らして、チャンネルの無い番地（19h〜1Fh・29h〜2Fh・39h〜3Fh）に書く。どの音が変わるかを見る
  番地      08h〜0Dh と 0Fh に FFh を書く。テストレジスタが移っていれば、その番地で音が変わる
  テスト    0Fh のビットを 1 つずつ立てて戻す。AM とビブラートを掛けてゆっくり減衰する音で、前・間・後を比べる

テストの区間は、後の区間に影響が残ってもよいように最後に置く。位相が 0 に戻るのか止まるのかは pgstop.py で測る。
内蔵の音色の中には AM やビブラートの掛かるものがあり、LFO は曲の頭と揃わないので、大きさは録音ごとに少し動く。compare は、
録音ごとの幅が重ならず、離れ方が「許す量 ＋ 幅の平均」を超えたものだけを「違う」と数える。3 本ずつでは内蔵の音色に誤検出が出るので、5 本ずつ録る。

鳴らす部分は pgstop.py と共通。
"""
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

FC = P.OPLL.clock / 72                   # チップの標本化周波数
AM, VIB = FC / (210 * 64), FC / 8192     # YM2413 の LFO の周波数（計算値）
KEY, SUS = 0x10, 0x20
# どの 1 ビットの読み方が違っても、どれかの音程が変わるように選んだ、10h と 20h の下位 4 ビット
RAW = [(0x78, 0xA), (0x7A, 0xB), (0x7D, 7), (0x8F, 7), (0x93, 7), (0x96, 0xE), (0xAA, 0xD), (0xBB, 9), (0xCA, 8), (0xE4, 0xD)]
LATCH = [((4, 0x115), (5, 0x0C9)), ((4, 0x115), (4, 0x1A5))]
CHORD = [150, 185, 220, 290, 325, 360, 395, 430, 465]      # 19h〜1Fh に FFh を書くと、どちらの配置でも音程が 50Hz 以上動く値
DRUM = [('BD', 0x10), ('SD', 0x08), ('TOM', 0x04), ('CY', 0x02), ('HH', 0x01)]
BANDS = [62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
FLOOR = -38                              # これより小さい成分は、雑音として比べない
TOP = -40                                # テストの区間で、周波数を比べる成分の大きさ


def hz(block, fnum):
    return fnum * 2 ** (block - 1) * FC / 2 ** 18


def layout(chip, r1, r2):
    """10h と 20h の生の値の (block, fnum)"""
    return (r2 >> 1 & 7, (r2 & 1) << 8 | r1) if chip == 'opll' else (r1 >> 5, (r1 & 31) << 4 | r2 & 15)


def sine(am=0, vib=0, egt=1, ksr=0, ar=15, dr=0, sl=0, rr=15):
    """ユーザー音色を、変調の無い正弦波にする"""
    return [(0x00, 0x21), (0x01, am << 7 | vib << 6 | egt << 5 | ksr << 4 | 1), (0x02, 0x3F), (0x03, 0), (0x04, 0), (0x05, ar << 4 | dr),
            (0x06, 0x0F), (0x07, sl << 4 | rr)]


# (名前, 音色, 音量, 離すまで, 見る長さ, 離すときの SUS, 見るもの)
EG = [('AR 4', sine(ar=4), 0, .5, .45, 0, 'up'), ('AR 7', sine(ar=7), 0, .2, .18, 0, 'up'),
      ('DR 6', sine(dr=6, sl=15), 0, .6, .58, 0, 'down'), ('DR 8', sine(dr=8, sl=15), 0, .3, .28, 0, 'down'),
      ('DR 6、KSR', sine(ksr=1, dr=6, sl=15), 0, .3, .28, 0, 'down'), ('減衰音の SL 3 の後、RR 7', sine(egt=0, dr=15, sl=3, rr=7), 0, .4, .38, 0, 'down'),
      ('キーオフ、RR 8', sine(rr=8), 0, .1, .3, 0, 'off'), ('キーオフ、RR 8、SUS', sine(rr=8), 0, .1, .7, SUS, 'off'),
      ('キーオフ、減衰音、RR 15', sine(egt=0, rr=15, dr=1, sl=15), 0, .1, .4, 0, 'off')]
TONE = [('変調なし、キャリアが半波', [(0x00, 0x21), (0x01, 0x21), (0x02, 0x3F), (0x03, 0x10), (0x04, 0xF0), (0x05, 0xF0), (0x06, 0x0F), (0x07, 0x0F)]),
        # 前の音でモジュレータは最大の大きさのまま残る。打ち直しで 2 つの位相が揃って 0 に戻るかで、2・3・5 倍の大きさが変わる
        ('変調 TL 10h・FB 0、打ち直し', [(0x00, 0x21), (0x01, 0x21), (0x02, 0x10), (0x03, 0), (0x04, 0xF0), (0x05, 0xF0), (0x06, 0x0F), (0x07, 0x0F)]),
        ('変調 TL 14h・FB 6', [(0x00, 0x21), (0x01, 0x21), (0x02, 0x14), (0x03, 0x06), (0x04, 0xF0), (0x05, 0xF0), (0x06, 0x0F), (0x07, 0x0F)]),
        ('変調 MUL 4・KSL 2・半波・FB 2', [(0x00, 0x24), (0x01, 0x22), (0x02, 0x90), (0x03, 0x4A), (0x04, 0xF0), (0x05, 0xF0), (0x06, 0x0F), (0x07, 0x0F)])]


def build(C):
    """(時刻, 番地, 値) の列と、区間 [(種類, 名前, 始まり, 終わり, その区間で使う値)]"""
    ev, seg = [], []

    def put(at, regs):
        for r, v in regs:
            ev.append((at, r, v))
            at += STEP
        return at

    quiet = [w for c in range(1, 9) for w in C.pitch(c, 0, 0) + [(0x30 + c, 0x0F)]]
    assert put(.02, C.init() + quiet) < MARK - .02
    put(MARK, C.key(0, True))
    put(MARK + .1, C.key(0, False))
    t = MARK + .25

    for r1, r2 in RAW:
        on = put(t, [(0x10, r1), (0x20, KEY | r2)])
        put(on + .16, [(0x20, r2)])
        seg.append(('配置', f'10h = {r1:02X}h、20h = {KEY | r2:02X}h', t, on + .16, (on, r1, r2)))
        t = on + .20
    for a, b in LATCH:
        on = put(t, C.pitch(0, *a, KEY))
        put(on + .15, C.pitch(0, *b, KEY)[:1])
        put(on + .30, C.pitch(0, *b, KEY)[1:])
        put(on + .45, C.pitch(0, *b))
        seg.append(('途中', f'オクターブ {a[0]}・F {a[1]:03X}h → オクターブ {b[0]}・F {b[1]:03X}h', t, on + .45, (on, a, b)))
        t = on + .50

    t = put(t, sine(am=1, vib=1)) + .01
    on = put(t, C.pitch(0, 4, 460, KEY))
    put(on + 1.45, C.pitch(0, 4, 460))
    seg.append(('LFO', 'AM とビブラート', t, on + 1.45, (on, on + 1.45)))
    t = on + 1.5

    t = put(t, sine()) + .01
    on = put(t, C.pitch(0, 5, 290, KEY))
    for v in range(16):
        ev.append((on + .05 * v, 0x30, v))
    put(on + .80, C.pitch(0, 5, 290) + [(0x30, 0)])
    seg.append(('音量', '30h = 00h〜0Fh', t, on + .80, on))
    t = on + .85

    for name, regs, vol, hold, watch, sus, what in EG:
        t = put(t, regs + [(0x30, vol)]) + .01
        on = put(t, C.pitch(0, 5, 290, KEY | sus))
        put(on + hold, C.pitch(0, 5, 290, sus)[1:])
        end = on + (hold if what == 'off' else 0) + watch
        seg.append(('EG', name, t, end, (on - STEP, on + hold, end, what)))
        t = put(max(end, on + hold) + .01, [(0x07, 0x0F)] + C.pitch(0, 5, 290)[1:]) + .02

    for name, regs in TONE:
        t = put(t, regs) + .01
        on = put(t, C.pitch(0, 4, 290, KEY))
        put(on + .15, C.pitch(0, 4, 290)[1:])
        seg.append(('音色', name, t, on + .15, (on, ((.02, .13),))))
        t = on + .19
    for i in range(1, 16):
        on = put(t, [(0x30, i << 4)] + C.pitch(0, 4, 290, KEY))
        put(on + .32, C.pitch(0, 4, 290)[1:])
        seg.append(('内蔵の音色', f'{i:2}', t, on + .32, (on, ((.02, .12), (.20, .31)))))
        t = on + .42

    t = put(t, C.pitch(0, 0, 0) + [(0x30, 0x0F), (0x36, 0), (0x37, 0), (0x38, 0)] + C.pitch(6, 2, 0x120) + C.pitch(7, 2, 0x150) + C.pitch(8, 0, 0x1C0) + [(0x0E, 0x20)]) + .05
    for name, bit in DRUM:
        put(t, [(0x0E, 0x20 | bit)])
        put(t + .25, [(0x0E, 0x20)])
        seg.append(('リズム', name, t, t + .25, t))
        t += .30
    t = put(t, [(0x0E, 0)] + sine()) + .02

    for base, v in ((0x39, 0x0F), (0x29, 0), (0x19, 0xFF)):
        start = t
        t = put(t, [w for c in range(9) for w in [(0x30 + c, 3)] + C.pitch(c, 4, CHORD[c], KEY)]) + .02
        first = t
        for k in range(7):
            ev.append((first + .08 * (k + 1), base + k, v))
        t = first + .08 * 8 + .01
        seg.append(('折り返し', f'{base:02X}h〜{base + 6:02X}h に {v:02X}h', start, t, (first, base)))
        t = put(t, [w for c in range(9) for w in C.pitch(c, 4, CHORD[c])[1:]]) + .02
    t = put(t, C.pitch(0, 0, 0) + quiet)

    t = put(t, sine(dr=15, sl=3) + [(0x30, 3)]) + .01
    for r in (0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0F):
        on = put(t, C.pitch(0, 4, 460, KEY))
        a, b = on + .16, on + .30
        ev += [(a, r, 0xFF), (b, r, 0)]
        put(b + .15, C.pitch(0, 4, 460)[1:])
        seg.append(('番地', f'{r:02X}h = FFh', t, b + .15, (on, a, b)))
        t = b + .20

    t = put(t, sine(am=1, vib=1, egt=0, dr=3, sl=15) + [(0x30, 3)]) + .01
    for v in (0, 1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80):
        on = put(t, C.pitch(0, 4, 460, KEY))
        a, b = on + .35, on + .73
        ev += [(a, 0x0F, v), (b, 0x0F, 0)]
        put(b + .35, C.pitch(0, 4, 460)[1:])
        seg.append(('テスト', f'0Fh = {v:02X}h', t, b + .35, (on, a, b)))
        t = b + .41
    t = put(t, [(0x0F, 0), (0x30, 0)] + sine())
    ev.sort(key=lambda e: e[0])
    return ev, seg, t


# ---- 測る

def amps(x, fs, a, b, freqs):
    """[a, b) 秒にある、freqs の成分の大きさ（dB）"""
    i, j = int(a * fs), int(b * fs)
    w = np.hanning(j - i)
    y = (x[i:j] - x[i:j].mean()) * w
    e = np.exp(-2j * np.pi * np.outer(freqs, np.arange(j - i) / fs))
    return 20 * np.log10(2 * np.abs(e @ y) / w.sum() + 1e-7)


def pitch(x, fs, a, b):
    """[a, b) 秒の、いちばん大きい成分の周波数"""
    i, j = int(a * fs), int(b * fs)
    n = 1 << 18
    X = np.abs(np.fft.rfft((x[i:j] - x[i:j].mean()) * np.hanning(j - i), n))
    X[:int(100 * n / fs)] = 0
    k = int(np.argmax(X))
    p, q, r = np.log(X[k - 1:k + 2] + 1e-12)
    return (k + (p - r) / (2 * (p - 2 * q + r))) * fs / n


def track(x, fs, a, b, f, width):
    """[a, b) 秒の、f のまわりの大きさ（dB）と位相（周）を 1 ms ごとに"""
    w = np.hanning(int(width * fs))
    m = len(w)
    i, j = int(a * fs) - m, int(b * fs) + m
    z = 2 * np.convolve(x[i:j] * np.exp(-2j * np.pi * f * np.arange(i, j) / fs), w / w.sum(), 'same')[m:-m]
    z = z[::fs // 1000]
    return int(a * fs) / fs + np.arange(len(z)) / 1000, 20 * np.log10(np.abs(z) + 1e-7), np.unwrap(np.angle(z)) / (2 * np.pi)


def wave_fit(t, y, f, slope):
    """y を、直流・傾き・f とその 3 倍（三角波の分）で当てる。(中央の値, 傾き, 基本波の大きさ, 位相（度）, 残差)"""
    u = 2 * np.pi * f * t
    tc = t - t.mean()
    A = np.stack([np.ones_like(t), np.cos(u), np.sin(u), np.cos(3 * u), np.sin(3 * u)] + [tc] * slope, axis=1)
    c, *_ = np.linalg.lstsq(A, y, rcond=None)
    return c[0], c[5] if slope else 0., np.hypot(c[1], c[2]), np.degrees(np.arctan2(c[1], c[2])), (y - A @ c).std()


def lfo_free(t, y, f):
    """周波数も動かして当てる"""
    fs = f * np.arange(.7, 1.4, .002)
    k = int(np.argmin([wave_fit(t, y, g, True)[4] for g in fs]))
    g = min(np.linspace(fs[max(k - 1, 0)], fs[min(k + 1, len(fs) - 1)], 41), key=lambda g: wave_fit(t, y, g, True)[4])
    return g, wave_fit(t, y, g, True)[2]


class M:
    """測定値 1 つ。value は数の列か文。tol は、録音ごとの幅の離れ方がこれを超えたら違うと数える値（None は比べない）。
    quiet より小さい値は quiet として比べる。names は数の列の 1 つずつの名前で、長い列の違う所だけを出すのに使う"""

    def __init__(self, kind, label, value, tol=None, unit='', quiet=None, names=None):
        self.kind, self.label, self.unit, self.quiet, self.names = kind, label, unit, quiet, names
        self.text = isinstance(value, str)
        self.value = value if self.text else np.atleast_1d(np.asarray(value, float))
        self.tol = tol


TRI, SEMI = np.pi ** 2 / 4, 1200 / np.log(2)      # 三角波の基本波の大きさから p-p へ
wrap = lambda d: (d + 180) % 360 - 180


def window(x, fs, t0, mark, a, b, f):
    """AM とビブラートの掛かった減衰音の 1 区間：[大きさ, 傾き dB/秒, AM p-p dB, ビブラート p-p セント, ほかの成分 dB], AM の位相, ビブラートの位相,
    ほかの成分のうちいちばん大きいものの (周波数, 大きさ dB)"""
    t, level, phase = track(x, fs, t0 + a, t0 + b, f, .014)
    i, j = int((t0 + a) * fs), int((t0 + b) * fs)
    w = np.hanning(j - i)
    X = np.abs(np.fft.rfft((x[i:j] - x[i:j].mean()) * w)) ** 2
    g = np.fft.rfftfreq(j - i, 1 / fs)
    rest = 10 * np.log10(4 * X[(g > 100) & (abs(g - f) > 60)].sum() / (w ** 2).sum() / (j - i) + 1e-12) - mark
    other = np.where((g > 100) & (abs(g - f) > 60), X, 0)
    k = int(np.argmax(other))
    top = g[k], 10 * np.log10(4 * other[k] / w.sum() ** 2 + 1e-12) - mark
    level = level - mark
    if level.mean() < FLOOR + 3:
        return [level.mean(), np.nan, np.nan, np.nan, rest], None, None, top
    c, s, am, pa, _ = wave_fit(t, level, AM, True)
    # 位相は周波数の積分なので、ビブラートの大きさは位相の振れから出す
    _, _, v, pv, _ = wave_fit(t, phase, VIB, True)
    return [c, s, am * TRI, 2 * v * 2 * np.pi * VIB / f * SEMI, rest], pa, pv, top


def measure(C, chip, x, fs, t0, mark, s):
    kind, name, start, end, d = s
    if kind == '配置':
        on, r1, r2 = d
        f = pitch(x, fs, t0 + on + .02, t0 + on + .155)
        a, b = (hz(*layout(c, r1, r2)) for c in ('opll', 'opll2'))
        got = ' と '.join(n for n, v in (('YM2413', a), ('YM2420', b)) if abs(f / v - 1) < .004)
        return [M(kind, name, (got or 'どちらでもない') + ' の配置'), M(kind, name + f'（YM2413 なら {a:.1f}、YM2420 なら {b:.1f}）', f, None, 'Hz')]
    if kind == '途中':
        on, a, b = d
        f = [pitch(x, fs, t0 + on + p, t0 + on + p + .11) for p in (.025, .175, .325)]
        mix = hz(*layout(chip, C.pitch(0, *b)[0][1], C.pitch(0, *a)[1][1]))
        want = {'10h だけで変わる': [hz(*a), mix, hz(*b)], '20h を書くまで変わらない': [hz(*a), hz(*a), hz(*b)]}
        got = [k for k, v in want.items() if all(abs(p / q - 1) < .004 for p, q in zip(f, v))]
        return [M(kind, name, got[0] if got else 'どちらでもない'), M(kind, name + ' 3 つの時刻の音程', f, None, 'Hz')]
    if kind == 'LFO':
        f = hz(4, 460)
        t, level, phase = track(x, fs, t0 + d[0] + .03, t0 + d[1] - .02, f, .014)
        fa, am = lfo_free(t, level, AM)
        fv, v = lfo_free(t, phase, VIB)
        return [M(kind, 'AM の周期と p-p', [1000 / fa, am * TRI], [3, .4], 'ms、dB'),
                M(kind, 'ビブラートの周期と p-p', [1000 / fv, 2 * v * 2 * np.pi * fv / f * SEMI], [2, 2], 'ms、セント')]
    if kind == '音量':
        v = [amps(x, fs, t0 + d + .05 * k + .006, t0 + d + .05 * k + .048, [hz(5, 290)])[0] - mark for k in range(16)]
        return [M(kind, name, v, .5, 'dB', FLOOR, [f'{k:02X}h' for k in range(16)])]
    if kind == 'EG':
        on, off, stop, what = d
        f = hz(5, 290)
        if what == 'up':
            t, e, _ = track(x, fs, t0 + on, t0 + stop, f, .005)
            p, q = (next((k for k in range(len(e)) if e[k] - mark > v), None) for v in (-20, -3))
        else:
            at = off if what == 'off' else on
            t, e, _ = track(x, fs, t0 + at - .02, t0 + stop, f, .005)
            first = 20 + int(np.argmax(e[20:80])) if what == 'down' else 20
            top = e[first] if what == 'down' else e[:15].mean()
            p, q = (next((k for k in range(first, len(e)) if e[k] - top < v), None) for v in (-6, -24))
            if q is None:
                q = len(e) - 5
        # 段の細かさに引かれないように、2 点でなく、間を直線で当てる。EG の刻みは曲と揃わないので、傾きは録音ごとに動く
        rate = np.nan if p is None or q is None or q <= p else 1000 * np.polyfit(np.arange(q - p + 1), e[p:q + 1], 1)[0]
        return [M(kind, name, rate, 3 if np.isnan(rate) else max(3, (.2 if what == 'up' else .1) * abs(rate)), 'dB/秒')]
    if kind in ('音色', '内蔵の音色'):
        on, spans = d
        n = np.arange(.5, 12.1, .5)
        return [M(kind, f'{name} の {1000 * a:.0f}〜{1000 * b:.0f} ms', amps(x, fs, t0 + on + a, t0 + on + b, hz(4, 290) * n) - mark, 2.5, 'dB', FLOOR + 6,
                  [f'{k:g} 倍' for k in n]) for a, b in spans]
    if kind == 'リズム':
        i, j = int((t0 + d) * fs), int((t0 + d + .2) * fs)
        X, g = np.abs(np.fft.rfft(x[i:j] - x[i:j].mean())) ** 2, np.fft.rfftfreq(j - i, 1 / fs)
        v = [10 * np.log10(4 * X[(g >= p) & (g < q)].sum() / (j - i) ** 2 + 1e-12) - mark for p, q in zip(BANDS, BANDS[1:])]
        return [M(kind, name + '（62Hz から 1 オクターブごと）', v, 3, 'dB', FLOOR, [f'{b}Hz〜' for b in BANDS])]
    if kind == '折り返し':
        first, base = d
        f = [hz(4, n) for n in CHORD]
        e = np.array([amps(x, fs, t0 + first + .08 * k + .008, t0 + first + .08 * (k + 1) - .002, f) for k in range(8)]) - mark
        hit = [[c + 1 for c in range(9) if e[k][c] - e[k + 1][c] > 8 and e[k][c] > FLOOR + 12] for k in range(7)]
        if not any(hit):
            got = '何も起きない'
        elif hit == [[k + 1] for k in range(7)]:
            got = 'CH1〜CH7 に重なる'
        else:
            got = '、'.join(f'{base + k:02X}h → ' + ('なし' if not h else '・'.join(f'CH{c}' for c in h)) for k, h in enumerate(hit))
        return [M(kind, name, got)]
    if kind == '番地':
        on, a, b = d
        f = hz(4, 460)
        spans = (on + .04, a - .01), (a + .015, b - .01), (b + .015, b + .14)
        # AM の周期より短い区間なので、window の大きさ（AM の式の中央の値）は使わない
        lv = [amps(x, fs, t0 + p, t0 + q, [f])[0] - mark for p, q in spans]
        rest = [window(x, fs, t0, mark, p, q, f)[0][4] for p, q in spans]
        same = max(lv) - min(lv) < .5 and max(rest) < max(rest[0], FLOOR) + 6
        return [M(kind, name, '何も起きない' if same else '音が変わる'), M(kind, name + ' 前・間・後の大きさと、ほかの成分', lv + rest, None, 'dB')]
    on, a, b = d
    f = hz(4, 460)
    W = [window(x, fs, t0, mark, p, q, f) for p, q in ((on + .03, a - .01), (a + .02, b - .01), (b + .02, b + .34))]
    out = [M(kind, f'{name} の{n}', w[0], [1.2, 5, 1.2, 6, 4], '（大きさ dB、傾き dB/秒、AM dB、ビブラート セント、ほかの成分 dB）') for n, w in zip(('前', '間', '後'), W)]
    top, level = W[1][3]
    # 雑音の中のいちばん大きいものは録音ごとに変わるので、はっきり出ている成分だけを比べる
    out.append(M(kind, f'{name} の間の、ほかの成分（{TOP} dB より上）でいちばん大きいものの周波数。無ければ 0', top if level > TOP else 0, 20, 'Hz'))
    out.append(M(kind, f'{name} の間の、ほかの成分でいちばん大きいもの', W[1][3], None, 'Hz、dB'))
    if W[0][1] is not None and W[2][1] is not None:
        # 当てた位相は録音の時刻に対するもの。前と後が同じなら、LFO は数え続けている
        ja, jv = wrap(W[2][1] - W[0][1]), wrap(W[2][2] - W[0][2])
        out.append(M(kind, f'{name} の後の LFO', f'AM は{"続く" if abs(ja) < 25 else "飛ぶ"}、ビブラートは{"続く" if abs(jv) < 25 else "飛ぶ"}'))
        out.append(M(kind, f'{name} の後の、戻した時刻での AM とビブラートの位相', [(W[2][k] + 360 * g * (t0 + b)) % 360 for k, g in ((1, AM), (2, VIB))], None, '度'))
    return out


def look(C, path):
    """[(区間, [M], 遅れが無いか)] と、見出し"""
    chip = 'opll2' if issubclass(C, P.OPLL2) else 'opll'
    x, fs, t0, late = P.read(path)
    mark = amps(x, fs, t0 + MARK + .01, t0 + MARK + .095, [C.f1])[0]
    return ([(s, measure(C, chip, x, fs, t0, mark, s), P.on_time(late, s[2] - .001, s[3] + .001)) for s in build(C)[1]],
            P.about(path, x, fs, late) + f'、目印の音 {mark:.1f} dBFS')


def cell(v):
    return ' '.join('  --' if np.isnan(k) else f'{k:.1f}' for k in v)


def judge(C, path):
    out, head = look(C, path)
    print(head)
    for s, ms, ok in out:
        for m in ms:
            print(f'   {m.kind}：{m.label}：' + (m.value if m.text else f'{cell(m.value)} {m.unit}') + ('' if ok else '  遅れ'))


def gather(C, paths):
    """{(種類, 名前): [M, ...]}（遅れた区間を除く）と、外した区間の数"""
    got, dropped = {}, 0
    for path in paths:
        for s, ms, ok in look(C, path)[0]:
            dropped += not ok
            for m in ms if ok else []:
                got.setdefault((m.kind, m.label), []).append(m)
    return got, dropped


def edges(V):
    """録音ごとの値の、小さい端と大きい端。測れなかった録音は除く（全部測れなければ nan）"""
    none = np.isnan(V).all(axis=0)
    return np.where(none, np.nan, np.where(np.isnan(V), np.inf, V).min(axis=0)), np.where(none, np.nan, np.where(np.isnan(V), -np.inf, V).max(axis=0))


def span(ms, only=None):
    if ms[0].text:
        return ' / '.join(f'{v}（{sum(m.value == v for m in ms)} 本）' for v in sorted({m.value for m in ms}))
    lo, hi = edges(np.array([m.value for m in ms]))
    if only is not None:
        lo, hi = lo[only], hi[only]
    return ' '.join('--' if np.isnan(a) else f'{a:.1f}' if b - a < .15 else f'{a:.1f}〜{b:.1f}' for a, b in zip(lo, hi)) + f' {ms[0].unit}（{len(ms)} 本）'


def tally(C, paths):
    got, dropped = gather(C, paths)
    print(f'録音 {len(paths)} 本、遅れで外した区間 {dropped}')
    for (kind, label), ms in got.items():
        print(f'   {kind}：{label}：{span(ms)}')


def differs(a, b):
    """値 1 つずつの、違うか。文は、同じ答えが 1 つも無ければ違う"""
    if a[0].text or b[0].text:
        return np.array([not {m.value for m in a} & {m.value for m in b}])
    A, B, tol = np.array([m.value for m in a]), np.array([m.value for m in b]), a[0].tol
    if tol is None:
        return np.zeros(A.shape[1], bool)
    if a[0].quiet is not None:
        A, B = np.maximum(A, a[0].quiet), np.maximum(B, a[0].quiet)
    (a0, a1), (b0, b1) = edges(A), edges(B)
    gap = np.maximum(a0 - b1, b0 - a1)
    # 録音ごとに動く値は、少ない本数では幅の全部が見えていないので、幅の平均を許す量に足す
    return (np.isnan(a0) != np.isnan(b0)) | (np.nan_to_num(gap) > np.asarray(tol) + np.nan_to_num((a1 - a0 + b1 - b0) / 2))


def compare(folder):
    sides = []
    for chip in ('opll', 'opll2'):
        paths = sorted(p for p in folder.glob(f'{Song.name}_{chip}_*.wav') if p.stem.rsplit('_', 1)[1].isdigit())
        got, dropped = gather(P.CHIPS[chip], paths)
        print(f'{chip}：録音 {len(paths)} 本、遅れで外した区間 {dropped}')
        sides.append(got)
    A, B = sides
    if not A or not B:
        raise SystemExit('両方のチップの録音が要る')
    kinds, missing = {}, 0
    for key in dict.fromkeys(list(A) + list(B)):
        if key not in A or key not in B:
            missing += 1
            print(f'   片方にしか無い：{key[0]}：{key[1]}')
            continue
        kinds.setdefault(key[0], []).append((differs(A[key], B[key]), key))
    for kind, rows in kinds.items():
        bad = [(d, key) for d, key in rows if d.any()]
        note = '（同じ生の値を書いたので、配置が違えば違う）' if kind == '配置' else ''
        print(f'{kind}：{len(rows)} 項目のうち、違うもの {len(bad)}{note}')
        for d, key in bad:
            names = A[key][0].names
            only = np.flatnonzero(d) if names else None
            print(f'   {key[1]}' + ('：' + '、'.join(names[k] for k in only) if names else ''))
            print(f'      YM2413  {span(A[key], only)}\n      YM2420  {span(B[key], only)}')
    counts = [min(len(v) for v in side.values()) for side in sides]
    if min(counts) < 5:
        print(f'録音の少ない項目がある（YM2413 は最少 {counts[0]} 本、YM2420 は最少 {counts[1]} 本）。録り足してから決める')


class Song:
    name, file, model_gain = 'opll2', __file__, 1
    build, judge, tally, compare = staticmethod(build), staticmethod(judge), staticmethod(tally), staticmethod(compare)


if __name__ == '__main__':
    P.main(Song, ['opll', 'opll2'])
