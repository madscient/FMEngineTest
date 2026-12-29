"""OPLL のテストレジスタ（0Fh）の b0・b1・b3 の細かい働きを、実機で測る。大まかな働きは opll2.py の「テスト」の区間で見る。

    py oplltest.py plan CHIP                       書き込みの列を出す（CHIP は opll か opll2）
    py oplltest.py model CHIP SIM DIR [--takes 3]  模型に同じ書き込みを流す（SIM は pgref/opllsim.c か pgref/ymfmsim.cpp を組んだ exe）
    py oplltest.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 6] [--re1]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける。
                                                   RE1 のマザーは --port "RE1:デスクリプション"
    py oplltest.py show CHIP WAV ...               録音 1 本ずつの、区間ごとの測定値
    py oplltest.py tally CHIP DIR                  DIR の録音をまとめ、書き込みの遅れなかった区間だけで数える

区間は次のとおり。大きさは頭の目印の音（440Hz、最大の大きさ）を 0 dB とする。「戻す」は、0Fh に 02h と 00h を続けて書いて LFO を頭に戻すこと。
  のこぎり    戻してから AM の 1.30 周目（減衰量が上がる途中）と 1.65 周目（下がる途中）に 08h を書き、0.1203 秒で下ろす。b3 の間の AM の
              のこぎり波の向きと、下ろした直後に減衰量がどちらへ動くか
  データ線    0Fh = 08h の間に、働きの無い番地 08h へ 00h と 04h を書く。b3 の間の EG が、最後に書いた値の b2 で動くか
  タイマー    ゆっくり減衰する音に 08h を立てて下ろし、その後の段の時刻が、下ろした時刻に揃うか
  ビブラート  戻してから、高さが上がり切った段と下がり切った段の中ほどで 08h を書く。b3 の間の高さ
  音量        キーオフの済んだチャンネルと、一度も鳴らしていないチャンネルが、01h で鳴るか
  ノイズ      リズムの HH と SD を、普段と 02h の間に鳴らす。雑音の成分が消えるか
  ノイズの列  音程を 0 にした SD は、ノイズの列だけで波形が決まる。02h を下ろしてから同じだけ後の波形が、録音どうしで揃うか
  組み合わせ  0Ah（b1 と b3）で、AM が止まるか

鳴らす部分は pgstop.py、当てはめは opll2.py と共通。
"""
import numpy as np
import opll2 as O
import pgstop as P
from opll2 import AM, FC, KEY, VIB, amps, hz, track
from pgstop import MARK

STEP = 1.2e-3
SAW = FC / 128
SAWHOLD = .1203
BUS = 0x08                               # 働きの無い番地
MUL8 = (0x01, 0x20 | 8)


def sine(**k):
    return O.sine(**k)


