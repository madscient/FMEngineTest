"""OPLL のビブラートの端数と桁上がり、いちばん低いオクターブの 1 ビットを実機で測る。OPL 系の oplvib.py と opllow.py にあたる。

    py opllvib.py plan CHIP                        書き込みの列を出す（CHIP は opll か opll2）
    py opllvib.py model CHIP SIM DIR [--takes 3]   模型に同じ書き込みを流す（SIM は pgref/opllsim.c か pgref/ymfmsim.cpp を組んだ exe）
    py opllvib.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3] [--re1]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける。
                                                   RE1 のマザーは --port "RE1:デスクリプション"
    py opllvib.py show CHIP WAV ...                録音 1 本ずつの、音ごとの 8 つの段と高さ
    py opllvib.py tally CHIP DIR                   DIR の録音をまとめ、書き込みの遅れなかった音だけで数える

OPLL の F ナンバーは 9 ビットで、OPL の F ナンバーの 2 倍にあたる（G = 2F）。ビブラートは G に、G の上位 3 ビット d の 1・1/2・0・
-1/2・-1・-1/2・0・1/2 倍を足す。次の 3 つを、組み合わせた 4 通りの式のどれが合うかで見る。
  端数    1/2 倍の半端を、捨てるか、足すか
  桁上がり  足した値が 10 ビットを超えたときに、残すか、0 の側へ折り返すか
  下の桁  位相の 1 周を 2^19 として、オクターブ 0 の G の下の 1 ビットを、倍率を掛ける前に落とすか、残すか

鳴らす部分は pgstop.py、段の当てはめは oplvib.py と共通。
"""
import numpy as np
import opll2 as O
import oplvib as V
import pgstop as P
from opll2 import FC, KEY
from opllow import MULT, pitch
from pgstop import MARK, STEP

PERIOD = V.LEN / FC
# 式の名前と、(端数を捨てるか, 桁を残すか, 下の桁を倍率の前に落とすか)
HOW = {'端数を捨てる・下の桁を落とす': (1, 1, 1), '端数を捨てる': (1, 1, 0), '端数を捨てる・折り返す': (1, 0, 0), '端数も足す・折り返す': (0, 0, 0)}
# (F ナンバー, オクターブ, 倍率のレジスタの値, 長さ)
VIBS = [(f, b, 2, .74) for f, b in ((65, 7), (131, 7), (194, 6), (260, 6), (327, 6), (386, 5), (471, 5), (509, 5), (510, 5), (511, 5))] \
    + [(460, 1, 15, .74), (460, 0, 15, 1.6), (350, 0, 15, 1.6)]
# ビブラート無しの高さ。初めの 1 つは、チップと録音機の時計の比を取る
LOWS = [(288, 4, 1, .8), (510, 0, 0, 1.6), (511, 0, 0, 1.6)]


def step_hz(note, add, how):
    """G に add を足したときの周波数"""
    cut, carry, low = HOW[how]
    f, b, m, _ = note
    g = 2 * f + (np.trunc(add) if cut else add)
    if not carry:
        g = g % 1024
    if low:
        return 2 * ((int(g) << b >> 1) * MULT[m] >> 1) * FC / 2 ** 20
    return np.floor(np.floor(g * 2 ** b) * MULT[m] / 2) * FC / 2 ** 20


def expect(note, how):
    """段ごとの周波数（Hz）"""
    return np.array([step_hz(note, s * (note[0] >> 6), how) for s in V.SCALE])


def unit(note):
    return 2 ** note[1] * MULT[note[2]] / 2 * FC / 2 ** 20           # G の 1 にあたる周波数


def build(C):
    """(時刻, 番地, 値) の列と、区間 [(種類, 音, 鳴り始め, 離す)]"""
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
    for kind, notes in (('vib', VIBS), ('low', LOWS)):
        for note in notes:
            f, b, m, hold = note
            on = put(t, [(0x01, (kind == 'vib') << 6 | 0x20 | m)] + C.pitch(0, b, f, KEY))
            put(on + hold, C.pitch(0, b, f)[1:])
            seg.append((kind, note, on, on + hold))
            t = on + hold + .05
    return ev, seg, t + .1


