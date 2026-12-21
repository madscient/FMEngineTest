"""OPL4 の AWM のビブラートの段の試験（mkopl4vibstep.py の patches/opl4vibstep.json）を、鳴らした WAV から測り、候補と比べる。

    py opl4vibstep.py patches/opl4vibstep.json WAV [WAV ...]

実機の録音にも、オフライン描画の WAV にも、同じ使い方をする。音は無音で区切られているので、包絡から順に拾い、数が譜面と
合わなければ止める（目印の音も時刻表も使わない）。

steps（段の値）：LFO の速さ 0 では、周波数は約 93ms ごとに変わる階段になる。
  1. 段の境目を探す。LFO が音の頭より先に進んでいる量（先行。LEAD_MS の範囲）を変えながら、段ごとに傾きの違う折れ線を位相に
     当てはめ、残差が最も小さくなる量を取る。実チップでは、音ごとに 0〜23ms 先に進んでいる。音の頭から数えた固定の窓で読むと、
     次の段が混ざる。周波数ではなく位相に当てはめるのは、波形の標本を補間しない描画（ymfm）では、折り返した倍音が基音の
     そばに来て、瞬間の周波数が大きくうねるため（F-number 3FFh の 55 次。22Hz 隣）
  2. 境目の前後 GUARD_MS を除いた、位相の傾きから段の周波数を出し、段 0 との差を F-number の単位にする
     段の値 = (1024 + F-number) × (段の周波数 / 段 0 の周波数 − 1)
  3. 候補の式（FORMS）の全部の段と STEP_TOL 以内で合うかを数える。合わない段が 1 つも無い式が 1 つだけなら、それを答えにする。
     どの音も STEP_TOL 以内で 0 なら none。どれでもなければ「?」で、合わない段の少ない順に式と例を出す
  段の番号 k（0〜63）の大きさ n は 0..15, 15..0 で、k の後ろの半分は符号が負。式は n・深さ・F-number から、足す量を返す：
    chip         実チップと全段が合った式（plan.md の経緯の 2026-12-21）。段を切り詰めてから、F-number の bit9 で 1.5 倍する
    openmsx      n × (0, 2, 3, 4, 6, 12, 24, 48)[深さ] / 12。F-number を見ない（openMSX の YMF278.cc の compute_vib()）
    openmsx-bit9 同じ式を bit9 で 1.5 倍し、最後に 1 回だけ切り捨てる
    prop         同じ式を (1024 + F-number) / 1024 倍し、最後に 1 回だけ切り捨てる
LFO の刻みの時計（steps の、深さ CLOCK_VIB 以上の音の先行から）：
    free   段の境目が、録音全体で 1 つの TICK サンプル（1 段の 1/4）の格子に載る（集まり具合 R が TICK_R 以上）。LFO のリセットは
           位置を 0 に戻すだけで、位置を進める時計は止めも揃えもしない。先行は音ごとに 0〜23ms のどこかになる。実チップの形
    reset  どの音も先行が LEAD_TOL_MS 以内。リセットを下ろした所から数え始める（openMSX の形）
mid・rekey・early（LFO の位相）：LFO の速さ 1 の三角波（1 段 7.74ms、1 周 495ms）を当てはめて位相を出し、候補の見込みと比べる。
  2 回とも見込みと合う候補が 1 つだけなら答えにする。当てはめで説明できる割合が FIT_MIN に足りなければ「?」
    mid    bit5 を立てている間の振れが、立てる前の STILL_RATIO 倍に足りなければ stop、ほかは run（何も変わらない）。stop なら、
           下ろした所の位相で zero（位相 0 から）・freeze（立てた所の続きから）・behind（見えない所で進んでいた）を分ける
    rekey  2 つ目の音の頭の位相。run（キーオフの間も進む）・zero（キーオンで 0 に戻る）・freeze（キーオフの間は止まる）
    early  音の頭の位相。run（bit5 を下ろした所から進む）・zero（キーオンから進む）
am（トレモロ）：run の大きさの振れが AM_RUN_DB 以上あることを確かめたうえで、bit5 を立てている間の振れ（held の全部と、cut の途中）が
  どちらも AM_STILL_DB 以下なら stop、どちらも AM_RUN_DB 以上なら run
mid と am の cut は、音の長さが譜面より HITCH_MS を超えて長ければ、途中で引っかかったとみて「?」にする（bit5 を立てている所が
  どこか分からないため）
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import notes
from opl4vibeg import analytic

FS = 44100
LFO_STEPS = (1, 12, 19, 25, 31, 35, 37, 42)     # LFO の速さの比
STEP = 4095         # 速さ 0 の 1 段（サンプル）。実チップの値。ymfm と openMSX は 4096 だが、この読み取りでは差が効かない
TICK, TICK_R = STEP / 4, 0.95
LEAD_MS, LEAD_TOL_MS, GUARD_MS = (-8, 45), 3, 10
CLOCK_VIB = 4       # これより浅い音は、段の差が小さくて先行が数 ms ばらつく
STEP_TOL = 0.45     # 段の値は整数。実チップの録音の外れは最大 0.05、補間しない矩形波の描画では 0.4 まで出る
SLOPE_MS = 4
FIT_MIN = 0.95
STILL_RATIO = 0.05
AM_RUN_DB, AM_STILL_DB = 6.0, 1.0
HITCH_MS = 60
SEG_LEVEL, SEG_JOIN_MS, SEG_MIN_MS = 0.15, 30, 200     # トレモロの底は約 0.26
SMALL = (0, 2, 3, 4, 6, 12, 24, 48)


def step_ms(lfo):
    return STEP / LFO_STEPS[lfo] * 1000 / FS


def tri(k):
    """段の番号 -> 符号つきの段（-15〜15）"""
    k = np.asarray(k) % 64
    n = np.where(k & 16, 15 - (k & 15), k & 15)
    return np.where(k & 32, -n, n)


def chip(n, d, f):
    a = {1: 3 * n >> 2, 2: n >> 1, 3: 3 * n >> 2, 4: n >> 1}.get(d, n)
    b = a + (a >> 1 if f >> 9 else 0)
    return {1: b >> 2, 2: b >> 1, 3: b >> 1, 4: b, 5: b, 6: b << 1, 7: b << 2}[d]


FORMS = {
    'chip': chip,
    'openmsx': lambda n, d, f: n * SMALL[d] // 12,
    'openmsx-bit9': lambda n, d, f: n * SMALL[d] * (3 if f >> 9 else 2) // 24,
    'prop': lambda n, d, f: n * SMALL[d] * (1024 + f) // 12288,
}


def want_steps(form, d, f, count):
    s = tri(np.arange(count))
    return np.array([int(np.sign(x)) * FORMS[form](abs(int(x)), d, f) for x in s], dtype=float)


def segments(m, rate):
    """鳴っている範囲（ms）。SEG_JOIN_MS より短い切れ目はつなぎ、SEG_MIN_MS より短い塊（電源のポップ）は捨てる"""
    k = int(rate * 0.004)
    p = np.concatenate([[0], np.cumsum(np.concatenate([np.zeros(k // 2), m ** 2, np.zeros(k - k // 2)]))])
    env = np.sqrt(np.maximum(p[k:-1] - p[:-k - 1], 0) / k)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], (env > SEG_LEVEL * np.percentile(env, 90)).astype(int), [0]])))
    # 窓の半分だけ、頭は早く、終わりは遅く見えるので、内に寄せる
    half = k / 2 * 1000 / rate
    out = []
    for a, b in zip(edges[::2] * 1000 / rate + half, edges[1::2] * 1000 / rate - half):
        if out and a - out[-1][1] < SEG_JOIN_MS:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [(a, b) for a, b in out if b - a > SEG_MIN_MS]


def inst(z, rate):
    """(時刻〔ms〕, 瞬間の周波数〔Hz〕)。SLOPE_MS の間の位相の進みを、1ms ごとに"""
    k = int(rate * SLOPE_MS / 1000)
    ph = np.unwrap(np.angle(z))
    i = np.arange(0, len(ph) - k, rate // 1000)
    return (i + k / 2) * 1000 / rate, (ph[i + k] - ph[i]) * rate / (2 * np.pi * k)


def slope_hz(z, rate, a_ms, b_ms):
    ph = np.unwrap(np.angle(z[int(a_ms * rate / 1000):int(b_ms * rate / 1000)]))
    return float(np.polyfit(np.arange(len(ph)), ph, 1)[0] * rate / (2 * np.pi))


def find_lead(z, rate, hz, sm, count):
    """段ごとに傾きの違う折れ線を位相に当てはめて、LFO の先行（ms）を 0.1ms 刻みで決める。範囲の端に着いたら None"""
    ph = np.unwrap(np.angle(z))
    i = np.arange(int(0.005 * rate), min(int((count * sm - LEAD_MS[1]) * rate / 1000), len(ph)), rate // 500)
    t = i * 1000 / rate
    y = ph[i] - 2 * np.pi * hz * i / rate
    y -= y.mean()

    def cost(d):
        # 段の境目での位相を未知数にした折れ線。1 点に効くのは両隣の境目だけなので、正規方程式は三重対角になる
        u = np.maximum(t + d, 0) / sm
        j = u.astype(int)
        r = u - j
        n = count + 2
        diag = np.bincount(j, (1 - r) ** 2, n) + np.bincount(j + 1, r ** 2, n) + 1e-9
        off = np.bincount(j, r * (1 - r), n)[:-1]
        rhs = np.bincount(j, (1 - r) * y, n) + np.bincount(j + 1, r * y, n)
        g = np.linalg.solve(np.diag(diag) + np.diag(off, 1) + np.diag(off, -1), rhs)
        return float(np.mean((y - (1 - r) * g[j] - r * g[j + 1]) ** 2))

    coarse = np.arange(LEAD_MS[0], LEAD_MS[1] + 1.0)
    best = coarse[int(np.argmin([cost(d) for d in coarse]))]
    if best in (coarse[0], coarse[-1]):
        return None
    fine = best + np.arange(-10, 11) / 10
    return float(fine[int(np.argmin([cost(d) for d in fine]))])


def read_steps(m, rate, e, a, b):
    """dict(段の値の列, LFO の先行〔ms〕, 段 0 の周波数の注記に対する比)。長さが足りなければ None"""
    sm = step_ms(e['lfo'])
    count = min(int(sum(ms for _v, ms in e['seq']) // sm), 64)
    z = analytic(m, rate, e['hz'], a, b)
    F = 1024 + e['fnum']
    lead = find_lead(z, rate, e['hz'], sm, count)
    if count * sm - (lead or 0) > b - a + GUARD_MS / 2:
        return None
    f = [slope_hz(z, rate, max(k * sm - (lead or 0), 0) + GUARD_MS, (k + 1) * sm - (lead or 0) - GUARD_MS) for k in range(count)]
    v = np.array([F * (x / f[0] - 1) for x in f])
    # 段が 1 つも動かない音では、先行は決まらない
    return dict(vib=e['vib'], steps=v, lead=lead if np.ptp(v) > STEP_TOL else None, ratio=f[0] / e['hz'])


def fit_phase(m, rate, e, a, b, t0, t1):
    """音 (a, b) の中の [t0, t1)（録音の ms）に、LFO の三角波を当てはめる。(t0 での位相〔ms〕, 振れの大きさ, 説明できる割合)"""
    sm = step_ms(e['lfo'])
    t, fi = inst(analytic(m, rate, e['hz'], a, b), rate)
    t = t + a
    use = (t >= t0) & (t < t1)
    t, y = t[use] - t0, fi[use]
    y = 1024 * (y / np.median(y) - 1)
    offs = np.arange(0, 64 * sm, 0.5)
    s = tri(np.floor((t[None, :] + offs[:, None]) / sm).astype(int)).astype(float)
    s -= s.mean(axis=1, keepdims=True)
    yc = y - y.mean()
    r = (s @ yc) / np.sqrt(np.sum(s ** 2, axis=1) * np.sum(yc ** 2) + 1e-12)
    i = int(np.argmax(r))
    return float(offs[i]), float(np.std(yc)), float(r[i] ** 2) if r[i] > 0 else 0.0


def off_by(x, want, per):
    """位相の差（ms、-per/2〜per/2）"""
    return (x - want + per / 2) % per - per / 2


def level_db(m, rate, e, a, b, t0, t1):
    """[t0, t1)（録音の ms）の大きさの振れ（dB、5ms ごとの平均の最大 − 最小）"""
    env = 20 * np.log10(np.abs(analytic(m, rate, e['hz'], a, b)) + 1e-12)
    env = env[int((t0 - a) * rate / 1000):int((t1 - a) * rate / 1000)]
    k = int(rate * 0.005)
    q = env[:len(env) // k * k].reshape(-1, k).mean(axis=1)
    return float(q.max() - q.min())


def hitched(e, a, b):
    return b - a > sum(ms for _v, ms in e['seq']) + HITCH_MS


def pick(cands):
    """[{候補: 見込みとの差が許容の中か}] の、全部で合う候補が 1 つだけならその名前"""
    ok = [c for c in cands[0] if all(x.get(c) for x in cands)]
    return ok[0] if len(ok) == 1 else '?'


def judge_clock(heads, read):
    """音の頭（ms）と先行から (答え, 説明の行)"""
    got = [(a, r) for a, r in zip(heads, read) if r and r['vib'] >= CLOCK_VIB]
    if not got or any(r['lead'] is None for _a, r in got):
        return '?', []
    leads = np.array([r['lead'] for _a, r in got])
    ratio = float(np.median([r['ratio'] for _a, r in got]))      # 録音機とチップのクロックの比
    edge = np.array([a - r['lead'] for a, r in got]) * ratio * FS / 1000
    focus = float(np.abs(np.exp(2j * np.pi * edge / TICK).mean()))
    text = [f'LFO の先行 {leads.min():.1f}〜{leads.max():.1f}ms、{TICK} サンプルの格子への集まり具合 R = {focus:.3f}（{len(got)} 音）']
    if np.max(np.abs(leads)) <= LEAD_TOL_MS:
        return 'reset', text
    room = TICK * 1000 / FS + LEAD_TOL_MS
    return 'free' if focus >= TICK_R and leads.min() >= -LEAD_TOL_MS and leads.max() <= room else '?', text


def judge_steps(read):
    """[(音, 段の値)] から (答え, 説明の行)"""
    if any(v is None for _e, v in read):
        return '?', ['長さの足りない音がある']
    if all(np.max(np.abs(v)) <= STEP_TOL for _e, v in read):
        return 'none', []
    total = sum(len(v) for _e, v in read)
    bad = {}
    for form in FORMS:
        bad[form] = []
        for e, v in read:
            w = want_steps(form, e['vib'], e['fnum'], len(v))
            bad[form] += [(e['name'], int(k), v[k], w[k]) for k in np.flatnonzero(np.abs(v - w) > STEP_TOL)]
    lines = []
    for form in sorted(bad, key=lambda x: len(bad[x])):
        ex = '・'.join(f'{n} の段 {k}（{x:.2f}、式は {w:.0f}）' for n, k, x, w in bad[form][:3])
        lines.append(f'{form}：合わない段 {len(bad[form])} / {total}' + (f'  例 {ex}' if ex else ''))
    return pick([{f: not b for f, b in bad.items()}]), lines


def judge_wav(patch, wav):
    """((音ごとの行, 群ごとの答え, 段の値, 式ごとの行), None) か (None, 止めた理由)"""
    expect = json.loads(Path(patch).read_text(encoding='utf-8'))['_opl4vibstep']
    x, rate = notes.read_wav(wav)
    m = notes.highpass(x.mean(axis=1, keepdims=True), rate)[:, 0]
    segs = segments(m, rate)
    pieces = [2 if e['kind'] == 'rekey' else 1 for e in expect]
    if len(segs) != sum(pieces):
        return None, f'音の数が譜面と合わない（録音 {len(segs)}、譜面 {sum(pieces)}）'
    it = iter(segs)
    parts = [[next(it) for _ in range(n)] for n in pieces]
    rows, read, raw, heads, cands, still, am = [], [], [], [], {'mid': [], 'rekey': [], 'early': []}, [], {}
    for e, seg in zip(expect, parts):
        a, b = seg[0]
        kind, ms = e['kind'], [s[1] for s in e['seq']]
        per = 64 * step_ms(e['lfo'])
        if kind == 'steps':
            r = read_steps(m, rate, e, a, b)
            raw.append(r)
            heads.append(a)
            read.append((e, r and r['steps']))
            rows.append((e['name'], '長さが足りない' if r is None else
                         f"先行 {'   -' if r['lead'] is None else format(r['lead'], '4.1f')}ms  "
                         + ' '.join(f'{x:.2f}' for x in r['steps'])))
        elif kind == 'mid':
            if hitched(e, a, b):
                cands[kind].append({})
                still.append('?')
                rows.append((e['name'], f'音の長さが {b - a:.0f}ms（譜面は {sum(ms)}ms）。途中で引っかかった'))
                continue
            p0, s0, r0 = fit_phase(m, rate, e, a, b, a + 25, a + ms[0] - 20)
            _p, s1, _r = fit_phase(m, rate, e, a, b, a + ms[0] + HITCH_MS, a + ms[0] + ms[1] - 20)
            w0 = b - ms[2] + 25
            p2, _s, r2 = fit_phase(m, rate, e, a, b, w0, b - 25)
            still.append('?' if r0 < FIT_MIN else 'stop' if s1 < STILL_RATIO * s0 else 'run')
            # 終わりから測る。眠りの伸びが、書き込みのたびに足されるため
            rel = b - ms[2]
            phase = (p2 - (w0 - rel)) % per
            head = (p0 - 25) % per
            want = {'zero': 0.0, 'freeze': head + ms[0], 'behind': head + rel - a}
            d = {c: off_by(phase, x, per) for c, x in want.items()}
            cands[kind].append({c: r2 >= FIT_MIN and abs(x) <= 40 for c, x in d.items()})
            rows.append((e['name'], f'立てている間の振れ {s1 / max(s0, 1e-9):.3f} 倍、下ろした所の位相 {phase:.0f}ms（見込み '
                         + '・'.join(f'{c} {x % per:.0f}' for c, x in want.items()) + '）'))
        elif kind == 'rekey':
            a1, b1 = seg[1]
            p0, _s, r0 = fit_phase(m, rate, e, a, b, a + 25, b - 25)
            p1, _s, r1 = fit_phase(m, rate, e, a1, b1, a1 + 25, b1 - 25)
            head, phase = (p0 - 25) % per, (p1 - 25) % per
            want = {'run': head + a1 - a, 'zero': 0.0, 'freeze': head + b - a}
            cands[kind].append({c: min(r0, r1) >= FIT_MIN and abs(off_by(phase, x, per)) <= 15 for c, x in want.items()})
            rows.append((e['name'], f'2 つ目の音の頭の位相 {phase:.1f}ms（見込み '
                         + '・'.join(f'{c} {x % per:.1f}' for c, x in want.items()) + '）'))
        elif kind == 'early':
            p0, _s, r0 = fit_phase(m, rate, e, a, b, a + 25, b - 25)
            phase = (p0 - 25) % per
            d = {'run': off_by(phase, ms[0] + 15, per), 'zero': off_by(phase, 0, per)}
            cands[kind].append({c: r0 >= FIT_MIN and abs(x) <= 25 for c, x in d.items()})
            rows.append((e['name'], f'音の頭の位相 {phase:.1f}ms（見込み run {ms[0]}〜{ms[0] + 30}・zero 0）'))
        else:
            if len(ms) == 1:
                am[e['name']] = level_db(m, rate, e, a, b, a + 20, b - 20)
            elif hitched(e, a, b):
                am[e['name']] = None
            else:
                am[e['name']] = level_db(m, rate, e, a, b, a + ms[0] + HITCH_MS, a + ms[0] + ms[1] - 10)
            v = am[e['name']]
            rows.append((e['name'], '途中で引っかかった' if v is None else f'大きさの振れ {v:.2f}dB'))
    form, lines = judge_steps(read)
    clock, text = judge_clock(heads, raw)
    lines += text
    mid = still[0] if len(set(still)) == 1 else '?'
    if mid == 'stop':
        mid += '/' + pick(cands['mid'])
    held = [v for k, v in am.items() if k != 'am_run']
    tremolo = '?'
    if am['am_run'] >= AM_RUN_DB and None not in held:
        tremolo = 'stop' if max(held) <= AM_STILL_DB else 'run' if min(held) >= AM_RUN_DB else '?'
    answers = [('段の値の式', form), ('LFO の刻みの時計', clock), ('鳴っている途中の LFO のリセット', mid), ('鳴らし直した音の LFO', pick(cands['rekey'])),
               ('リセットを下ろした後の LFO', pick(cands['early'])), ('リセットの間のトレモロ', tremolo)]
    return (rows, answers, read, lines), None


def main():
    ap = argparse.ArgumentParser(description='OPL4 の AWM のビブラートの段の試験を、鳴らした WAV から測る')
    ap.add_argument('patch')
    ap.add_argument('wavs', nargs='+')
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    takes = []
    for wav in a.wavs:
        print(f'== {wav}')
        res, why = judge_wav(a.patch, wav)
        if why:
            print(f'  {why}。この録音の判定は使わない')
            continue
        rows, answers, read, lines = res
        for n, text in rows:
            print(f'  {n:14s} {text}')
        good = [v for _e, v in read if v is not None]
        if good:
            print(f'  整数からの外れの最大 {max(float(np.max(np.abs(v - np.round(v)))) for v in good):.2f}')
        for t in lines:
            print(f'  {t}')
        for k, v in answers:
            print(f'  {k}：{v}')
        takes.append(answers)
    if len(takes) > 1:
        print(f'== 回をまとめて（{len(takes)} 回）')
        for i, (k, _v) in enumerate(takes[0]):
            print(f'  {k}：' + ' / '.join(t[i][1] for t in takes))


if __name__ == '__main__':
    main()
