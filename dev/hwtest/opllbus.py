"""OPLL のテストレジスタ 0Fh の b3 の間、最後に書いた値の b2 で EG の速さがどう変わるかを、速さごとに実機で測る。

    py opllbus.py plan CHIP                        書き込みの列を出す（CHIP は opll か opll2）
    py opllbus.py model CHIP SIM DIR [--takes 3]   模型に同じ書き込みを流す（SIM は pgref/opllsim.c を組んだ exe）
    py opllbus.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3] [--re1]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける。
                                                   RE1 のマザーは --port "RE1:デスクリプション"
    py opllbus.py show CHIP WAV ...                録音 1 本ずつの、速さごとの減衰
    py opllbus.py tally CHIP DIR                   DIR の録音をまとめ、書き込みの遅れなかった音だけで数える

b3 の間、チップの EG のタイマーには、データ線の D2 の値が入り続ける。キーオンの書き込み（2xh）の b2 はオクターブの真ん中のビットなので、
オクターブ 4・5 なら 0、6・7 なら 1 になり、ほかの書き込みを足さずに選べる。速さ（4 × DR + 音程からの補正）は、オクターブと KSR と DR の
組で揃える。oplltest.py の「データ線」は、鳴っている間に値を書き替える。

鳴らす部分は pgstop.py と共通。
"""
import numpy as np
import opll2 as O
import pgstop as P
from opll2 import FC, KEY, hz
from oplltest import envelope
from pgstop import MARK

STEP, HOLD = 1.2e-3, .045
# 速さ → (オクターブ, F ナンバー, 倍率, KSR, DR)。D2 が 0 になる組と、1 になる組
LOW = {44: (4, 200, 15, 1, 9), 45: (4, 460, 8, 1, 9), 46: (4, 460, 8, 0, 11), 47: (5, 300, 6, 1, 9),
       48: (4, 200, 15, 1, 10), 49: (4, 460, 8, 1, 10), 50: (4, 460, 8, 0, 12), 51: (5, 300, 6, 1, 10)}
HIGH = {40: (6, 200, 4, 1, 7), 43: (6, 200, 4, 0, 10), 44: (6, 200, 4, 1, 8), 45: (6, 300, 3, 1, 8), 46: (7, 200, 2, 1, 8), 47: (6, 200, 4, 0, 11),
        48: (6, 200, 4, 1, 9), 49: (6, 300, 3, 1, 9), 50: (7, 200, 2, 1, 9), 51: (6, 200, 4, 0, 12)}
SCENES = [('普段', 0, r, v) for r, v in LOW.items()] + [('b3、D2 = 0', 8, r, v) for r, v in LOW.items()] + [('b3、D2 = 1', 8, r, v) for r, v in HIGH.items()]


def speed(note):
    b, f, m, ksr, dr = note
    return 4 * dr + ((b << 1 | f >> 8) >> (0 if ksr else 2))


assert all(speed(v) == r and (b >> 1 & 1) == d2 for d2, t in ((0, LOW), (1, HIGH)) for r, v in t.items() for b in v[:1])


def build(C):
    """(時刻, 番地, 値) の列と、区間 [(名前, 速さ, 周波数, 始まり, キーオン, 離す)]"""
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
    for name, test, r, (b, f, m, ksr, dr) in SCENES:
        start = t
        t = put(t, [(0x01, ksr << 4 | m), (0x05, 0xF0 | dr), (0x07, 0xFF), (0x0F, test)] + C.pitch(0, b, f)[:1])
        on = put(t, C.pitch(0, b, f, KEY)[1:]) - STEP
        end = on + HOLD
        t = put(end, [(0x0F, 0)] + C.pitch(0, b, f)[1:]) + .03
        seg.append((name, r, m * hz(b, f), start, on, end))
    return ev, seg, t + .05


def look(C, path):
    """[(名前, 速さ, 減衰の速さ dB/ms, 終わりの大きさ, 遅れが無いか)] と、見出し"""
    x, fs, t0, late = P.read(path)
    out = []
    for name, r, f, start, on, end in build(C)[1]:
        q, y = envelope(x, fs, t0 + on - .002, t0 + end - .001, f, .0015)
        k = int(np.argmax(np.where(q < t0 + on + .012, y, -999)))
        q, y = 1000 * (q[k:] - q[k]), y[k:] - y[k]
        i, j = (next((n for n in range(len(y)) if y[n] < -v), None) for v in (4, 30))
        out.append((name, r, 0. if j is None else -np.polyfit(q[i:j], y[i:j], 1)[0], np.median(y[-int(.004 * fs):]), P.on_time(late, start - .001, end + .001)))
    return out, P.about(path, x, fs, late)


def ideal(r):
    """普段の減衰の速さ（dB/ms）。速さ 48 で、4 標本に 1 段（0.375 dB）"""
    return .375 * (1 + r % 4 / 4) * 2 ** (r // 4 - 12) / 4 * FC / 1000


def line(name, r, v, last):
    return f'{name:<10} 速さ {r}：{v:6.2f} dB/ms（普段の計算 {ideal(r):.2f} の {v / ideal(r):.2f} 倍）、終わりの大きさ {last:6.1f} dB'


def judge(C, path):
    out, head = look(C, path)
    print(head)
    for name, r, v, last, ok in out:
        print('   ' + line(name, r, v, last) + ('' if ok else '  遅れ'))


def tally(C, paths):
    got, dropped = {}, 0
    for path in paths:
        for name, r, v, last, ok in look(C, path)[0]:
            dropped += not ok
            if ok:
                got.setdefault((name, r), []).append((v, last))
    print(f'録音 {len(paths)} 本、遅れで外した音 {dropped}')
    for (name, r), v in got.items():
        v = np.array(v)
        print('   ' + line(name, r, *v.mean(axis=0)) + f'  速さの幅 {np.ptp(v[:, 0]):.2f}（{len(v)} 本）')


class Song:
    name, file, model_gain = 'opllbus', __file__, 1
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, ['opll', 'opll2'])
