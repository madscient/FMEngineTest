"""OPNA の SSG-EG の試験（mkssgeg.py の patches/opnassgeg.json）を、鳴らした WAV から測り、2 つの見込みと比べる。

    py ssgeg.py patches/opnassgeg.json WAV [WAV ...] [--offline]

位置は opzkey.locate() で決める（MARK1・MARK2 で書き込み 1 件の時間を決め、MARK と W の A の区間は音程の立ち上がりで追い直す）。
H の区間は 50ms ごとに同じ音程が続くので追い直さず、包絡から音符を拾う。

H（反転して保持するモード）：H001 の頭から H100 の尻までの包絡（H の音程の 1/1.6〜1.6 倍だけを通し、2ms の平均）で、
  H の包絡の上位 5% の値から −HOLD_DB 下を越える塊を拾う。塊ごとに越えている長さを測り、LOUD_MS 以上なら「鳴る」、QUIET_MS
  未満なら「消える」、その間は「?」とする。減衰で 0dB まで上るのに約 4ms かかり、保持で消える音符はそこで落ちる
  見込み：ymfm は全部鳴る（保持で減衰量を 200h に揃える）。Nuked-OPN2 は一部が消える（200h を越えて 204h で止まった音符。
  どの音符かは EG の刻みの位相で決まる）
W（鳴っている途中の書き換え）：A と B の包絡（W の音程、2ms の平均）の、頭 HEAD_MS と尻 TAIL_MS を除き、1ms ごとに平均して、
  包絡の最大から WINDOW_DB 下までの部分で、隣どうしの差の向きを数える。のこぎりの跳ね（1ms で JUMP_DB を越える差。のこぎりの
  傾きは約 1.3dB/ms）は数えない。上りの割合が
  UP_FRAC 以上で「上り」、1 − UP_FRAC 以下で「下り」、間は「?」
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
MERGE_MS = 3          # これより短い切れ目は同じ塊とみなす（0dB 付近の波の打ち消し）
HEAD_MS, TAIL_MS = 20, 10
WINDOW_DB, JUMP_DB = 15, 3
UP_FRAC = 0.7


def runs(above, rate):
    """真の続く区間を (始まり, 終わり) の標本で返す。MERGE_MS より短い切れ目はつなぐ"""
    edges = np.flatnonzero(np.diff(np.concatenate([[0], above.astype(int), [0]])))
    rs = list(zip(edges[0::2], edges[1::2]))
    gap = int(rate * MERGE_MS / 1000)
    out = []
    for a, b in rs:
        if out and a - out[-1][1] < gap:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def judge_h(m, rate, times, expect):
    hs = [e for e in expect if e['group'] == 'H']
    f = hs[0]['hz']
    a = int((times[hs[0]['name']][0] - 30) * rate / 1000)
    b = int((times[hs[-1]['name']][1] + 15) * rate / 1000)
    env = opzkey.envelope(m, rate, f, max(a, 0), min(b, len(m)))
    ref = np.percentile(env, 95)
    notes_ = []
    for s, e in runs(env > ref - HOLD_DB, rate):
        ms = (e - s) * 1000 / rate
        notes_.append('loud' if ms >= LOUD_MS else 'quiet' if ms < QUIET_MS else '?')
    return notes_, len(hs)


def direction(env, rate):
    k0, k1 = int(rate * HEAD_MS / 1000), len(env) - int(rate * TAIL_MS / 1000)
    # 1ms ごとに平均してから差を取る。標本ごとの差には、包絡の細かい揺れで上りと下りが混ざる（描画で、下りののこぎりの
    # 上りの割合が 0.33 になった）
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


def judge_w(m, rate, times, expect):
    rows = []
    for e in expect:
        if e['group'] != 'W' or not e['name'].endswith('B'):
            continue
        n = e['name'][:-1]
        res = []
        for part in ('A', 'B'):
            on, off = times[n + part]
            env = opzkey.envelope(m, rate, e['hz'], int(on * rate / 1000), int(off * rate / 1000))
            res.append(direction(env, rate))
        ea, ey, en = expected(e['before'], e['ssg'])
        (da, ua), (db, ub) = res
        ok_y, ok_n = db == ey, db == en
        verdict = 'both' if ok_y and ok_n else 'ymfm' if ok_y else 'nuked' if ok_n else 'neither'
        rows.append(dict(name=n, before=e['before'], after=e['ssg'], a=da, ua=ua, b=db, ub=ub, ea=ea, ey=ey, en=en,
                         verdict=verdict))
    return rows


def judge_wav(patch, wav, offline):
    expect = json.loads(Path(patch).read_text(encoding='utf-8'))['_ssgeg']
    sched = notes.schedule(patch)
    x, rate = notes.read_wav(wav)
    x = notes.highpass(x, rate)
    retrack = lambda n: n.startswith('MARK') or (n.startswith('W') and n.endswith('A'))
    times, w, why = opzkey.locate(patch, sched, expect, x, rate, offline, retrack)
    if why:
        return None, why
    m = x.mean(axis=1)
    return (judge_h(m, rate, times, expect), judge_w(m, rate, times, expect), w), None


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
        (hn, hcount), wrows, w = res
        if not a.offline:
            print(f"  書き込み 1 件の時間 {w:.3f}ms")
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
