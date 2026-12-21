"""opl4vibeg.py の判別力を確かめる模型。patches/opl4vibeg.json の書き込みを順に受けて、AWM の 1 チャンネルを鳴らした WAV を作る。

    py opl4vibegsim.py --check RUN_DIR                 答えを変えた組を全部作り、opl4vibeg.py の答えと突き合わせる
    py opl4vibegsim.py OUT.wav [--depth 24|48|60|now|0] [--law add|prop|bit9] [--eg 1|2] [--damp level|stage]
                               [--lforst hold|keyon]
                               [--write-ms MS] [--sleep-ms MS] [--hitch-ms MS] [--load-ms MS] [--patch PATCH] [--clean]

レジスタの書き込みはパッチのものをそのまま通すので、パッチの書き方の誤り（波形番号の後の待ちが足りない、LFO を
リセットしたまま鳴らす）も、答えの外れとして出る。--check は、それぞれを壊したパッチも通す。

模型が持つもの：
  波形    56 サンプルで 1 周する矩形波（対照の YMFMEngine の 393.75Hz に合わせた。YRW801 の中身は使わない）
  ヘッダ  08h を書いてから --load-ms（既定 0.3ms）後に、80h・98h・B0h・C8h・E0h を HEADER の値で上書きする
  LFO     速さ 1 は 12/2^18 周期/サンプル（ymfm の刻み）。68h の bit5 は、--lforst hold なら 1 の間 LFO を止め、0 で最初から
          進む（openMSX の形）。keyon なら、キーオンの瞬間に最初に戻すだけ（ymfm の形）
  振れ    --depth の F-number の単位。24 と 48 は ymfm の 7bit の三角波、60 は openMSX の注記の 16 段の階段。now は、上流の
          ymfm の足し方（Octave で桁をずらした後の値に足す）。--law prop は F-number に比例させる。bit9 は、F-number の bit9 が 1 のとき、
          段を 1.5 倍して切り捨てる（--depth 60 だけ）
  EG      速さは、マニュアルの DAMP の時間（−12dB まで 256 サンプル。openMSX の注記）を速さ 48 とし、4 段ごとに倍。最大の
          速さは、同じく −12〜−48dB の 96 サンプルから。--eg 2 は 2 倍で進める（直す前の ymfm）
  DAMP    level は減衰量で速さを選ぶ（−12dB まで速さ 48）。stage は、D1R の段では level と同じ、D2R の段では、はじめから
          最大の速さ
--clean を付けなければ、書き込みの時間（--write-ms、既定 1.0）と、待ちごとの眠りの伸び（0〜--sleep-ms、既定 5）を入れ、
recsim.py の録音機の模型を通す。--hitch-ms は、V の途中で 1 回だけ起きる引っかかり。
"""
import argparse, json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import notes, opl4vibeg, recsim

HERE = Path(__file__).resolve().parent
PATCH = HERE / 'patches' / 'opl4vibeg.json'
FS = 44100
LOOP = 56
HEADER = {0x80: 0x00, 0x98: 0xF4, 0xB0: 0x31, 0xC8: 0xF8, 0xE0: 0x00}   # 仮の値。書いた設定が消えたと分かればよい
LFO_STEPS = (1, 12, 19, 25, 31, 35, 37, 42)
FULL = 1023
LEVEL = 0.2


def eg_speed(raw):
    """1 サンプルあたりの減衰量（1 = 0.09375dB）。レート補正なし"""
    return 0.0 if raw == 0 else 384 / 96 if raw == 15 else 128 / 256 * 2 ** ((raw * 4 - 48) / 4)