def build(C):
    """(時刻, 番地, 値) の列と、区間 [(種類, 名前, 始まり, 終わり, その区間で使う値)]"""
    ev, seg = [], []

    def put(at, regs):
        for r, v in regs:
            ev.append((at, r, v))
            at += STEP
        return at

    def restart(at):
        """LFO を頭に戻す。返すのは、数え始める時刻"""
        put(at, [(0x0F, 2)])
        ev.append((at + .010, 0x0F, 0))
        return at + .010

    on = lambda c, b, f: C.pitch(c, b, f, KEY)
    off = lambda c, b, f: C.pitch(c, b, f)[1:]
    quiet = [w for c in range(1, 9) for w in C.pitch(c, 0, 0) + [(0x30 + c, 0x0F)]]
    assert put(.02, C.init() + quiet) < MARK - .02
    put(MARK, C.key(0, True))
    put(MARK + .1, C.key(0, False))
    t = MARK + .25

    def noise_only(t, name, test):
        """音程 0 の SD。0Fh に test を書いて下ろし、5 ms 後に鳴らす"""
        t = put(t, C.pitch(7, 0, 0) + [(0x37, 0), (0x0E, 0x20), (0x0F, test)]) + .02
        ev.extend([(t, 0x0F, 0), (t + .005, 0x0E, 0x28), (t + .10, 0x0E, 0x20)])
        seg.append(('ノイズの列', name, t - .03, t + .10, (t,)))
        return put(t + .17, [(0x0E, 0), (0x37, 0x0F)]) + .02

    # 対照は、ノイズの列が一度も戻されていない曲の頭で取る
    t = noise_only(t, '02h を書く前', 0)

    # のこぎり。 1.30 周目から先は、AM の段 1 つ（64 標本、1.29 ms）の中のどこで書くかを散らす
    t = put(t, sine(am=1) + [(0x30, 3)]) + .01
    t = put(t, on(0, 5, 460)) + .03
    for cycles, k in [(1.30, i) for i in range(5)] + [(1.65, 0), (1.65, 2)]:
        zero = restart(t)
        a = zero + cycles / AM + k * 64 / FC / 5
        b = a + SAWHOLD
        ev += [(a, 0x0F, 8), (b, 0x0F, 0)]
        seg.append(('のこぎり', f'{cycles:.2f} 周目', t, b + .09, (zero, a, b, cycles)))
        t = b + .095
    t = put(t, off(0, 5, 460)) + .06

    # データ線。音は 5.6kHz（倍率 8）。音程のレジスタの値は b2 が 0
    fast = lambda **k: [MUL8 if r == 1 else (r, v) for r, v in sine(egt=0, sl=15, **k)]
    for name, regs, test, bus in (('DR 11、普段', fast(dr=11), 0, ()), ('DR 11、08h の間に 00h・04h・00h・04h', fast(dr=11), 8, ((.05, 0), (.10, 4), (.104, 0), (.15, 4))),
                                  ('DR 12、普段', fast(dr=12), 0, ()), ('DR 12、08h の間', fast(dr=12), 8, ()), ('DR 12、08h の間に 04h', fast(dr=12), 8, ((STEP, 4),)),
                                  ('AR 11、普段', fast(ar=11), 0, ()), ('AR 11、08h の間に 00h・04h', fast(ar=11), 8, ((.05, 0), (.10, 4)))):
        t = put(t, regs + [(0x0F, test)]) + .005
        at = put(t, on(0, 4, 460))
        ev += [(at + p, BUS, v) for p, v in bus]
        end = at + (.18 if bus and len(bus) > 1 else .06)
        put(end, off(0, 4, 460) + [(0x0F, 0), (0x07, 0x0F)])
        seg.append(('データ線', name, t, end, (at - STEP, end, [(at + p, v) for p, v in bus], regs[5][1])))
        t = end + .08

    # タイマー。書く時刻を、段の周期（約 41 ms）の中で散らす
    t = put(t, sine(egt=0, dr=2, sl=15) + [(0x30, 0)]) + .01
    for k in range(3):
        at = put(t, on(0, 5, 460))
        a = at + .12 + .013 * k
        b = a + .10
        ev += [(a, 0x0F, 8), (b, 0x0F, 0)]
        end = b + .22
        put(end, off(0, 5, 460) + [(0x07, 0x0F)])
        seg.append(('タイマー', f'{k + 1} 回目', t, end, (at, a, b, end)))
        t = put(end + .06, sine(egt=0, dr=2, sl=15)[7:]) + .02

    # ビブラート
    t = put(t, [MUL8 if r == 1 else (r, v) for r, v in sine()] + [(0x01, 0x68)]) + .01
    t = put(t, on(0, 4, 460)) + .03
    for name, step in (('上がり切った段', 2.5), ('下がり切った段', 6.5)):
        zero = restart(t)
        a = zero + (8 + step) * 1024 / FC
        b = a + .08
        ev += [(a, 0x0F, 8), (b, 0x0F, 0)]
        seg.append(('ビブラート', name, t, b + .02, (a, b)))
        t = b + .03
    t = put(t, off(0, 4, 460)) + .06

    # 音量。CH1 はキーオフの済んだ音、CH3 は一度も鳴らしていない
    t = put(t, sine() + [(0x30, 0), (0x32, 0)] + C.pitch(2, 4, 345)) + .10
    ev += [(t, 0x0F, 1), (t + .15, 0x0F, 0)]
    seg.append(('音量', '01h', t - .09, t + .24, t))
    t = put(t + .25, C.pitch(2, 0, 0) + [(0x32, 0x0F)] + C.pitch(0, 0, 0)) + .02

    # 組み合わせ
    t = put(t, sine(am=1) + [(0x30, 3)]) + .01
    t = put(t, on(0, 5, 460)) + .03
    zero = restart(t)
    a = zero + 1.30 / AM
    ev += [(a, 0x0F, 0x0A), (a + .12, 0x0F, 0)]
    seg.append(('組み合わせ', '0Ah', t, a + .24, (zero, a, a + .12)))
    t = put(a + .25, off(0, 5, 460)) + .06

    # ノイズ
    t = put(t, C.pitch(0, 0, 0) + [(0x30, 0x0F), (0x37, 0), (0x38, 0x0F)] + C.pitch(7, 2, 0x150) + C.pitch(8, 0, 0x1C0) + [(0x0E, 0x20)]) + .03
    for name, test in (('普段', 0), ('02h の間', 2)):
        t = put(t, [(0x0F, test)]) + .02
        for drum, bit in (('HH', 1), ('SD', 8)):
            ev += [(t, 0x0E, 0x20 | bit), (t + .10, 0x0E, 0x20)]
            seg.append(('ノイズ', f'{drum}、{name}', t - .03, t + .10, (t,)))
            t += .19
    t = noise_only(put(t, [(0x0F, 0)]), '02h を下ろした後', 2)
    t = put(t, [(0x0E, 0), (0x0F, 0), (0x30, 0)] + sine())
    ev.sort(key=lambda e: e[0])
    return ev, seg, t + .05


