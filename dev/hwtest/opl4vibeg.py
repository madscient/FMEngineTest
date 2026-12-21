"""OPL4 の AWM の試験（mkopl4vibeg.py の patches/opl4vibeg.json）を、鳴らした WAV から測り、候補の見込みと比べる。

    py opl4vibeg.py patches/opl4vibeg.json WAV [WAV ...] [--offline]

位置：MARK1・MARK2 は opzkey.locate() で決める（その間隔から書き込み 1 件の時間も決める）。V・VR と DB・SB は音程で追い直さず、
  直前の P・DA・SA との差で進める。--offline はオフライン描画の WAV で、時刻表どおりに切る。P・V・VR は、その位置の前後
  RUN_MS で、区間の音程の大きさが最大から RUN_DB 以内に続く範囲を取り直して測る（無音の部分が混ざると、位相の雑音が
  大きな振れに化けるため）。範囲が長さの RUN_MIN に足りなければ「?」
V（ビブラート）：区間の音程の 1/1.6〜1.6 倍だけを通した解析信号の位相の、SLOPE_MS の間の進みから、瞬間の周波数を出す。
  P（同じ音程でビブラート無し）の周波数に対するセントにし、LFO の周期（LFO_HZ の範囲で、正弦の当てはめが最も合うもの）で
  折り返して FOLD 個に分けた平均の、最小と最大を振れとする。振れを F-number の単位に直した片側の幅
    深さ = (1024 + F-number) × (2^(最大/1200) − 2^(最小/1200)) / 2
  を、候補の見込みと比べ、DEPTH_TOL 以内で最も近いものを答えにする。無ければ「?」。正弦の当てはめで説明できる割合が
  FIT_MIN に足りなければ、周期的な振れではないので「?」
  候補：足し算（F-number によらず 24・48・60）、比例（その (1024 + F-number)/1024 倍）、
  bit9（段の大きさを F-number の bit9 で 1.5 倍してから切り捨てる。60 が 88 になる。実チップの形で、段ごとの値は opl4vibstep.py で
  測る）、oct（Octave で桁をずらした後の値に
  足す上流の ymfm。24 / 2^(Octave + 5)。小さいので ±OCT_TOL の単位で比べる）、none（振れが無い）
  見込みのセント（足し算、最小〜最大）：F-number 0 で、24 は -41〜+40、48 は -83〜+79、60 は -105〜+99。200h で、24 は
  -27〜+27、48 は -55〜+53、60 は -69〜+66。F-number 0 だけでは足し算と比例は分かれず、200h で分かれる。60 の比例（90）と
  bit9（88）は 2% しか違わないが、測定値の回ごとの幅は 0.1% なので、近い方で決まる
VR（LFO をリセットしたまま）：V と同じに測る。V3 と同じ設定で、68h の bit5 だけを立てたままにした区間。none なら、立っている間
  LFO が止まる（openMSX の形）。V3 と同じ答えなら、止まらない（ymfm の形）
E（D2R の速さ）：同じ帯域の包絡（dB）の、立ち上がりから HEAD_MS の後、そこから FIT_DB 下か床から FLOOR_DB 上までの傾き。
  見込み：D2R 4 は 8.1dB/s、D2R 8 は 129dB/s（EG を 2 サンプルに 1 回進める。「1x」）。2 倍なら 16.2 と 258（「2x」。直す前の
  ymfm）。RATE_TOL 以内で合うものを答えにする
D・S（DAMP の速さ）：DAMP の見込みの前後 DAMP_SEARCH_MS で、落ち始め（鳴っている水準の −1dB）から −11dB までと、−14dB から
  −36dB までの時間。包絡は、音程の 2 周期の長さの Hann 窓で畳んで取る（音程の倍音と直流が零点に入る。3150Hz で 0.6ms）。
  見込み：マニュアルの値（−12dB まで 256 サンプル、−48dB まで 352 サンプル。openMSX の注記）なら、−1〜−11dB は 4.8ms。
  はじめから最大の速さなら 0.6ms。SLOW_MS の DAMP_TOL 以内なら「slow」、その半分の DAMP_TOL 以内なら「slow2x」（EG が 2 倍で
  進む。直す前の ymfm）、FAST_MS 以下なら「fast」、ほかは「?」。−14〜−36dB は、EG が 2 倍でなければどちらの見込みでも 1.3ms
  D（D1R の段で書く）は、どの見込みでも slow になる対照。S（D2R の段で書く）は、減衰量を見て速さを選ぶなら slow、EG の段だけで
  選ぶなら fast
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import notes
import opzkey

SLOPE_MS = 10
LFO_HZ = (1.4, 2.8)
FOLD = 64
V_HEAD_MS, V_TAIL_MS = 60, 60
RUN_MS, RUN_DB, RUN_MIN = 300, 6, 0.9
DEPTHS = (24, 48, 60)
DEPTH_TOL, OCT_TOL = 0.08, 0.4
FIT_MIN = 0.9
HEAD_MS, TAIL_MS = 60, 30
FIT_DB, FLOOR_DB = 40, 15
RATES = {4: {'1x': 8.07, '2x': 16.1}, 8: {'1x': 129.2, '2x': 258.4}}
RATE_TOL = 0.1
DAMP_SEARCH_MS = 130
SLOW_MS, FAST_MS, DAMP_TOL = 4.84, 1.2, 0.25


def analytic(m, rate, f, a_ms, b_ms, pad_ms=60):
    """[a_ms, b_ms) の、f の 1/1.6〜1.6 倍だけを通した解析信号。端の回り込みを避けるため、前後 pad_ms を付けて通してから切る"""
    a, b, p = int(a_ms * rate / 1000), int(b_ms * rate / 1000), int(pad_ms * rate / 1000)
    a0, b0 = max(a - p, 0), min(b + p, len(m))
    n = 1 << int(np.ceil(np.log2(b0 - a0)))
    spec = np.fft.fft(m[a0:b0], n)
    fr = np.fft.fftfreq(n, 1 / rate)
    spec[(fr < f / 1.6) | (fr > f * 1.6)] = 0
    return 2 * np.fft.ifft(spec)[a - a0:min(b, b0) - a0]


def inst_hz(z, rate):
    """瞬間の周波数（Hz）。SLOPE_MS の間の位相の進み"""
    k = int(rate * SLOPE_MS / 1000)
    ph = np.unwrap(np.angle(z))
    return (ph[k:] - ph[:-k]) * rate / (2 * np.pi * k)


def sounding(m, rate, f, on, note):
    """on の前後 RUN_MS で、f の大きさが最大から RUN_DB 以内に続く最も長い範囲（ms）。長さが足りなければ None"""
    a = max(on - RUN_MS, 0)
    env = 20 * np.log10(np.abs(analytic(m, rate, f, a, on + note + RUN_MS)) + 1e-12)
    k = int(rate * 5 / 1000)
    env = np.convolve(env, np.ones(k) / k, mode='same')
    above = env > np.percentile(env, 90) - RUN_DB
    edges = np.flatnonzero(np.diff(np.concatenate([[0], above.astype(int), [0]])))
    i = int(np.argmax(edges[1::2] - edges[0::2]))
    s, e = edges[2 * i] * 1000 / rate, edges[2 * i + 1] * 1000 / rate
    return (a + s, a + e) if e - s >= note * RUN_MIN else None


def mean_hz(m, rate, f, a_ms, b_ms):
    z = analytic(m, rate, f, a_ms + 100, b_ms - 60)
    ph = np.unwrap(np.angle(z))
    return float(np.polyfit(np.arange(len(ph)), ph, 1)[0] * rate / (2 * np.pi))


def swing(m, rate, f, a_ms, b_ms):
    """(振れの最小, 最大〔セント〕, LFO の周波数, 正弦の当てはめで説明できる割合)。f は対照の周波数"""
    fi = inst_hz(analytic(m, rate, f, a_ms + V_HEAD_MS, b_ms - V_TAIL_MS), rate)
    step = max(int(rate / 1000), 1)
    c = 1200 * np.log2(np.maximum(fi[::step], 1.0) / f)
    t = np.arange(len(c)) * step / rate
    best = None
    for lf in np.arange(LFO_HZ[0], LFO_HZ[1], 0.004):
        ph = 2 * np.pi * lf * t
        A = np.stack([np.sin(ph), np.cos(ph), np.ones_like(ph)], axis=1)
        co, *_ = np.linalg.lstsq(A, c, rcond=None)
        r = float(np.sum((c - A @ co) ** 2))
        if best is None or r < best[0]:
            best = (r, lf)
    lf = best[1]
    bins = np.floor((t * lf % 1) * FOLD).astype(int)
    fold = np.array([c[bins == i].mean() for i in range(FOLD) if np.any(bins == i)])
    return float(fold.min()), float(fold.max()), float(lf), 1 - best[0] / float(np.sum((c - c.mean()) ** 2) + 1e-12)


def depth_verdict(depth, fit, octave, fnum):
    if depth > DEPTHS[0] / 2 and fit < FIT_MIN:
        return '?'
    k = (1024 + fnum) / 1024
    cand = [(f'add {d}', d) for d in DEPTHS]
    if fnum:
        cand += [(f'prop {d}', d * k) for d in DEPTHS]
    if fnum >> 9:
        cand += [('bit9 60', 88)]
    name, want = min(cand, key=lambda x: abs(depth / x[1] - 1))
    if abs(depth / want - 1) <= DEPTH_TOL:
        return name if fnum else name.split()[1]
    if depth < DEPTHS[0] / 2:
        now = 24 / 2 ** (octave + 5)
        if depth <= OCT_TOL and now <= OCT_TOL:
            return 'none/oct'
        return 'none' if depth <= OCT_TOL else 'oct' if abs(depth - now) <= OCT_TOL else '?'
    return '?'


def decay(m, rate, f, on, note):
    """包絡の傾き（dB/s、下がる向きを正）と、当てはめに使った幅（dB）"""
    env = opzkey.envelope(m, rate, f, max(int((on - 100) * rate / 1000), 0), int((on + note) * rate / 1000), 5)
    start = int(np.argmax(env > env.max() - 3))
    seg = env[start + int(HEAD_MS * rate / 1000):len(env) - int((TAIL_MS + 30) * rate / 1000)]
    quiet = opzkey.envelope(m, rate, f, int((on + note + 100) * rate / 1000), int((on + note + 180) * rate / 1000), 5)
    level = max(seg[0] - FIT_DB, float(np.median(quiet)) + FLOOR_DB)
    below = np.flatnonzero(seg < level)
    n = int(below[0]) if len(below) else len(seg)
    if n < int(0.05 * rate):
        return None, 0.0
    slope = np.polyfit(np.arange(n) / rate, seg[:n], 1)[0]
    return float(-slope), float(seg[0] - seg[n - 1])


def rate_verdict(d2r, v):
    if v is None:
        return '?'
    return next((k for k, want in RATES[d2r].items() if abs(v / want - 1) <= RATE_TOL), '?')


def damp(m, rate, f, est):
    """(−1〜−11dB の時間, −14〜−36dB の時間〔ms〕, 落ち始めの見込みからの差〔ms〕)。落ちなければ None"""
    n = int(round(2 * rate / f))
    a, b = int((est - 250) * rate / 1000), int((est + DAMP_SEARCH_MS + 20) * rate / 1000)
    win = np.hanning(n + 2)[1:-1]
    z = m[a:b] * np.exp(-2j * np.pi * f * np.arange(b - a) / rate)
    env = 20 * np.log10(2 * np.abs(np.convolve(z, win / win.sum(), mode='same')) + 1e-12)
    full = float(np.median(env[:int(100 * rate / 1000)]))
    lv = env - full
    lo = int((250 - DAMP_SEARCH_MS) * rate / 1000)
    low = np.flatnonzero(lv[lo:-n] <= -36)
    if len(low) == 0:
        return None
    end = lo + int(low[0])

    def last_above(db):
        """end から遡って、db より上に居た最後の位置（隣との間を補間）"""
        i = end
        while i > 0 and lv[i] <= db:
            i -= 1
        return i + (lv[i] - db) / max(lv[i] - lv[i + 1], 1e-9)

    p = {d: last_above(d) for d in (-1, -11, -14)}
    ms = 1000 / rate
    return (p[-11] - p[-1]) * ms, (end - p[-14]) * ms, p[-1] * ms - 250


def damp_verdict(t):
    if t <= FAST_MS:
        return 'fast'
    return next((k for k, want in (('slow', SLOW_MS), ('slow2x', SLOW_MS / 2)) if abs(t / want - 1) <= DAMP_TOL), '?')


def judge_wav(patch, wav, offline):
    expect = json.loads(Path(patch).read_text(encoding='utf-8'))['_opl4vibeg']
    sched = notes.schedule(patch)
    x, rate = notes.read_wav(wav)
    x = notes.highpass(x, rate)
    group = {e['name']: e['group'] for e in expect}
    times, wt, why = opzkey.locate(patch, sched, expect, x, rate, offline,
                                   lambda n: group[n] in ('MARK', 'P', 'E', 'DA', 'SA'))
    if why:
        return None, why
    m = x.mean(axis=1)
    note = {e['name']: s['note'] for e in expect for s in sched if s['label'] == e['label']}
    plain, rows = {}, []
    for e in expect:
        g, n = e['group'], e['name']
        on = times[n][0]
        if g in ('LOAD', 'DA', 'SA'):
            continue
        if (on + note[n]) * rate / 1000 > len(m):
            rows.append(dict(name=n, group=g, value=None, text='録音が途中で終わっている', verdict='?'))
        elif g in ('P', 'MARK', 'V', 'VR') and (span := sounding(m, rate, e['hz'], on, note[n])) is None:
            rows.append(dict(name=n, group=g, value=None, text='音が続いていない', verdict='?'))
        elif g in ('P', 'MARK'):
            f = mean_hz(m, rate, e['hz'], *span)
            plain[n] = f
            rows.append(dict(name=n, group=g, text=f"{f:8.2f}Hz（注記に対して {1200 * np.log2(f / e['hz']):+.2f} セント）",
                             verdict='-', value=f))
        elif g in ('V', 'VR') and e['plain'] not in plain:
            rows.append(dict(name=n, group=g, value=None, text=f"対照の {e['plain']} が鳴っていない", verdict='?'))
        elif g in ('V', 'VR'):
            f = plain[e['plain']]
            lo, hi, lf, fit = swing(m, rate, f, *span)
            depth = (1024 + e['fnum']) * (2 ** (hi / 1200) - 2 ** (lo / 1200)) / 2
            rows.append(dict(name=n, group=g, value=depth, verdict=depth_verdict(depth, fit, e['octave'], e['fnum']),
                             text=f"oct {e['octave']:+d} fnum {e['fnum']:03X}  {lo:+7.1f} 〜 {hi:+7.1f} セント  深さ {depth:6.2f}"
                                  f"  LFO {lf:.3f}Hz"))
        elif g == 'E':
            v, fall = decay(m, rate, e['hz'], on, note[n])
            rows.append(dict(name=n, group=g, value=v, verdict=rate_verdict(e['d2r'], v),
                             text='当てはめる長さが足りない' if v is None else f"D2R {e['d2r']}  {v:7.2f} dB/s（{fall:.0f}dB の間）"))
        else:
            r = damp(m, rate, e['hz'], on)
            rows.append(dict(name=n, group=g, value=None if r is None else r[0], verdict='?' if r is None else damp_verdict(r[0]),
                             text='落ちない' if r is None else
                             f"-1〜-11dB {r[0]:5.2f}ms  -14〜-36dB {r[1]:5.2f}ms（見込みの {r[2]:+.0f}ms）"))
    return (rows, wt), None


def summary(rows):
    """群ごとの答え。群の中で 1 つに揃わなければ、並べて出す。none/oct は、Octave が高くて none と oct が分かれない区間で、
    ほかの区間の答えに合わせる"""
    def one(names):
        v = [r['verdict'] for r in rows if names(r)]
        for k in ('none', 'oct'):
            if k in v and set(v) <= {k, 'none/oct'}:
                return k
        return v[0] if v and len(set(v)) == 1 else '不揃い（' + '・'.join(v) + '）'
    n0 = {f'V{i}' for i in (1, 2, 3)}
    return [('ビブラート F-number 0', one(lambda r: r['group'] == 'V' and r['name'] in n0)),
            ('ビブラート F-number 200h', one(lambda r: r['group'] == 'V' and r['name'] not in n0)),
            ('LFO をリセットしたままの振れ', one(lambda r: r['group'] == 'VR')),
            ('D2R の速さ', one(lambda r: r['group'] == 'E')),
            ('DAMP（D1R の段。対照）', one(lambda r: r['group'] == 'DB')),
            ('DAMP（D2R の段）', one(lambda r: r['group'] == 'SB'))]


def main():
    ap = argparse.ArgumentParser(description='OPL4 の AWM のビブラートと EG の試験を、鳴らした WAV から測る')
    ap.add_argument('patch')
    ap.add_argument('wavs', nargs='+')
    ap.add_argument('--offline', action='store_true', help='オフライン描画の WAV。時刻表どおりに切る')
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    takes = []
    for wav in a.wavs:
        print(f"== {wav}")
        res, why = judge_wav(a.patch, wav, a.offline)
        if why:
            print(f"  {why}。この録音の判定は使わない")
            continue
        rows, wt = res
        if not a.offline:
            print(f"  書き込み 1 件の時間 {wt:.3f}ms")
        for r in rows:
            print(f"  {r['name']:6s} {r['text']}  {'' if r['verdict'] == '-' else '→ ' + r['verdict']}")
        for k, v in summary(rows):
            print(f"  {k}：{v}")
        takes.append(rows)
    if len(takes) > 1:
        print(f"== 回をまとめて（{len(takes)} 回）")
        for i, r in enumerate(takes[0]):
            vs = [t[i]['verdict'] for t in takes]
            if r['verdict'] != '-' and len(set(vs)) > 1:
                print(f"  {r['name']:6s} 答えが回ごとに違う：" + ' / '.join(vs))
        for g, what in (('V', '深さ'), ('VR', '深さ'), ('E', 'dB/s'), ('DB', '-1〜-11dB の ms'), ('SB', '-1〜-11dB の ms')):
            for i, r in enumerate(takes[0]):
                if r['group'] == g:
                    vals = [t[i]['value'] for t in takes]
                    print(f"  {r['name']:6s} {what}：" + ' '.join('-' if v is None else f'{v:.2f}' for v in vals))


if __name__ == '__main__':
    main()