def look(C, path):
    """[(種類, 音, 測った値, 当てはめの残り, 遅れが無いか)] と、見出し。測った値は、段ごとの G のずれか、高さ（Hz）"""
    x, fs, t0, late = P.read(path)
    seg = build(C)[1]
    vib = [(note, V.phase(x, fs, t0 + on + .02, t0 + off - .01, 2 * note[0] * unit(note))) for kind, note, on, off in seg if kind == 'vib']
    want = V.SCALE - V.SCALE.mean()

    def cost(edge):
        s = 0
        for note, tone in vib:
            if note[1] >= 5 and 320 <= note[0] < 500:
                v, e = V.steps(*tone, edge, PERIOD)
                v = v - v.mean()
                s += (e * 100) ** 2 + 1 - v @ want / np.sqrt((v @ v) * (want @ want) + 1e-12)
        return s
    edge = min(np.arange(0, PERIOD, .004), key=cost)
    edge = min(edge + np.arange(-.005, .005, .0005), key=cost)
    out, ratio, k = [], None, 0
    for kind, note, on, off in seg:
        ok = P.on_time(late, on - 4 * STEP, off + .001)
        if kind == 'vib':
            v, e = V.steps(*vib[k][1], edge, PERIOD)
            k += 1
            out.append((kind, note, (v - (v[2] + v[6]) / 2) / unit(note), 360 * e, ok))
        else:
            f = pitch(x, fs, t0 + on + .03, t0 + off - .02, 2 * note[0] * unit(note))
            ratio = ratio or f / (2 * note[0] * unit(note))
            out.append((kind, note, f / ratio, 0, ok))
    return out, P.about(path, x, fs, late) + f'、段の切れ目 {1000 * edge:.1f} ms、時計の比 {1e6 * (ratio - 1):+.0f} ppm'


def verdict(kind, note, v):
    """合う式の名前。違いの出ない式どうしは並べて出す"""
    hit = []
    for how in HOW:
        w = expect(note, how)
        w = (w - (w[2] + w[6]) / 2) / unit(note) if kind == 'vib' else step_hz(note, 0, how)
        if np.abs(v - w).max() < (.35 if kind == 'vib' else .3 * unit(note)):
            hit.append(how)
    return ' か '.join(hit) if len(hit) < len(HOW) else '（どの式でも同じ）' if hit else 'どれでもない'


def line(kind, note, v):
    f, b, m, _ = note
    head = f'F {f:3}、オクターブ {b}、倍率 {MULT[m] / 2:4g}：'
    return head + (' '.join(f'{q:+7.2f}' for q in v) if kind == 'vib' else f'{v:9.3f} Hz')


def judge(C, path):
    out, head = look(C, path)
    print(head)
    for kind, note, v, e, ok in out:
        print('   ' + line(kind, note, v) + (f'  残り {e:.1f} 度' if kind == 'vib' else '') + '  ' + verdict(kind, note, v) + ('' if ok else '  遅れ'))


def tally(C, paths):
    got, dropped = {}, 0
    for path in paths:
        for kind, note, v, e, ok in look(C, path)[0]:
            dropped += not ok
            if ok:
                got.setdefault((kind, note), []).append(v)
    print(f'録音 {len(paths)} 本、遅れで外した音 {dropped}')
    print('   ビブラートの 8 つの段が G に足した値と、ビブラート無しの高さ（録音の平均）')
    for (kind, note), vs in got.items():
        vs = np.array(vs)
        print('   ' + line(kind, note, vs.mean(axis=0)) + f'  幅 {np.ptp(vs, axis=0).max():.3f}（{len(vs)} 本）  '
              + ' / '.join(sorted({verdict(kind, note, v) for v in vs})))


class Song:
    name, file, model_gain = 'opllvib', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, ['opll', 'opll2'])
