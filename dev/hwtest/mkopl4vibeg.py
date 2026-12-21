"""OPL4（YMF278B）の AWM のビブラートと EG を実機で測るパッチ patches/opl4vibeg.json（試験 OPL4VIBEG）を作る。

    py mkopl4vibeg.py

どの区間も、内蔵の波形 ROM（YRW801）の波形 207（opl4awm.json の矩形波。Octave 0・F-number 0 で 393.75Hz。対照の
YMFMEngine の値）を CH0 で鳴らす。レート補正なし（RC 15）、AR 15、RR 15、TL 0、定位は中央。区間の群は、パッチの
"_opl4vibeg" に書く。

  MARK  ビブラートの無い持続音（935Hz）。位置合わせの目印。頭と尻に置く
  LOAD  音の区間の前に必ず置く、波形番号を書いて LOAD_MS 待つだけの無音の区間。波形番号を書くと、チップは音色のヘッダを
        読んで 80h・98h・B0h・C8h・E0h を上書きする（約 300us 後。openMSX の YMF278.cc の注記）。待たずに EG と LFO の
        レジスタを書くと消えるので、間を空けてから次の区間の init で書く
  P・V  P は対照（ビブラート無し）、V は同じ音程で深さ 7・LFO の速さ 1（約 2.0Hz）。F-number 0 と 200h のそれぞれを、
        Octave +3・+1・-1 で鳴らす。振れが Octave と F-number でどう変わるかを見る
  VR    V3（F-number 0・Octave -1）と同じ設定で、68h の bit5（LFO のリセット）を立てたままキーオンする。立っている間 LFO が
        止まるかを見る。Octave -1 は、上流の ymfm の小さな振れでも、止まった場合と分かれるため
  E     DL 0・D1R 0 で、D2R 4（E4）と D2R 8（E8 の 3 回）の減衰。速さを見る
  DA・DB  DAMP を D1R の段（DL 15・D1R 0）で書く。A で鳴らし、B で 68h の bit6 を立てる
  SA・SB  DAMP を D2R の段（DL 0・D2R 0）で書く。DA・DB と交互に 4 回ずつ。−12dB までの速さを見る

VR のほかの区間では、68h の bit5 を init で立て、キーオンの書き込みで下ろす。openMSX は、立っている間は LFO を止める
（YMF278.cc）。opl4awm.json はキーオンでも立てたままなので、その書き方ではビブラートが掛からないことがある。
見込みの値（どの答えなら何が出るか）は、opl4vibeg.py の先頭の説明。
"""
import json
from pathlib import Path
from targets import LEAD_MS

HERE = Path(__file__).resolve().parent
CLOCK = 33868800
CH = 0
WAVE = 207
WAVE_HZ = 393.75        # Octave 0・F-number 0 のときの音程
LOAD_MS = 20
TL = 0
VIB, LFO = 7, 1
OCTAVES = (3, 1, -1)
FNUMS = (0x000, 0x200)
# 隣り合う群の音程は、前の群の倍音から離す。opzkey.locate() は音程が「無い → 有る」に変わる所で区間の頭を探すので、
# 前の音の倍音が次の音程に重なると、頭を早く取り違える（3150Hz を 787.5Hz の後に置くと、4 倍音で取り違えた）。
# Octave を高い方から並べるのも同じ理由
MARK_OCT, MARK_FNUM = 1, 0x0C0
E_OCT, E_FNUM = 1, 0x040
D_OCT = 3               # DAMP は 1ms より短い変化を見るので高い音で鳴らす
E_CASES = [(4, 3500, 1), (8, 500, 3)]   # (D2R, 長さ, 回数)
DAMP_COUNT = 4
DAMP_A_MS, DAMP_B_MS = 300, 100


def w(reg, val, port=2):
    return {"reg": f"0x{reg:02X}", "val": f"0x{val:02X}", "port": port}


def hz(octave, fnum):
    return WAVE_HZ * 2 ** octave * (1024 + fnum) / 1024


def voice(octave, fnum, vib=0, lfo=0, d1r=0, dl=0, d2r=0):
    """キーオンの前の書き込み。LFO は止めておく"""
    return [w(0x68 + CH, 0x20), w(0x50 + CH, (TL << 1) | 1),
            w(0x20 + CH, ((fnum & 0x7F) << 1) | (WAVE >> 8)), w(0x38 + CH, ((octave & 0x0F) << 4) | (fnum >> 7)),
            w(0x80 + CH, (lfo << 3) | vib), w(0x98 + CH, 0xF0 | d1r), w(0xB0 + CH, (dl << 4) | d2r),
            w(0xC8 + CH, 0xFF), w(0xE0 + CH, 0x00)]