# ---- 測る

def saw_angle(x, fs, a, b, f):
    """のこぎり波の向き。本体・上側の 1・2 本目の複素振幅 a0・a1・a2 の (a1/a0)^2 / (a2/a0) の角度（度）。時刻の原点によらない。
    減衰量が上がって急に戻る形なら -81、逆なら +81。揃っていなければ（のこぎり波が無ければ）0 に近い大きさになる"""
    out = []
    for at in np.arange(a, b - .05, .01):
        i, n = int(at * fs), int(.05 * fs)
        t = np.arange(i, i + n) / fs
        z = (x[i:i + n] * np.hanning(n)) @ np.exp(-2j * np.pi * np.outer(t, f + SAW * np.arange(3)))
        r = (z[1] / z[0]) ** 2 / (z[2] / z[0])
        out.append(r / abs(r))
    m = np.mean(out)
    return np.degrees(np.angle(m)), abs(m)


def slope(t, y):
    return np.polyfit(t, y, 1)[0]


def envelope(x, fs, a, b, f, width):
    """[a, b) 秒の、f のまわりの大きさ（dB）を、録音の全標本で"""
    w = np.hanning(int(width * fs))
    m, i, j = len(w), int(a * fs), int(b * fs)
    n = np.arange(i - m, j + m)
    z = np.convolve(x[i - m:j + m] * np.exp(-2j * np.pi * f * n / fs), 2 * w / w.sum(), 'same')[m:-m]
    return n[m:-m] / fs, 20 * np.log10(np.abs(z) + 1e-7)


def tone(x, fs, a, b, f):
    """[a, b) 秒の、f のまわりで最も強い高さの、f からのずれ（セント）"""
    i, j = int(a * fs), int(b * fs)
    g = f * 2 ** (np.arange(-40, 40.1, .5) / 1200)
    m = np.abs((x[i:j] * np.hanning(j - i)) @ np.exp(-2j * np.pi * np.outer(np.arange(i, j) / fs, g)))
    return 1200 * np.log2(g[int(np.argmax(m))] / f)


