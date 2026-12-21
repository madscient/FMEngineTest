"""OPL4（YMF278B）の AWM のビブラートの段の値と、LFO のリセットの効き方を実機で測るパッチ patches/opl4vibstep.json
（試験 OPL4VIBSTEP）を作る。

    py mkopl4vibstep.py

波形・レジスタの書き方は mkopl4vibeg.py と同じ（波形 207 を CH0 で鳴らす。波形番号だけを書く 20ms の区間を音の前に置く）。
音はどれも Octave 0 で鳴らし、間を REST_MS の無音で区切る。Octave が高いと、矩形波の高次の倍音が 44.1kHz で折り返して
基音のそばに来るため、段の値が濁る。LFO のリセット（68h の bit5）は、波形番号を書く区間の頭で立てておく。オフライン描画は、同じ時刻に
並んだ書き込みの間に 1 サンプルも進めないので、音の頭で立ててすぐ下ろすと、リセットを見落とすエンジンがある（ymfm-fix の 6f5dd9f より前の
ymfm）。音の並びはパッチの "_opl4vibstep" に書く。kind は次のとおり。

  steps  LFO の速さ 0（1 段が約 93ms。1 周は 64 段）で鳴らし、段ごとの周波数を読む。名前は d<深さ>_f<F-number>。
         段 0〜15 が収まる長さで、深さ 7 は F-number 7 通り、深さ 1〜6 は 0・200h・3FFh、ほかに深さ 4 の 155h と深さ 5 の 2ABh。
         full_ が付くものは 1 周の全部
  mid    LFO の速さ 1 で鳴らし、途中で 68h の bit5（LFO のリセット）を立て、下ろす
  rekey  bit5 を触らずに、キーオフしてから鳴らし直す
  early  bit5 を下ろしてから、間を空けてキーオンする
  am     トレモロ（深さ 7、速さ 7）。run は bit5 を下ろしたまま、held は立てたまま、cut は途中で立てて下ろす

mid・rekey・early は、間の長さを変えて 2 回ずつ。LFO の位相の見込みが 1 回では重なる候補を、2 回の組で分ける。
"""
import json
from pathlib import Path
from targets import LEAD_MS
import mkopl4vibeg as v

HERE = Path(__file__).resolve().parent
OCTAVE = 0
STEPS_MS = 1530     # 段 0〜15（1486ms）が収まる長さ
FULL_MS = 5990      # 1 周（5944ms）が収まる長さ
REST_MS = 130
ON, HELD, OFF = 0x80, 0xA0, 0x00    # 68h に書く値
STEP_CASES = [(7, f) for f in (0x000, 0x044, 0x045, 0x155, 0x200, 0x2AB, 0x3FF)]
STEP_CASES += [(d, f) for d in range(6, 0, -1) for f in (0x000, 0x200, 0x3FF)] + [(4, 0x155), (5, 0x2AB)]
FULL_CASES = [(7, 0x3FF), (4, 0x3FF), (3, 0x3FF)]
LFO_MS = [(700, 313), (610, 223)]   # (mid・rekey の 1 つ目の長さ, early の間)


def notes_list():
    def note(name, kind, seq, vib=0, lfo=0, am=0, fnum=0):
        return dict(name=name, kind=kind, vib=vib, lfo=lfo, am=am, fnum=fnum, hz=round(v.hz(OCTAVE, fnum), 2), seq=seq)

    out = [note(f'd{d}_f{f:03X}', 'steps', [(ON, STEPS_MS)], vib=d, fnum=f) for d, f in STEP_CASES]
    out += [note(f'full_d{d}_f{f:03X}', 'steps', [(ON, FULL_MS)], vib=d, fnum=f) for d, f in FULL_CASES]
    for i, (ms, wait) in enumerate(LFO_MS, 1):
        out.append(note(f'mid{i}', 'mid', [(ON, ms), (HELD, 400), (ON, 700)], vib=7, lfo=1))
        out.append(note(f'rekey{i}', 'rekey', [(ON, ms), (OFF, 150), (ON, 700)], vib=7, lfo=1))
        out.append(note(f'early{i}', 'early', [(OFF, wait), (ON, 700)], vib=7, lfo=1))
    out.append(note('am_run', 'am', [(ON, 600)], lfo=7, am=7))
    out.append(note('am_held', 'am', [(HELD, 600)], lfo=7, am=7))
    out.append(note('am_cut', 'am', [(ON, 390), (HELD, 300), (ON, 400)], lfo=7, am=7))
    return out


def patch():
    channels = [{"ch": 99, "_comment": "lead (silence)", "init": [], "key_on": [], "key_off": [],
                 "note_ms": LEAD_MS, "rest_ms": 0}]
    expect = notes_list()
    for n in expect:
        channels.append({"ch": v.CH, "port": 2, "_comment": f"load wave {v.WAVE} for {n['name']}", "init": [],
                         "key_on": [v.w(0x68 + v.CH, 0x20)] + v.LOAD, "key_off": [], "note_ms": v.LOAD_MS, "rest_ms": 0})
        init = v.voice(OCTAVE, n['fnum'], vib=n['vib'], lfo=n['lfo']) + [v.w(0xE0 + v.CH, n['am'])]
        for i, (val, ms) in enumerate(n['seq']):
            last = i == len(n['seq']) - 1
            channels.append({"ch": v.CH, "port": 2, "_comment": f"{n['hz']:.1f}Hz {n['name']} #{i} 68h={val:02X}",
                             "init": init if i == 0 else [], "key_on": [v.w(0x68 + v.CH, val)],
                             "key_off": v.KEY_OFF if last else [], "note_ms": ms, "rest_ms": REST_MS if last else 0})
    p = v.patch()
    return {
        "_comment": ["実機の試験用。mkopl4vibstep.py で作る。OPL4 の AWM のビブラートの段の値と、LFO のリセット（68h の bit5）の効き方を見る",
                     f"内蔵の波形 ROM（YRW801）の波形 {v.WAVE} を CH0 で鳴らす。音の並びは _opl4vibstep、判定は opl4vibstep.py"],
        "_opl4vibstep": expect,
        "sample_rate": p["sample_rate"],
        "global": p["global"],
        "chips": {"OPL4": dict(p["chips"]["OPL4"], channels=channels)},
    }


def main():
    path = HERE / "patches" / "opl4vibstep.json"
    p = patch()
    path.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    ms = sum(c['note_ms'] + c['rest_ms'] for c in p['chips']['OPL4']['channels'])
    print(f"wrote {path}（{len(p['_opl4vibstep'])} 音、{ms / 1000:.0f} 秒）")


if __name__ == "__main__":
    main()