LOAD = [w(0x20 + CH, WAVE >> 8), w(0x08 + CH, WAVE & 0xFF)]
KEY_ON, KEY_OFF, DAMP = [w(0x68 + CH, 0x80)], [w(0x68 + CH, 0x00)], [w(0x68 + CH, 0xC0)]
KEY_ON_LFORST = [w(0x68 + CH, 0xA0)]


def patch():
    channels = [{"ch": 99, "_comment": "lead (silence)", "init": [], "key_on": [], "key_off": [],
                 "note_ms": LEAD_MS, "rest_ms": 0}]
    expect = []

    def section(group, name, label, f, init, on, off, note, rest, **extra):
        channels.append({"ch": CH, "port": 2, "_comment": label, "init": init, "key_on": on, "key_off": off,
                         "note_ms": note, "rest_ms": rest})
        expect.append(dict(label=label, group=group, name=name, hz=round(f, 2), **extra))

    def load(name, f):
        section('LOAD', 'L-' + name, f'load wave {WAVE} for {name}', f, [], LOAD, [], LOAD_MS, 0)

    def tone(group, name, what, octave, fnum, note, rest, on=KEY_ON, off=KEY_OFF, extra=None, **regs):
        f = hz(octave, fnum)
        load(name, f)
        section(group, name, f'{f:.1f}Hz {name} oct={octave:+d} fnum=0x{fnum:03X} {what}', f,
                voice(octave, fnum, **regs), on, off, note, rest, octave=octave, fnum=fnum, **(extra or {}))

    tone('MARK', 'MARK1', 'plain tone', MARK_OCT, MARK_FNUM, 600, 200)
    n = 0
    for fnum in FNUMS:
        for octave in OCTAVES:
            n += 1
            tone('P', f'P{n}', 'no vibrato', octave, fnum, 800, 200)
            tone('V', f'V{n}', f'vibrato {VIB}, LFO {LFO}', octave, fnum, 3200, 200, vib=VIB, lfo=LFO,
                 extra=dict(plain=f'P{n}'))
            if (octave, fnum) == (-1, 0):
                tone('VR', 'VR1', f'vibrato {VIB}, LFO {LFO}, LFO reset held', octave, fnum, 3200, 200, on=KEY_ON_LFORST,
                     vib=VIB, lfo=LFO, extra=dict(plain=f'P{n}'))
    for d2r, note, count in E_CASES:
        for i in range(count):
            tone('E', f'E{d2r}-{i + 1}', f'D2R {d2r}', E_OCT, E_FNUM, note, 200, d2r=d2r, extra=dict(d2r=d2r))
    for i in range(DAMP_COUNT):
        for g, what, regs in (('D', 'DAMP in the D1R stage', dict(dl=15)), ('S', 'DAMP in the D2R stage', dict())):
            a, b = f'{g}A{i + 1}', f'{g}B{i + 1}'
            tone(g + 'A', a, f'before {what}', D_OCT, 0, DAMP_A_MS, 0, off=[], **regs)
            f = hz(D_OCT, 0)
            section(g + 'B', b, f'{f:.1f}Hz {b} {what}', f, [], DAMP, KEY_OFF, DAMP_B_MS, 200, before=a)
    tone('MARK', 'MARK2', 'plain tone', MARK_OCT, MARK_FNUM, 600, 200)
    return {
        "_comment": ["実機の試験用。mkopl4vibeg.py で作る。OPL4 の AWM のビブラートの振れ（P・V・VR）、D2R の速さ（E）、DAMP の速さ（D・S）を見る",
                     f"内蔵の波形 ROM（YRW801）の波形 {WAVE} を CH0 で鳴らす。区間の群は _opl4vibeg、判定は opl4vibeg.py"],
        "_opl4vibeg": expect,
        "sample_rate": 48000,
        "global": {"note_ms": 800, "rest_ms": 200},
        "chips": {"OPL4": {
            "_comment": "初期化は opl4awm.json と同じ（NEW2 を立て、F8h・F9h を 0（最大）にする）",
            "clock": CLOCK,
            "init": [w(0x05, 0x03, 1), w(0xF8, 0x00), w(0xF9, 0x00)],
            "channels": channels,
        }},
    }


def main():
    path = HERE / "patches" / "opl4vibeg.json"
    path.write_text(json.dumps(patch(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("wrote", path)


if __name__ == "__main__":
    main()
