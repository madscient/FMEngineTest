"""OPNA の SSG-EG の試験（mkssgeg.py の patches/opnassgeg.json）を、鳴らした WAV から測り、2 つの見込みと比べる。

    py ssgeg.py patches/opnassgeg.json WAV [WAV ...] [--offline]

位置：MARK1・MARK2 は opzkey.locate() で決める（その間隔から書き込み 1 件の時間も決める）。H と W は音程では追い直さない。H は
  50ms ごとに同じ音程が続く。W は H の 100 音符の後にあり、音符ごとの眠りの誤差が積もって、音程で探す幅の外に出ることがある。
  W は、MARK1 と MARK2 の間で、W の音程の大きさ（band_level()：20ms のハン窓、1ms ごと）を W_SMOOTH_MS でならし、最大から
  W_DB 下を W_MIN_MS 以上越える高まりを拾う（A と B は鳴り続けるので 1 つの高まりになり、組の間は休む）。高まりの数が W の組の
  数と違えば判定しない。A の頭は、高まりの頭の前後 W_REFINE_MS で、ならす前の大きさが初めて最大から W_ONSET_DB 下を越えた所。
  B の頭は、A の頭から A の長さと書き込み 1 件の後。帯域を FFT で切る包絡は、急な立ち上がりの前にも揺れが出て頭が早く出るうえ、
  W の前の H の音符（330Hz）が漏れるので、位置決めには使わない
H（反転して保持するモード）：MARK1 の尻の H_AFTER_MARK_MS 後から、W の最初の A の頭の H_BEFORE_W_MS 前までの包絡（H の音程の
  1/1.6〜1.6 倍だけを通し、2ms の平均）で、H の包絡の上位 5% の値から −HOLD_DB 下を越える塊を拾う。塊ごとに越えている長さを
  測り、LOUD_MS 以上なら「鳴る」、QUIET_MS 未満なら「消える」、その間は「?」とする。減衰で 0dB まで上るのに約 4ms かかり、
  保持で消える音符はそこで落ちる
  見込み：ymfm は全部鳴る（保持で減衰量を 200h に揃える）。Nuked-OPN2 は一部が消える（200h を越えて 204h で止まった音符。
  どの音符かは EG の刻みの位相で決まる）
W（鳴っている途中の書き換え）：A と B の包絡（W の音程、2ms の平均）の、頭 HEAD_MS と尻 TAIL_MS を除き、1ms ごとに平均して、
  包絡の最大から WINDOW_DB 下までの部分で、隣どうしの差の向きを数える。のこぎりの跳ね（1ms で JUMP_DB を越える差。のこぎりの
  傾きは約 1.3dB/ms）は数えない。上りの割合が UP_FRAC 以上で「上り」、1 − UP_FRAC 以下で「下り」、間は「?」
  見込み：反転していればのこぎりは上り、していなければ下り。A は前の SSG-EG の bit2 で決まる（00h は SSG-EG を使わないので
  「-」）。B は、ymfm なら A のキーオンで決めた向きのまま（00h から書き換えたときは下り）、Nuked-OPN2 なら後の SSG-EG の bit2 の
  向き。判定は B の向きがどちらの見込みに合うか（ymfm・nuked・both・neither）
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import notes
import opzkey

HOLD_DB = 20
LOUD_MS, QUIET_MS = 20, 10
MERGE_MS = 3          # H：これより短い切れ目は同じ塊とみなす（0dB 付近の波の打ち消し）
H_AFTER_MARK_MS, H_BEFORE_W_MS = 50, 10
W_SMOOTH_MS, W_DB, W_MIN_MS = 50, 20, 300
# 組の中の切れ目はつなぐ。SSG-EG を使わない A（00h）は SL 15 まで下がり、大きさが W_DB より下に 140ms ほど沈む。組の間は
# 200ms 以上休む
W_MERGE_MS = 180
# 反転で始まるのこぎり（0Ch）は底から上るので、A の頭が 20ms ほど遅れて出る。HEAD_MS で頭を除くので、向きの数え方には響かない
W_REFINE_MS, W_ONSET_DB = 60, 25
HEAD_MS, TAIL_MS = 20, 10
WINDOW_DB, JUMP_DB = 15, 3
UP_FRAC = 0.7


def runs(above, rate, merge_ms=MERGE_MS):
    """真の続く区間を (始まり, 終わり) の標本で返す。merge_ms より短い切れ目はつなぐ"""
    edges = np.flatnonzero(np.diff(np.concatenate([[0], above.astype(int), [0]])))
    rs = list(zip(edges[0::2], edges[1::2]))
    gap = int(rate * merge_ms / 1000)
    out = []
    for a, b in rs:
        if out and a - out[-1][1] < gap:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def band_level(m, rate, f, a_ms, b_ms, frame_ms=20):
    """[a_ms, b_ms) で、20ms のハン窓に入る音程 f の大きさ（dB）を 1ms ごとに。窓の中心の時刻（ms）と並べて返す"""
    n = int(rate * frame_ms / 1000)
    hop = int(rate / 1000)
    a, b = max(int(a_ms * rate / 1000), 0), min(int(b_ms * rate / 1000), len(m))
    seg = m[a:b]
    if len(seg) < n:
        return np.zeros(0), np.zeros(0)
    win = np.hanning(n) * np.exp(-2j * np.pi * f * np.arange(n) / rate)
    frames = np.lib.stride_tricks.sliding_window_view(seg, n)[::hop]
    lv = 20 * np.log10(np.abs(frames @ win) + 1e-12)
    t = (a + np.arange(len(lv)) * hop + n / 2) * 1000 / rate
    return t, lv


def find_w(m, rate, f, a_ms, b_ms):
    """[a_ms, b_ms) の W の組ごとの A の頭（ms）"""
    t, lv = band_level(m, rate, f, a_ms, b_ms)
    if len(lv) == 0:
        return []
    sm = np.convolve(lv, np.ones(W_SMOOTH_MS) / W_SMOOTH_MS, mode='same')
    out = []
    for s, e in runs(sm > sm.max() - W_DB, 1000, merge_ms=W_MERGE_MS):
        if e - s < W_MIN_MS:
            continue
        i0, i1 = max(s - W_REFINE_MS, 0), min(s + W_REFINE_MS + W_MIN_MS, len(lv))
        part = lv[i0:i1]
        out.append(t[i0 + int(np.argmax(part > part.max() - W_ONSET_DB))])
    return out


def judge_h(m, rate, a_ms, b_ms, f):
    a, b = int(a_ms * rate / 1000), int(b_ms * rate / 1000)
    env = opzkey.envelope(m, rate, f, max(a, 0), min(b, len(m)))
    ref = np.percentile(env, 95)
    out = []
    for s, e in runs(env > ref - HOLD_DB, rate):
        ms = (e - s) * 1000 / rate
        out.append('loud' if ms >= LOUD_MS else 'quiet' if ms < QUIET_MS else '?')
    return out


def direction(env, rate):
    k0, k1 = int(rate * HEAD_MS / 1000), len(env) - int(rate * TAIL_MS / 1000)
    # 1ms ごとに平均してから差を取る。標本ごとの差には包絡の細かい揺れが混ざり、下りののこぎりでも上りが 3 割ほど出る。
    # のこぎりの下の方は包絡が平らに揺れるので、最大から WINDOW_DB 以内だけを数える
    blk = int(rate / 1000)
    n = (k1 - k0) // blk
    if n < 3:
        return '?', 0.0
    seg = env[k0:k0 + n * blk].reshape(n, blk).mean(axis=1)
    keep = seg[:-1] >= seg.max() - WINDOW_DB
    d = np.diff(seg)[keep]
    d = d[np.abs(d) < JUMP_DB]
    if len(d) == 0:
        return '?', 0.0
    up = float(np.mean(d > 0))
    return ('up' if up >= UP_FRAC else 'down' if up <= 1 - UP_FRAC else '?'), up


def expected(before, after):
    """(A の向き, B の ymfm の見込み, B の Nuked-OPN2 の見込み)"""
    inv = lambda v: 'up' if v & 4 else 'down'
    a = inv(before) if before & 8 else '-'
    return a, (inv(before) if before & 8 else 'down'), inv(after)


def judge_w(m, rate, cases, starts, note_ms, w):
    rows = []
    for (a, b), start in zip(cases, starts):
        on_a = start
        on_b = start + note_ms[a['name']] + w
        res = []
        for on, n in ((on_a, a['name']), (on_b, b['name'])):
            seg = (int(on * rate / 1000), int((on + note_ms[n]) * rate / 1000))
            res.append(direction(opzkey.envelope(m, rate, b['hz'], *seg), rate))
        ea, ey, en = expected(b['before'], b['ssg'])
        (da, ua), (db, ub) = res
        ok_y, ok_n = db == ey, db == en
        verdict = 'both' if ok_y and ok_n else 'ymfm' if ok_y else 'nuked' if ok_n else 'neither'
        rows.append(dict(name=a['name'][:-1], before=b['before'], after=b['ssg'], a=da, ua=ua, b=db, ub=ub,
                         ea=ea, ey=ey, en=en, verdict=verdict))
    return rows


def judge_wav(patch, wav, offline):
    expect = json.loads(Path(patch).read_text(encoding='utf-8'))['_ssgeg']
    sched = notes.schedule(patch)
    note_ms = {next(e['name'] for e in expect if e['label'] == s['label']): s['note'] for s in sched if s['ch'] != 99}
    x, rate = notes.read_wav(wav)
    x = notes.highpass(x, rate)
    times, w, why = opzkey.locate(patch, sched, expect, x, rate, offline, lambda n: n.startswith('MARK'))
    if why:
        return None, why
    m = x.mean(axis=1)
    ws = [e for e in expect if e['group'] == 'W']
    cases = list(zip(ws[0::2], ws[1::2]))
    starts = find_w(m, rate, ws[0]['hz'], times['MARK1'][1] + H_AFTER_MARK_MS, times['MARK2'][0] - H_BEFORE_W_MS)
    if len(starts) != len(cases):
        return None, f"W の音程の高まりが {len(starts)}（組は {len(cases)}）で、W の位置が決まらない"
    hs = [e for e in expect if e['group'] == 'H']
    hn = judge_h(m, rate, times['MARK1'][1] + H_AFTER_MARK_MS, starts[0] - H_BEFORE_W_MS, hs[0]['hz'])
    names = [next(e['name'] for e in expect if e['label'] == s['label']) if s['ch'] != 99 else None for s in sched]
    tl = dict(zip(names, opzkey.timeline(patch, sched, w)))
    shifts = [s - (times['MARK2'][0] - (tl['MARK2'][0] - tl[a['name']][0])) for s, (a, _b) in zip(starts, cases)]
    return ((hn, len(hs)), judge_w(m, rate, cases, starts, note_ms, w), w, shifts), None


def main():
    ap = argparse.ArgumentParser(description='OPNA の SSG-EG の試験を、鳴らした WAV から測る')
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
        (hn, hcount), wrows, w, shifts = res
        if not a.offline:
            print(f"  書き込み 1 件の時間 {w:.3f}ms")
        print("  W の A の頭の、見込みからの差（ms）：" + ' '.join(f"{s:+.0f}" for s in shifts))
        loud, quiet = hn.count('loud'), hn.count('quiet')
        print(f"  H：音符 {len(hn)}（パッチは {hcount}）、鳴る {loud}、消える {quiet}、? {len(hn) - loud - quiet}"
              + ('' if len(hn) == hcount else '。数が合わないので音符の番号は使わない'))
        if len(hn) == hcount and quiet:
            print("    消えた音符：" + ' '.join(str(i + 1) for i, v in enumerate(hn) if v == 'quiet'))
        print(f"  W：{'区間':4s} {'書き換え':10s} {'A':>5s} {'上り':>5s} {'B':>5s} {'上り':>5s}  見込み A / B(ymfm) / B(nuked)  判定")
        for r in wrows:
            print(f"     {r['name']:4s} {r['before']:02X}h->{r['after']:02X}h   {r['a']:>5s} {r['ua']:5.2f} {r['b']:>5s} {r['ub']:5.2f}"
                  f"  {r['ea']} / {r['ey']} / {r['en']}  {r['verdict']}")
        takes.append(dict(h=hn if len(hn) == hcount else None, w={r['name']: r['verdict'] for r in wrows}))
    if len(takes) > 1:
        wd = [n for n in takes[0]['w'] if len({t['w'][n] for t in takes}) > 1]
        print(f"== 回をまとめて：W の判定が回ごとに違う区間 {len(wd)}" + (f"（{'・'.join(wd)}）" if wd else ''))
        hs = [t['h'] for t in takes if t['h'] is not None]
        if len(hs) > 1:
            print("   H の消えた音符の数：" + '・'.join(str(h.count('quiet')) for h in hs))


if __name__ == '__main__':
    main()
