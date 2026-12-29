"""OPL 系のいちばん低いオクターブで、F ナンバーの下の 1 ビットが高さに効くかを実機で測る。

    py opllow.py plan CHIP                         書き込みの列を出す（CHIP は y8950・opl2・opl・opl3・opl4）
    py opllow.py model CHIP SIM DIR                模型に同じ書き込みを流す（SIM は pgref/ymfmsim.cpp を組んだ exe）
    py opllow.py take CHIP DIR --port COMn --device NAME [--slot 0] [--takes 3]
                                                   実機で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける。
                                                   RE1 のマザーは --port "RE1:デスクリプション"
    py opllow.py show CHIP WAV ...                 録音 1 本ずつの、音ごとの高さ
    py opllow.py tally CHIP DIR                    DIR の録音をまとめ、書き込みの遅れなかった音だけで数える

位相の増分は F ナンバー × 2^オクターブ × 倍率で、位相の 1 周を 2^20 とすると、オクターブ 0 では F ナンバーの下の 1 ビットが増分の
いちばん下の桁になる。位相の 1 周が 2^19 のチップなら、その桁が倍率を掛ける前に落ちて、奇数の F ナンバーが 1 つ下の偶数と同じ高さに
なる（cut）。落ちなければ、奇数と偶数で高さが違う（keep）。

鳴らす部分は pgstop.py、チップの一覧と標本化周波数は oplvib.py と共通。
"""
import numpy as np
import pgstop as P
from oplvib import CHIPS, rate
from pgstop import MARK, STEP

HOLD = 1.1                               # 1 つの音の長さ（秒）
# (F ナンバー, オクターブ, 倍率のレジスタの値)。初めの 1 つは、チップと録音機の時計の比を取る
NOTES = [(577, 4, 1), (128, 0, 15), (129, 0, 15), (1022, 0, 15), (1023, 0, 15), (129, 1, 15), (1022, 1, 0), (1023, 1, 0), (577, 0, 8), (576, 0, 8)]
MULT = [1, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 20, 24, 24, 30, 30]      # 倍率の 2 倍


def expect(C, note, how):
    f, b, m = note
    return ((f << b) * MULT[m] >> 1 if how == 'keep' else 2 * ((f << b >> 1) * MULT[m] >> 1)) * rate(C) / 2 ** 20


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
    t = MARK + .25
    for note in NOTES:
        fnum, block, mult = note
        on = put(t, [(0x23, 0x20 | mult), (0xA0, fnum & 255), (0xB0, 0x20 | block << 2 | fnum >> 8)])
        put(on + HOLD, [(0xB0, block << 2 | fnum >> 8)])
        seg.append((note, on, on + HOLD))
        t = on + HOLD + .05
    return ev, seg, t + .1


def pitch(x, fs, a, b, f):
    """[a, b) 秒の、f の ±5% にあるいちばん大きい成分の周波数"""
    i, j, n = int(a * fs), int(b * fs), 1 << 20
    X = np.abs(np.fft.rfft((x[i:j] - x[i:j].mean()) * np.hanning(j - i), n))
    p, q = int(.95 * f * n / fs), int(1.05 * f * n / fs) + 1
    k = p + int(np.argmax(X[p:q]))
    u, v, w = np.log(X[k - 1:k + 2] + 1e-12)
    return (k + (u - w) / (2 * (u - 2 * v + w))) * fs / n


def look(C, path):
    x, fs, t0, late = P.read(path)
    seg, out, ratio = build(C)[1], [], 1
    for k, (note, on, off) in enumerate(seg):
        want = expect(C, note, 'keep')
        f = pitch(x, fs, t0 + on + .03, t0 + off - .02, want) / ratio
        if k == 0:
            ratio, f = f / want, want
        out.append((note, f, P.on_time(late, on - 4 * STEP, off + .001)))
    return out, P.about(path, x, fs, late) + f'、時計の比 {1e6 * (ratio - 1):+.0f} ppm'


def line(C, note, f):
    keep, cut = (expect(C, note, how) for how in ('keep', 'cut'))
    got = '' if keep == cut else {(True, False): '1 ビットが効く', (False, True): '1 ビットが落ちる'}.get((abs(f / keep - 1) < .25 * (1 - cut / keep), abs(f / cut - 1) < .25 * (1 - cut / keep)), 'どちらでもない')
    return f'F {note[0]:4}、オクターブ {note[1]}、倍率 {MULT[note[2]] / 2:g}：{f:9.3f} Hz（効くなら {keep:.3f}、落ちるなら {cut:.3f}） {got}'


def judge(C, path):
    out, head = look(C, path)
    print(head)
    for note, f, ok in out:
        print('   ' + line(C, note, f) + ('' if ok else '  遅れ'))


def tally(C, paths):
    got, dropped = {}, 0
    for path in paths:
        for note, f, ok in look(C, path)[0]:
            dropped += not ok
            if ok:
                got.setdefault(note, []).append(f)
    print(f'録音 {len(paths)} 本、遅れで外した音 {dropped}')
    for note, v in got.items():
        print('   ' + line(C, note, np.mean(v)) + f'  幅 {np.ptp(v):.3f}（{len(v)} 本）')


class Song:
    name, file, model_gain = 'opllow', __file__, 4
    build, judge, tally = staticmethod(build), staticmethod(judge), staticmethod(tally)


if __name__ == '__main__':
    P.main(Song, CHIPS)
