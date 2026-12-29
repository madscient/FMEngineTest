"""OPL 系のテストレジスタ（01h）のビットを 1 つずつ立てて、実機で働きを見る。

    py opltest.py plan CHIP                        書き込みの列を出す（CHIP は y8950・opl2・opl・opl3・opl4）
    py opltest.py model CHIP SIM DIR [--takes 3]   模型に同じ書き込みを流す（SIM は pgref/ymfmsim.cpp を組んだ exe）
    py opltest.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける。
                                                   RE1 のマザーは --port "RE1:デスクリプション"
    py opltest.py show CHIP WAV ...                録音 1 本ずつの、区間ごとの測定値
    py opltest.py tally CHIP DIR                   DIR の録音をまとめ、書き込みの遅れなかった区間だけで数える

AM とビブラートを掛けてゆっくり減衰する正弦波（オクターブ 4、F ナンバー 920）で、ビットを立てる前・間・下ろした後を比べる。
opll2.py の「テスト」の区間と同じ形で、当てはめもそれを使う。01h の b5 は、YM3812 では波形を選ぶ許可で、テストではない。

鳴らす部分は pgstop.py と共通。
"""
import numpy as np
import opll2 as O
import pgstop as P
from oplltest import SAW, saw_angle
from oplvib import CHIPS
from pgstop import MARK, STEP

F0 = 920 * 2 ** 4 * O.FC / 2 ** 20
BITS = (0, 1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80)


def build(C):
    ev, seg = [], []

    def put(at, regs):
        for r, v in regs:
            ev.append((at, r, v))
            at += STEP
        return at

    put(.05, C.init())
    put(MARK, C.key(0, True))
    put(MARK + .1, C.key(0, False))
    t = put(MARK + .25, [(0xBD, 0xC0), (0x23, 0xC1), (0x43, 0x10), (0x63, 0xF3), (0x83, 0xFF), (0xA0, 920 & 255)]) + .01
    for v in BITS:
        on = put(t, [(0xB0, 0x20 | 4 << 2 | 920 >> 8)])
        a, b = on + .35, on + .73
        ev += [(a, C.test, v), (b, C.test, 0)]
        put(b + .35, [(0xB0, 4 << 2 | 920 >> 8)])
        seg.append((v, t, b + .35, (on, a, b)))
        t = b + .41
    t = put(t, [(C.test, 0), (0xBD, 0)])
    ev.sort(key=lambda e: e[0])
    return ev, seg, t + .05


def look(C, path):
    x, fs, t0, late = P.read(path)
    mark = O.amps(x, fs, t0 + MARK + .01, t0 + MARK + .095, [C.f1])[0]
    out = []
    for v, start, end, (on, a, b) in build(C)[1]:
        W = [O.window(x, fs, t0, mark, p, q, F0) for p, q in ((on + .03, a - .01), (a + .02, b - .01), (b + .02, b + .34))]
        rows = [(n, w[0]) for n, w in zip(('前', '間', '後'), W)]
        top, level = W[1][3]
        rows.append(('間の、ほかの成分でいちばん大きいもの（Hz、dB）', [top, level]))
        rows.append(('間の、388Hz おきの成分の角度と揃い', list(saw_angle(x, fs, t0 + a + .02, t0 + b - .01, F0))))
        if W[0][1] is not None and W[2][1] is not None:
            rows.append(('下ろした後の LFO の位相の、立てる前からのずれ（AM・ビブラート、度）', [O.wrap(W[2][k] - W[0][k]) for k in (1, 2)]))
        out.append((v, rows, P.on_time(late, start - .001, end + .001)))
    return out, P.about(path, x, fs, late) + f'、目印の音 {mark:.1f} dBFS'


def judge(C, path):
    out, head = look(C, path)
    print(head)
    print('   前・間・後は、大きさ dB、傾き dB/秒、AM の振れ dB、ビブラートの振れ セント、ほかの成分 dB')
    for v, rows, ok in out:
        for name, r in rows:
            print(f'   {C.test:02X}h = {v:02X}h：{name}：{O.cell(r)}' + ('' if ok else '  遅れ'))


def tally(C, paths):
    got, dropped = {}, 0
    for path in paths:
        for v, rows, ok in look(C, path)[0]:
            dropped += not ok
            for name, r in rows if ok else []:
                got.setdefault((v, name), []).append(r)
    print(f'録音 {len(paths)} 本、遅れで外した区間 {dropped}')
    print('   前・間・後は、大きさ dB、傾き dB/秒、AM の振れ dB、ビブラートの振れ セント、ほかの成分 dB')
    for (v, name), r in got.items():
        lo, hi = O.edges(np.array(r, float))
        print(f'   {C.test:02X}h = {v:02X}h：{name}：' + ' '.join('--' if np.isnan(a) else f'{a:.1f}' if b - a < .15 else f'{a:.1f}〜{b:.1f}' for a, b in zip(lo, hi)) + f'（{len(r)} 回）')


class Song:
    name, file, model_gain = 'opltest', __file__, 4
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, CHIPS)
