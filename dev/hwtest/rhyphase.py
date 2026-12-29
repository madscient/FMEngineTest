"""OPL 系と OPLL のリズムの HH・シンバル・SD の位相が、どのビットから作られるかを実機で測る。

    py rhyphase.py plan CHIP                       書き込みの列を出す（CHIP は y8950・opl2・opl・opl3・opl4・opll・opll2）
    py rhyphase.py model CHIP SIM DIR [--takes 3]  模型に同じ書き込みを流す（SIM は pgref/ymfmsim.cpp か pgref/opllsim.c を組んだ exe）
    py rhyphase.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3] [--re1]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける。
                                                   RE1 のマザーは --port "RE1:デスクリプション"
    py rhyphase.py show CHIP WAV ...               録音 1 本ずつの、区間ごとの測定値
    py rhyphase.py tally CHIP DIR                  DIR の録音をまとめ、書き込みの遅れなかった区間だけで数える

HH とシンバルの位相は、HH のオペレータの位相（h）とシンバルのオペレータの位相（t）のビットから作った 1 ビットで、2 つの値の間を
行き来する。音程をごく低くすると、そのビットの並びが方形波としてそのまま録れる。HH とシンバルを同時に鳴らすと 2 つの位相が 0 から
始まるので、どの瞬間の h・t も計算で分かる。h の b2・b3・b7 と t の b3・b5 の 32 通りの組ごとに波形の高さを当てはめて、
真理値表を録音から直に読む。見込みの式は、表を読んだ後で突き合わせるだけに使う。

HH と SD にはノイズが混ざるので、テストレジスタでノイズを留めて鳴らす。大きさは TOM（ふつうの正弦波）と比べる。OPLL の音色は
書き換えられないので、大きさは比べない。

鳴らす部分は pgstop.py と共通。
"""
import numpy as np
import pgstop as P
from pgstop import MARK, STEP

HOLD, SKIP = .16, .004                   # 1 打の長さと、当てはめに使わない頭（秒）
LEVEL = 0x20                             # 太鼓の TL。出力が 2 倍になるので、目印の音より 6 dB 下げて揃える
HH, CY, TOM, SD = 1, 2, 4, 8             # BDh（OPLL は 0Eh）のビット
SLOT = {HH: 0x11, SD: 0x14, TOM: 0x12, CY: 0x15}
PAIRS = {'a': (86, 298), 'b': (122, 186)}        # h と t の 1 標本ごとの増分の半分（位相の 1 周が 2^20 のとき）
SWING = 188                              # SD の区間の h の増分の 16 分の 1
CHIPS = ('y8950', 'opl2', 'opl', 'opl3', 'opl4', 'opll', 'opll2')
BITS = ('h2', 'h3', 'h7', 't3', 't5')
FORM = {
    '真ん中が h3 ^ t5': lambda b: b['h2'] ^ b['h7'] | b['h3'] ^ b['t5'] | b['t3'] ^ b['t5'],
    '真ん中が h3': lambda b: b['h2'] ^ b['h7'] | b['h3'] | b['t3'] ^ b['t5'],
}


def rate(C):
    return P.OPLL.clock / 72 if opll(C) else C.f1 * 2 ** 20 / (C.fnum * 2 ** C.block)


def opll(C):
    return issubclass(C, P.OPLL)


def newer(C):
    return issubclass(C, (P.OPL3, P.OPL4))


def songs(C):
    """[(名前, 鳴らす太鼓, 聞く太鼓, h, t, 波形, ノイズを留めるか, NEW)]。h・t は増分"""
    one = lambda new, wave=0: [(f'CY {k}', HH | CY, CY, *PAIRS[k], wave, 0, new) for k in PAIRS]
    held = lambda new: [(f'HH {k}', HH | CY, HH, *PAIRS[k], 0, 1, new) for k in PAIRS] + [('SD', HH | SD, SD, SWING * 8, 298, 0, 1, new)]
    if opll(C):
        return one(0) + held(0)
    tom = lambda new: [('TOM', TOM, TOM, 86, 600 * 8, 0, 0, new)]
    if not newer(C):
        return tom(0) + one(0) + held(0)
    return tom(0) + one(0) + tom(1) + one(1) + [(f'CY {k}、波形 {w}', HH | CY, CY, *PAIRS[k], w, 0, 1) for w in (4, 6) for k in PAIRS] + held(1)


