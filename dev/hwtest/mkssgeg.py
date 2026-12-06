"""OPNA（YM2608）の SSG-EG の 2 つの振る舞いを実機で見分けるパッチ patches/opnassgeg.json（試験 OPNASSGEG）を作る。

    py mkssgeg.py

どれも CH1 の S4（搬送波）だけを ALG 7 で鳴らす。ほかの 3 つのオペレータは TL 7Fh。区間の群は、パッチの "_ssgeg" に書く。

  MARK  SSG-EG を使わない持続音（190Hz、400ms）。位置合わせの目印。頭と尻に置く
  H     反転して保持するモード（SSG-EG 0Dh）。AR 31・DR 25・SL 15・RR 15・KS 0、ブロック 3 の 330Hz（KSR の足し分 1、減衰の速さ
        51。SSG-EG の 4 倍で増分が 4 と 8 になる）。50ms 鳴らして 20ms 離すのを 100 回。減衰で 0dB まで上った後の保持が、
        鳴り続けるか消えるかを音符ごとに見る（ymfm は保持で減衰量を 200h に揃えるので全部鳴る。Nuked-OPN2 は値を揃えず、
        200h を越えて 204h で止まった音符は消える。上流の issue 49）
  W     鳴っている途中の SSG-EG の書き換え。DR 18・SL 15・RR 15、ブロック 4 の 565Hz（KSR の足し分 2、減衰の速さ 38。
        のこぎりの 1 周は約 40ms）。A で SSG-EG を前の値にしてキーオンし
        200ms 鳴らし、B で SSG-EG のレジスタだけを後の値に書き換えて 300ms 鳴らしてから離す。のこぎりの包絡の向き（反転なら
        上り、そうでなければ下り）が、書き換えで裏返るか（Nuked-OPN2 は反転を毎標本 bit2 から作り直す）、変わらないか（ymfm は
        反転をキーオンのときだけ決める）を見る（上流の issue 50）。B の区間はキーオンしない

H と W の見込み（どちらのコアなら何が出るか）は、ssgeg.py の先頭の説明。
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLOCK = 8000000
CH = 0
OPS = (0x00, 0x04, 0x08, 0x0C)          # S1・S3・S2・S4
CARRIER = 0x0C
TL = 0x10
RATE = CLOCK / 144                       # FM の標本化の速さ（分周 1/6）

H_COUNT, H_NOTE, H_REST = 100, 50, 20
# 最後の H の後の休み。W の最初の組の頭を探す窓に、H の最後の音符のキーオフの切れ目が入らないようにする
H_LAST_REST = 300
# 50Hz・60Hz の倍音から 1.5% 以上離す。互いに 1.6 倍より離し、ssgeg.py が包絡を取る帯域（音程の 1/1.6〜1.6 倍）に
# ほかの群の音が入らないようにする。入ると、W の頭が H の最後の音符として拾われる。W は高めに置く。帯域が狭いと包絡の
# 時間の分解能が落ち、のこぎりの跳ねの前後がにじんで向きを数えられる傾きが短くなる
H_HZ, W_HZ, MARK_HZ = 330, 565, 190
H_AR, H_DR, H_SLRR = 31, 25, 0xFF
W_DR, W_SLRR = 18, 0xFF
# (前の SSG-EG, 後の SSG-EG)。最後は書き換えない対照
W_CASES = [(0x08, 0x0C), (0x0C, 0x08), (0x00, 0x0C), (0x08, 0x08)]
W_A_MS, W_B_MS, W_REST = 200, 300, 200


def w(reg, val):
    return {"reg": f"0x{reg:02X}", "val": f"0x{val:02X}", "port": 0}


def fnum(hz, block):
    return round(hz * 2 ** (21 - block) / RATE)


def freq(hz, block):
    f = fnum(hz, block)
    return [w(0xA4 + CH, (block << 3) | (f >> 8)), w(0xA0 + CH, f & 0xFF)], f * RATE / 2 ** (21 - block)


def voice(ar, dr, slrr, ssg):
    """CH1 を鳴らす前の書き込み。S4 だけが聞こえる"""
    out = [w(0xB0 + CH, 0x07), w(0xB4 + CH, 0xC0)]
    for o in OPS:
        r = CH + o
        if o == CARRIER:
            out += [w(0x30 + r, 0x01), w(0x40 + r, TL), w(0x50 + r, ar), w(0x60 + r, dr), w(0x70 + r, 0x00),
                    w(0x80 + r, slrr), w(0x90 + r, ssg)]
        else:
            out += [w(0x30 + r, 0x01), w(0x40 + r, 0x7F), w(0x50 + r, 0x1F), w(0x60 + r, 0x00), w(0x70 + r, 0x00),
                    w(0x80 + r, 0x0F), w(0x90 + r, 0x00)]
    return out


KEY_ON, KEY_OFF = [w(0x28, 0x80 | CH)], [w(0x28, CH)]


def section(name, comment, init, on, off, note, rest):
    return {"ch": CH, "port": 0, "_comment": comment, "init": init, "key_on": on, "key_off": off,
            "note_ms": note, "rest_ms": rest}


def patch():
    channels = [{"ch": 99, "_comment": "lead (silence)", "init": [], "key_on": [], "key_off": [],
                 "note_ms": 200, "rest_ms": 0}]
    expect = []

    def add(group, name, what, hz, init, on, off, note, rest, **extra):
        label = f"{hz:.1f}Hz {name} {what}"
        channels.append(section(name, label, init, on, off, note, rest))
        expect.append(dict(label=label, group=group, name=name, hz=round(hz, 2), **extra))

    def mark(name):
        f, hz = freq(MARK_HZ, 2)
        add('MARK', name, 'plain tone', hz, voice(31, 0, 0x0F, 0x00) + f, KEY_ON, KEY_OFF, 400, 200)

    mark('MARK1')
    f, hz = freq(H_HZ, 3)
    for i in range(H_COUNT):
        init = voice(H_AR, H_DR, H_SLRR, 0x0D) + f if i == 0 else []
        add('H', f"H{i + 1:03d}", 'SSG-EG 0Dh', hz, init, KEY_ON, KEY_OFF, H_NOTE, H_LAST_REST if i == H_COUNT - 1 else H_REST)
    f, hz = freq(W_HZ, 4)
    for i, (a, b) in enumerate(W_CASES):
        n = f"W{i + 1}"
        add('W', n + 'A', f'SSG-EG {a:02X}h', hz, voice(31, W_DR, W_SLRR, a) + f, KEY_ON, [], W_A_MS, 0, ssg=a)
        add('W', n + 'B', f'SSG-EG {a:02X}h -> {b:02X}h', hz, [w(0x90 + CH + CARRIER, b)], [], KEY_OFF, W_B_MS, W_REST,
            ssg=b, before=a)
    mark('MARK2')
    return {
        "_comment": ["実機の試験用。mkssgeg.py で作る。OPNA の SSG-EG の、反転して保持するモード（H）と、鳴っている途中の書き換え（W）を見る",
                     "CH1 の S4 だけを ALG 7 で鳴らす。区間の群は _ssgeg、判定は ssgeg.py"],
        "_ssgeg": expect,
        "sample_rate": 48000,
        "global": {"note_ms": H_NOTE, "rest_ms": H_REST},
        "chips": {"OPNA": {
            "_comment": "初期化は opna.json と同じ（LFO を止め、タイマーと 3ch の特殊モードを切り、DAC を切り、6 音の FM を許す）",
            "clock": CLOCK,
            "init": [w(0x22, 0x00), w(0x27, 0x00), w(0x2B, 0x00), w(0x29, 0x80)],
            "channels": channels,
        }},
    }


def main():
    path = HERE / "patches" / "opnassgeg.json"
    path.write_text(json.dumps(patch(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("wrote", path)


if __name__ == "__main__":
    main()