class Voice:
    def __init__(self, o):
        self.o = o
        self.reg = {}
        self.pos, self.lfo, self.att = 0.0, 0, float(FULL)
        self.stage, self.key = 'R', False
        self.pending = None

    def write(self, reg, val):
        self.reg[reg] = val
        if reg == 0x08:
            self.pending = int(self.o['load_ms'] * FS / 1000)
        elif reg == 0x68:
            on = bool(val & 0x80)
            if val & 0x20 and (self.o['lforst'] == 'hold' or on and not self.key):
                self.lfo = 0
            if on and not self.key:
                self.pos, self.att, self.stage = 0.0, 0.0, 'D1'
            elif self.key and not on:
                self.stage = 'R'
            self.key = on

    def run(self, n):
        out = []
        while n > 0:
            k = n if self.pending is None else min(n, max(self.pending, 0))
            if self.pending is not None and k >= self.pending:
                out.append(self.chunk(k))
                self.reg.update(HEADER)
                self.pending = None
            else:
                out.append(self.chunk(k))
                if self.pending is not None:
                    self.pending -= k
            n -= k
        return np.concatenate(out) if out else np.zeros(0)

    def chunk(self, n):
        if n <= 0:
            return np.zeros(0)
        g = self.reg.get
        octave = (g(0x38, 0) >> 4) - (16 if g(0x38, 0) & 0x80 else 0)
        fnum = ((g(0x38, 0) & 7) << 7) | (g(0x20, 0) >> 1)
        step = np.full(n, (1024 + fnum) * 2.0 ** (octave - 11))      # Octave 0・F-number 0 で 0.5
        c = self.lfo_run(n)
        if c is not None:
            step = step + self.vibrato(c, octave, fnum)
        p = self.pos + np.concatenate([[0], np.cumsum(step)])
        self.pos = float(p[-1] % LOOP)
        return LEVEL * self.wave(p[:-1] % LOOP) * self.envelope(n) * (1.0 if c is None else self.tremolo(c))

    def wave(self, p):
        return np.where(p < LOOP / 2, 1.0, -1.0)

    def lfo_run(self, n):
        """LFO を n サンプル進め、サンプルごとの位相（1 周が 2^18）を返す。振れが出ない間は None"""
        g = self.reg.get
        if self.o['lforst'] == 'hold' and g(0x68, 0) & 0x20:
            return None
        speed = LFO_STEPS[(g(0x80, 0) >> 3) & 7]
        c = self.lfo + np.arange(n) * speed
        self.lfo = int((self.lfo + n * speed) % (1 << 18))
        return c

    def vibrato(self, c, octave, fnum):
        """波形の番地の進みに足す量"""
        if self.reg.get(0x80, 0) & 7 != 7 or self.o['depth'] == 0:
            return 0.0
        u = self.units(c)
        if self.o['depth'] == 'now':
            return u * (1 / 65536)
        if self.o['law'] == 'prop':
            u = u * (1024 + fnum) / 1024
        if self.o['law'] == 'bit9' and fnum >> 9:
            n = np.abs(u) // 4
            u = np.sign(u) * 4 * (n + n // 2)
        return u * 2.0 ** (octave - 11)

    def tremolo(self, c):
        """トレモロの大きさの倍率。この試験は使わない"""
        return 1.0

    def units(self, c):
        """F-number の単位の振れ"""
        d = self.o['depth']
        if d == 60:
            s = (c % (1 << 18)) >> 12
            v = np.where(s & 0x10, s ^ 0x1F, s) & 0x0F
            return 4 * np.where(s & 0x20, -v, v)
        c = c + (1 << 16)
        v = (c >> 10) & 0x7F
        v = np.where(c & (1 << 17), v ^ 0x7F, v) - 0x40
        return (v * (96 if d == 48 else 48)) >> 7

    def envelope(self, n):
        """今の段の速さで n サンプル進める。段の境目と DAMP の −12dB で速さが変わる"""
        g = self.reg.get
        out, left = np.zeros(n), n
        while left > 0:
            dl = (g(0xB0, 0) >> 4)
            dl = 992 if dl == 15 else dl * 32
            if self.stage == 'D1' and self.att >= dl:
                self.stage = 'D2'
            limit = FULL
            if g(0x68, 0) & 0x40:
                slow = self.att < 128 and not (self.o['damp'] == 'stage' and self.stage == 'D2')
                v = eg_speed(12) if slow else eg_speed(15)
                limit = 128 if slow else FULL
            else:
                v = eg_speed({'D1': g(0x98, 0) & 15, 'D2': g(0xB0, 0) & 15, 'R': g(0xC8, 0) & 15}[self.stage])
                limit = dl if self.stage == 'D1' else FULL
            v *= self.o['eg']
            k = left if v == 0 or self.att >= FULL else min(left, max(int(np.ceil((limit - self.att) / v)), 1))
            seg = np.minimum(self.att + v * np.arange(k), FULL)
            out[n - left:n - left + k] = np.where(seg >= FULL, 0.0, 10 ** (-seg * 0.09375 / 20))
            self.att = min(self.att + v * k, FULL)
            left -= k
        return out


def render(patch, o, seed=1, voice=Voice):
    """パッチを FMEngineTest と同じ順に鳴らす。書き込みは 1 件 write_ms。注記に o['hitch_at'] を含む区間は hitch_ms だけ延びる"""
    chip = json.loads(Path(patch).read_text(encoding='utf-8'))['chips']['OPL4']
    v, out, t = voice(o), [], [0.0, 0]
    rng = np.random.default_rng(seed)

    def wait(ms):
        t[0] += ms
        n = int(t[0] * FS / 1000)
        out.append(v.run(n - t[1]))
        t[1] = n

    def write(lst):
        for r in lst:
            if r['port'] == 2:
                v.write(int(r['reg'], 16), int(r['val'], 16))
            wait(o['write_ms'])

    write(chip['init'])
    for ch in chip['channels']:
        write(ch['init'] + ch['key_on'])
        wait(ch['note_ms'] + rng.uniform(0, o['sleep_ms']) + (o['hitch_ms'] if o['hitch_at'] in ch['_comment'] else 0))
        write(ch['key_off'])
        wait(ch['rest_ms'] + rng.uniform(0, o['sleep_ms']) if ch['rest_ms'] else 0)
    y = np.concatenate(out)
    return np.stack([y, y], axis=1)


def make(patch, o, path, clean=False, seed=1, rec=None, voice=Voice):
    if clean:
        recsim.write_wav(path, render(patch, dict(o, write_ms=0.0, sleep_ms=0.0, hitch_ms=0.0), voice=voice), FS)
        return
    x = render(patch, o, seed, voice)
    whole = [dict(t_on=0, note=len(x) * 1000 / FS, rest=0)]
    y, rate, _ = recsim.record(x, FS, whole, rec or recsim.Recorder(gain_db=0.0), seed)
    recsim.write_wav(path, y, rate)


BASE = dict(depth=48, law='add', eg=1, damp='level', lforst='hold', load_ms=0.3, write_ms=1.0, sleep_ms=5.0, hitch_ms=0.0,
            hitch_at=' V2 ')
# (名前, 模型の答え, パッチの壊し方, 見込みの答え〔summary() の順〕)
CASES = [
    ('24 足し算', dict(depth=24), None, ['24', 'add 24', 'none', '1x', 'slow', 'slow']),
    ('48 足し算、リセットは止めない', dict(depth=48, lforst='keyon'), None, ['48', 'add 48', '48', '1x', 'slow', 'slow']),
    ('60 足し算', dict(depth=60), None, ['60', 'add 60', 'none', '1x', 'slow', 'slow']),
    ('24 比例', dict(depth=24, law='prop'), None, ['24', 'prop 24', 'none', '1x', 'slow', 'slow']),
    ('48 比例、EG 2 倍', dict(depth=48, law='prop', eg=2), None, ['48', 'prop 48', 'none', '2x', 'slow2x', 'slow2x']),
    ('60 比例、DAMP は段で選ぶ、リセットは止めない', dict(depth=60, law='prop', damp='stage', lforst='keyon'), None,
     ['60', 'prop 60', '60', '1x', 'slow', 'fast']),
    ('上流の ymfm の足し方、EG 2 倍、DAMP は段で選ぶ', dict(depth='now', eg=2, damp='stage', lforst='keyon'), None,
     ['oct', 'oct', 'oct', '2x', 'slow2x', 'fast']),
    ('振れない', dict(depth=0), None, ['none', 'none', 'none', '1x', 'slow', 'slow']),
    ('書き込みが遅い（5ms）、眠りが 15ms まで伸びる', dict(depth=60, write_ms=5.0, sleep_ms=15.0), None,
     ['60', 'add 60', 'none', '1x', 'slow', 'slow']),
    ('途中で 250ms 引っかかる', dict(depth='now', hitch_ms=250.0, damp='stage'), None,
     ['oct', 'oct', 'none', '1x', 'slow', 'fast']),
    ('壊す：波形番号の後を待たない', dict(load_ms=15.0), 'nowait', None),
    ('壊す：LFO をリセットしたまま', dict(), 'lforst', None),
    ('60、bit9 で 1.5 倍', dict(depth=60, law='bit9'), None, ['60', 'bit9 60', 'none', '1x', 'slow', 'slow']),
]


def broken(patch, how):
    j = json.loads(Path(patch).read_text(encoding='utf-8'))
    for ch in j['chips']['OPL4']['channels']:
        if how == 'nowait' and ch['_comment'].startswith('load'):
            ch['note_ms'] = 0
        if how == 'lforst':
            for r in ch['key_on']:
                if r['reg'] == '0x68':
                    r['val'] = f"0x{int(r['val'], 16) | 0x20:02X}"
    return j


def run_case(args):
    i, run = args
    name, over, how, want = CASES[i]
    patch = PATCH
    if how:
        patch = Path(run) / f'case{i}.json'
        patch.write_text(json.dumps(broken(PATCH, how), ensure_ascii=False), encoding='utf-8')
    wav = Path(run) / f'case{i}.wav'
    make(patch, dict(BASE, **over), wav, seed=i + 1)
    res, why = opl4vibeg.judge_wav(patch, wav, False)
    got = [why] if why else [v for _k, v in opl4vibeg.summary(res[0])]
    return i, got


def check(run):
    Path(run).mkdir(parents=True, exist_ok=True)
    bad = 0
    with ProcessPoolExecutor(max_workers=4) as ex:
        for i, got in ex.map(run_case, [(i, str(run)) for i in range(len(CASES))]):
            name, over, how, want = CASES[i]
            if want is None:
                # 壊したパッチは、正しいパッチの答えと違わなければならない
                good = ['48', 'add 48', 'none', '1x', 'slow', 'slow']
                ok = got != good
            else:
                ok = got == want
            bad += not ok
            print(f"{'OK' if ok else 'NG'}  {name}：{' | '.join(got)}" + ('' if ok or want is None else f"（見込み {' | '.join(want)}）"))
    print(f'NG の数：{bad} / {len(CASES)}')
    return bad


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description='opl4vibeg.py の判別力を確かめる模型')
    ap.add_argument('out')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--depth', default='48', choices=['0', '24', '48', '60', 'now'])
    ap.add_argument('--law', default='add', choices=['add', 'prop', 'bit9'])
    ap.add_argument('--eg', type=int, default=1, choices=[1, 2])
    ap.add_argument('--damp', default='level', choices=['level', 'stage'])
    ap.add_argument('--lforst', default='hold', choices=['hold', 'keyon'])
    ap.add_argument('--write-ms', type=float, default=1.0)
    ap.add_argument('--sleep-ms', type=float, default=5.0)
    ap.add_argument('--hitch-ms', type=float, default=0.0)
    ap.add_argument('--load-ms', type=float, default=0.3)
    ap.add_argument('--patch', default=str(PATCH))
    ap.add_argument('--clean', action='store_true')
    a = ap.parse_args()
    if a.check:
        sys.exit(1 if check(a.out) else 0)
    o = dict(depth=a.depth if a.depth == 'now' else int(a.depth), law=a.law, eg=a.eg, damp=a.damp, lforst=a.lforst,
             write_ms=a.write_ms, load_ms=a.load_ms, sleep_ms=a.sleep_ms, hitch_ms=a.hitch_ms, hitch_at=BASE['hitch_at'])
    make(a.patch, o, a.out, a.clean)


if __name__ == '__main__':
    main()