def pitch(C, h, t):
    """チャンネル 8・9 の音程。h・t は、位相の 1 周が 2^20 のときの増分の半分"""
    out = []
    for c, inc in ((7, h), (8, t)):
        block = 0
        while inc > 511 or (inc > 299 and inc % 2 == 0):
            inc, block = inc // 2, block + 1
        out += C.pitch(c, block, inc) if opll(C) else [(0xA0 + c, inc & 255), (0xB0 + c, (block + 1) << 2 | inc >> 8)]
    return out


def build(C):
    """(時刻, 番地, 値) の列と、区間 [(songs の 1 行, 始まり, 鳴り始め, 離す)]"""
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
    drum, hold = (0x0E, 2) if opll(C) else (0xBD, 2 if newer(C) else 0x80)
    if opll(C):
        t = put(t, [(0x30, 0x0F), (0x36, 0x0F), (drum, 0x20)])
    else:
        t = put(t, [(drum, 0x20), (0xC7, 0x30 * newer(C)), (0xC8, 0x30 * newer(C))]
                + [(base + s, v) for s in SLOT.values() for base, v in ((0x20, 0x21), (0x40, 0x3F), (0x60, 0xF0), (0x80, 0x0F))])
    was = None
    for row in songs(C):
        name, keys, listen, h, tc, wave, still, new = row
        start = t
        regs = pitch(C, h, tc) + [(C.test, hold if still else 0)]
        if opll(C):
            loud = lambda d: 2 if d == listen else 0x0F
            regs += [(0x37, loud(HH) << 4 | loud(SD)), (0x38, loud(TOM) << 4 | loud(CY))]
        else:
            if newer(C) and new != was:
                regs = [(0x105, new)] + regs
                was = new
            # 聞かない太鼓は、鳴らすのは位相を 0 に戻すためだけなので、アタックを 0 にして黙らせる
            regs += [w for d, s in SLOT.items() for w in ((0x40 + s, LEVEL if d == listen else 0x3F), (0x60 + s, 0xF0 if d == listen else 0))] + [(0xE0 + SLOT[CY], wave)] * (new or newer(C))
        t = put(t, regs) + .02
        ev += [(t, drum, 0x20 | keys), (t + HOLD, drum, 0x20)]
        seg.append((row, start, t, t + HOLD))
        # OPLL の音色は離しても長く残り、残っている間に打つと、2 つの位相が別々の時刻に 0 に戻る
        t += HOLD + (1.6 if opll(C) else .05)
    t = put(t, [(drum, 0), (C.test, 0)])
    return ev, seg, t + .05


# ---- 測る