def measure(C, x, fs, t0, mark, s):
    """(名前, 値の列か文, 単位) の列"""
    kind, name, start, end, d = s
    T = lambda v: t0 + v
    if kind == 'のこぎり':
        zero, a, b, cycles = d
        f = hz(5, 460)
        g, c = saw_angle(x, fs, T(a) + .015, T(b) - .008, f)
        q, y, _ = track(x, fs, T(b) + .006, T(b) + .036, f, .008)
        way = '決まらない' if c < .8 else '上がる' if g < 0 else '下がる'
        k = slope(q, y)
        after = '上がる' if k < -20 else '下がる' if k > 20 else '決まらない'
        return [('減衰量が（b3 の間）→（下ろした後の 35 ms）', f'{way} → {after}', ''), ('角度・揃い・下ろした後の傾き', [g, c, k], '度、dB/秒')]
    if kind == 'データ線':
        at, stop, bus, ar_dr = d
        f = 8 * hz(4, 460)
        q, y = envelope(x, fs, T(at) - .004, T(stop), f, .0012)
        y = y - mark
        q = q - T(at)
        if ar_dr >> 4 == 15:
            k = int(np.argmax(np.where((q > 0) & (q < .012), y, -99)))
            i, j = (next((r for r in range(k, len(y)) if y[r] < y[k] - v), None) for v in (4, 22))
            if len(bus) > 1:
                lv = [np.median(y[(q > p - .01) & (q < p - .002)]) for p in (.05, .10, .15)] + [np.median(y[q > .165])]
                return [('00h を書く前・04h の前・2 度目の 00h の後・2 度目の 04h の後の大きさ', lv, 'dB')]
            return [('4 dB から 22 dB まで下がる傾き', [np.nan if j is None else slope(q[i:j], y[i:j])], 'dB/秒')]
        lv = [np.median(y[(q > p) & (q < p + .006)]) for p in ((.04, .09, .12, .17) if bus else (.02, .05))]
        return [('00h を書く前・04h の前・04h の 20 ms 後・70 ms 後の大きさ' if bus else '20 ms・50 ms の大きさ', lv, 'dB')]
    if kind == 'タイマー':
        at, a, b, stop = d
        f = hz(5, 460)
        q, y, _ = track(x, fs, T(b) - .1, T(stop) - .01, f, .008)
        q = 1000 * (q - T(b))
        # 段の時刻：前後 8 ms の大きさの差が、最も大きい所
        g = np.array([y[k - 8:k - 3].mean() - y[k + 3:k + 8].mean() if 8 <= k < len(y) - 8 else 0 for k in range(len(y))])
        at_ = [q[k] for k in range(len(g)) if g[k] > .2 and g[k] == g[max(0, k - 12):k + 13].max()]
        return [('b3 の間（下ろす前 80 ms）に動いた段の数', [sum(-80 < v < -4 for v in at_)], ''), ('下ろしてから段が動くまで', [v for v in at_ if v > 0][:3] + [np.nan] * (3 - len([v for v in at_ if v > 0][:3])), 'ms')]
    if kind == 'ビブラート':
        a, b = d
        f = 8 * hz(4, 460)
        return [('書く前・間の高さ', [tone(x, fs, T(a) - .009, T(a) - .001, f), tone(x, fs, T(a) + .005, T(b) - .002, f)], 'セント')]
    if kind == '音量':
        out = []
        for ch, f in (('キーオフの済んだ CH1', hz(4, 460)), ('鳴らしていない CH3', hz(4, 345))):
            lv = [10 * np.log10((10 ** (amps(x, fs, T(d) + p, T(d) + q, f * np.arange(1, 7)) / 10)).sum()) - mark for p, q in ((-.08, -.01), (.02, .14), (.17, .23))]
            out.append((f'{ch}：前・間・後の大きさ（1〜6 倍音）', lv, 'dB'))
        return out
    if kind == '組み合わせ':
        zero, a, b = d
        f = hz(5, 460)
        g, c = saw_angle(x, fs, T(a) + .015, T(b) - .008, f)
        q, y, _ = track(x, fs, T(a) + .015, T(b) - .008, f, .008)
        side = amps(x, fs, T(a) + .015, T(b) - .008, [f, f + SAW])
        q2, y2, _ = track(x, fs, T(b) + .006, T(b) + .1, f, .008)
        return [('間の大きさの幅・上側 1 本目（本体との差）・下ろした後の傾き', [np.ptp(y), side[1] - side[0], slope(q2, y2)], 'dB、dB、dB/秒')]
    on, = d
    if kind == 'ノイズの列':
        return []
    i, j = int(T(on + .004) * fs), int(T(on + .09) * fs)
    X = np.abs(np.fft.rfft((x[i:j] - x[i:j].mean()) * np.hanning(j - i))) ** 2
    g = np.fft.rfftfreq(j - i, 1 / fs)
    X = X[(g > 200) & (g < 18000)]
    level = 10 * np.log10(2 * np.mean((x[i:j] - x[i:j].mean()) ** 2) + 1e-12) - mark
    flat = 10 * np.log10(np.exp(np.log(X + 1e-15).mean()) / X.mean())
    top = np.sort(X)[::-1]
    return [('大きさ・平らさ（0 に近いほど雑音）・強い 5% の成分が占める割合', [level, flat, 100 * top[:len(X) // 20].sum() / X.sum()], 'dB、dB、%')]


def look(C, path):
    x, fs, t0, late = P.read(path)
    mark = amps(x, fs, t0 + MARK + .01, t0 + MARK + .095, [C.f1])[0]
    return ([(s, measure(C, x, fs, t0, mark, s), P.on_time(late, s[2] - .001, s[3] + .001)) for s in build(C)[1]],
            P.about(path, x, fs, late) + f'、目印の音 {mark:.1f} dBFS')


def cell(v):
    return v if isinstance(v, str) else ' '.join('  --' if np.isnan(k) else f'{k:.1f}' for k in v)


def judge(C, path):
    out, head = look(C, path)
    print(head)
    for s, ms, ok in out:
        for label, v, unit in ms:
            print(f'   {s[0]}：{s[1]}：{label}：{cell(v)} {unit}' + ('' if ok else '  遅れ'))


def noise_match(C, paths):
    """ノイズの列の波形が、録音どうしで揃うか。0Fh に 00h を書いた時刻から同じだけ後の区間どうしの、時刻を 4 ms まで動かした相関の最大"""
    out = []
    for s in build(C)[1]:
        if s[0] != 'ノイズの列':
            continue
        on, W = s[4][0], []
        for path in paths:
            x, fs, t0, late = P.read(path)
            if P.on_time(late, s[2] - .001, s[3] + .001):
                i = int((t0 + on + .015) * fs)
                w = x[i - 200:i + int(.03 * fs) + 200]
                W.append((w - w.mean(), fs))
        best = []
        for a in range(len(W)):
            for b in range(a):
                p, q = W[a][0][200:-200], W[b][0]
                r = np.correlate(q, p, 'valid') / np.sqrt((p @ p) * np.convolve(q ** 2, np.ones(len(p)), 'valid') + 1e-15)
                best.append(np.abs(r).max())
        out.append((s[1], best))
    return out


def tally(C, paths):
    got, dropped = {}, 0
    for path in paths:
        for s, ms, ok in look(C, path)[0]:
            dropped += not ok
            for label, v, unit in ms if ok else []:
                got.setdefault((s[0], s[1], label, unit), []).append(v)
    print(f'録音 {len(paths)} 本、遅れで外した区間 {dropped}')
    for (kind, name, label, unit), vs in got.items():
        if isinstance(vs[0], str):
            text = ' / '.join(f'{v}（{vs.count(v)} 回）' for v in sorted(set(vs)))
        else:
            lo, hi = O.edges(np.array(vs, float))
            text = ' '.join('--' if np.isnan(a) else f'{a:.1f}' if b - a < .15 else f'{a:.1f}〜{b:.1f}' for a, b in zip(lo, hi)) + f' {unit}（{len(vs)} 回）'
        print(f'   {kind}：{name}：{label}：{text}')
    for name, r in noise_match(C, paths):
        if r:
            print(f'   ノイズの列：{name}：録音どうしの波形の相関 {min(r):.2f}〜{max(r):.2f}（{len(r)} 組）')


class Song:
    name, file, model_gain = 'oplltest', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, ['opll', 'opll2'])