def smooth(X, n):
    """n 標本の移動平均。X は (標本, 列)"""
    S = np.concatenate([np.zeros((1, X.shape[1])), np.cumsum(X, axis=0)])
    i = np.arange(len(X))
    lo, hi = np.maximum(i - n // 2, 0), np.minimum(i + n // 2 + 1, len(X))
    return (S[hi] - S[lo]) / (hi - lo)[:, None]


def high(X, fs):
    """録音の口の直流止めの影響を消すため、録音と見込みの両方から、同じ移動平均を引く"""
    return X - smooth(X, int(.003 * fs))


def phases(C, row, u):
    """鳴り始めから u 秒の h・t の 10 ビット"""
    n = np.floor(u * rate(C)).astype(np.int64)
    return (n * row[3] * 2 >> 10) & 1023, (n * row[4] * 2 >> 10) & 1023


def states(C, row, u):
    h, t = phases(C, row, u)
    if row[2] == SD:
        return h >> 8 & 3, 4
    b = [h >> 2 & 1, h >> 3 & 1, h >> 7 & 1, t >> 3 & 1, t >> 5 & 1]
    return sum(v << k for k, v in enumerate(b)), 32


def design(C, row, u, fs, parts=4):
    """状態ごとの列。1 標本の中の境目は parts に割って平均する"""
    k, n = states(C, row, (u[:, None] + (np.arange(parts) - (parts - 1) / 2) / parts / fs).clip(0))
    A = np.zeros((len(u), n))
    for i in range(parts):
        A[np.arange(len(u)), k[:, i]] += 1 / parts
    A[u < 0] = 0
    return A


def solve(A, y, g):
    """g(t) × (A の列の重ね合わせ) を y に当てる。(列の高さ, 説明できた割合)"""
    G = A * g[:, None]
    c = np.linalg.pinv(G.T @ G, rcond=1e-6) @ (G.T @ y)
    r = y - G @ c
    return c, 1 - (r @ r) / (y @ y)


def read_table(C, x, fs, at, row, near=None):
    """録音の at 秒から鳴る 1 打。(状態ごとの高さ, 割合, 位置のずれ ms, 音の大きさの変わり方)"""
    i, n = int((at + SKIP) * fs), int((HOLD - SKIP - .006) * fs)
    t = np.arange(i, i + n) / fs - at
    y = high(x[i:i + n, None], fs)[:, 0]
    # 大きさは 10 ms ごとの実効値から始め、当てはめた波形との比で 2 度直す
    knots = np.arange(t[0], t[-1] + .01, .01)

    def gains(num, den):
        w = np.clip(1 - np.abs(t[:, None] - knots) / .01, 0, 1)
        return np.interp(t, knots, (w.T @ num) / np.maximum(w.T @ den, 1e-12))
    g = np.sqrt(np.maximum(gains(y * y, np.ones_like(y)), 1e-12)) if opll(C) else np.ones_like(y)
    # 位置は、頭の 45 ms だけで粗く探してから、全体で 1 標本の 5 分の 1 まで詰める
    d = .002 if near is None else near
    for step, span, m, parts in ((1 / rate(C), .006 if near is None else .0008, int(.045 * fs), 1), (.2 / rate(C), 1.2 / rate(C), n, 4)):
        top = high(y[:m, None], fs)[:, 0] if m < n else y
        d = max((solve(high(design(C, row, t[:m] - v, fs, parts), fs), top, g[:m])[1], v) for v in np.arange(d - span, d + span, step))[1]
    A = high(design(C, row, t - d, fs), fs)
    c, r = solve(A, y, g)
    if opll(C):
        for _ in range(2):
            p = A @ c
            g = gains(y * p, p * p)
            c, r = solve(A, y, g)
    return c, r, 1000 * d


def bits():
    k = np.arange(32)
    return {name: k >> i & 1 for i, name in enumerate(BITS)}


def look(C, path):
    x, fs, t0, late = P.read(path)
    out, tom = [], {}
    for row, start, on, off in build(C)[1]:
        ok = P.on_time(late, start - .001, off + .001)
        if row[2] == TOM:
            f = row[4] * 2 * rate(C) / 2 ** 20
            fits = [(P.fit(x, fs, t0 + on + .02, t0 + off - .01, f * (1 + p)), f * (1 + p)) for p in np.arange(-3e-4, 3e-4, 2e-5)]
            (a, ph, rest), f = min(fits, key=lambda q: q[0][2])
            # 鳴り始めは sin の 0 度。録音の極性が逆なら 180 度
            deg = np.degrees((ph[0] + 2 * np.pi * f * (t0 + on) + np.pi) % (2 * np.pi) - np.pi)
            tom[row[7]] = 10 ** (a[0] / 20) * (1 if abs(deg) < 90 else -1)
            out.append((row, ok, dict(level=a[0], start=deg, rest=rest - a[0])))
            continue
        # SD は h8 だけの方形波で、半周期（1.75 ms）ずれても裏返しに合ってしまう。ほかの区間の位置のまわりだけで探す
        near = np.median([o['d'] for _, fine, o in out if fine and 'd' in o]) / 1000 if row[2] == SD else None
        c, r, d = read_table(C, x, fs, t0 + on, row, near)
        one = dict(r=r, d=d)
        if row[2] == SD:
            c = c - c.mean()
            one['low'], one['high'], one['other'] = c[[0, 2]].mean(), c[[1, 3]].mean(), abs(c[2] - c[0]) + abs(c[3] - c[1])
        else:
            c = c - (c.max() + c.min()) / 2
            up = c > 0
            # 表のどちらの側が「1」かは決まらないので、見込みとの食い違いの少ない側で数える
            miss = {(name, s): int((up != (f(bits()) == s)).sum()) for name, f in FORM.items() for s in (0, 1)}
            one['bad'] = {name: min(miss[name, 0], miss[name, 1]) for name in FORM}
            one['up'], one['gap'] = up, (c[up].mean() - c[~up].mean(), c[up].min() - c[~up].max())
            # 符号は、いちばん合う式の「1」の側から見る
            one['step'] = one['gap'][0] * (1 if min(miss, key=miss.get)[1] else -1)
        if row[7] in tom:
            one['tom'] = tom[row[7]]
        out.append((row, ok, one))
    return out, P.about(path, x, fs, late)


def say(row, one):
    if row[2] == TOM:
        return f'{one["level"]:.1f} dBFS、鳴り始めの位相 {one["start"]:+.0f} 度、残り {one["rest"]:.1f} dB'
    head = f'説明できた割合 {one["r"]:.3f}、ずれ {one["d"]:.2f} ms、'
    size = lambda v: f'{v / one["tom"]:+.3f}' if 'tom' in one else f'{v:+.4f}'
    if row[2] == SD:
        return head + f'h8 = 1 の高さ − h8 = 0 の高さ {size(one["high"] - one["low"])}（h9 での差 {abs(one["other"]):.4f}）'
    return head + '食い違う組 ' + '、'.join(f'{name} {n}' for name, n in one['bad'].items()) \
        + f'／32。1 の高さ − 0 の高さ {size(one["step"])}、2 つの高さの間の隙間 {one["gap"][1] / one["gap"][0]:.2f}'


def label(row):
    return f'NEW = {row[7]}、{row[0]}' if row[7] else row[0]


def judge(C, path):
    out, head = look(C, path)
    print(head)
    print('   高さは、TOM の正弦波の振幅を 1 とした値（OPLL は録音の値のまま）')
    for row, ok, one in out:
        print(f'   {label(row)}：{say(row, one)}' + ('' if ok else '  遅れ'))


def tally(C, paths):
    got, dropped = {}, 0
    for path in paths:
        for k, (row, ok, one) in enumerate(look(C, path)[0]):
            dropped += not ok
            if ok:
                got.setdefault(k, (row, []))[1].append(one)
    print(f'録音 {len(paths)} 本、遅れで外した区間 {dropped}')
    span = lambda v, f: f'{min(v):{f}}〜{max(v):{f}}'
    for row, r in got.values():
        if row[2] == TOM:
            print(f'   {label(row)}：{span([o["level"] for o in r], ".1f")} dBFS、鳴り始めの位相 {span([o["start"] for o in r], "+.0f")} 度（{len(r)} 本）')
            continue
        line = f'   {label(row)}：説明できた割合 {span([o["r"] for o in r], ".3f")}、'
        step = [(o['step'] if 'step' in o else o['high'] - o['low']) / o.get('tom', 1) for o in r]
        if row[2] != SD:
            same = len({tuple(o['up']) for o in r}) == 1
            line += '食い違う組 ' + '、'.join(f'{name} {span([o["bad"][name] for o in r], "d")}' for name in FORM) + f'／32（表は{"録音どうしで同じ" if same else "録音ごとに違う"}）、'
        print(line + f'1 の高さ − 0 の高さ {span(step, "+.3f")}（{len(r)} 本）')


class Song:
    name, file, model_gain = 'rhyphase', __file__, 4
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, CHIPS)
