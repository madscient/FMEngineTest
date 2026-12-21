"""opl4vibstep.py の判別力を確かめる模型。patches/opl4vibstep.json の書き込みを順に受けて、AWM の 1 チャンネルを鳴らした WAV を作る。

    py opl4vibstepsim.py RUN_DIR [--jobs N] [--only 番号 ...]

答えを変えた組（CASES）を全部作り、opl4vibstep.py の答えと突き合わせる。NG の数が 0 であること。

波形・ヘッダの上書き・EG・書き込みの時間・録音機は opl4vibegsim.py の模型のまま使い、LFO だけを差し替える：
  form    段の値の式。opl4vibstep.py の FORMS の名前か、zero（振れない）、now（上流の ymfm。Octave で桁をずらした後の値に足す）、
          chip+1（chip の、深さ 4 の段 15 だけを 1 大きくしたもの）
  clock   free は、録音の頭から止まらない 1023.75 サンプル刻みの時計で位置を進める（実チップの形）。reset は、リセットを
          下ろした所から数える（1 段 4096 サンプル。openMSX の形）
  lforst  68h の bit5 を立てたとき。hold は位置を 0 にして止める。freeze は、鳴っている間に立てると、その位置で止め、下ろすと続きから。
          behind は、鳴っている間に立てると、振れを出さずに見えない所で進める。keyon は、立てたままキーオンした瞬間にだけ 0 に戻し、
          止めない（上流の ymfm の形）
  wave    line は、波形の標本の間を直線で補う（openMSX の形）。hold は、補わずに標本をそのまま出す（ymfm の形）。hold では矩形波の
          折り返しが基音のそばに来て、段の値の読みが濁る。実チップの録音の外れ（最大 0.05）は line の側
  rekey   bit5 を触らずに鳴らし直したとき。run は続きから、zero はキーオンで 0 に戻る、freeze はキーオフの間止まる
"""
import argparse, json, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import opl4vibegsim as sim
import opl4vibstep as judge
import recsim

PATCH = Path(__file__).resolve().parent / 'patches' / 'opl4vibstep.json'
BASE = dict(sim.BASE, form='chip', clock='free', lforst='hold', rekey='run', wave='line', hitch_at='なし')


class StepVoice(sim.Voice):
    def __init__(self, o):
        super().__init__(o)
        self.now = 0

    def write(self, reg, val):
        if reg == 0x68 and not self.key:
            if val & 0x20 and self.o['lforst'] in ('freeze', 'behind') or val & 0x80 and self.o['rekey'] == 'zero':
                self.lfo = 0
        super().write(reg, val)

    def lfo_run(self, n):
        held = bool(self.reg.get(0x68, 0) & 0x20)
        mode = self.o['lforst']
        speed = sim.LFO_STEPS[(self.reg.get(0x80, 0) >> 3) & 7]
        i = np.arange(n + 1)
        if held and (mode in ('hold', 'freeze') or mode == 'behind' and not self.key) or self.o['rekey'] == 'freeze' and not self.key:
            c = np.zeros(n + 1, dtype=np.int64)
        elif self.o['clock'] == 'free':
            c = np.floor((self.now + i) * speed / judge.TICK).astype(np.int64) * 1024
            c -= c[0]
        else:
            c = i * speed
        self.now += n
        c = (self.lfo + c) % (1 << 18)
        self.lfo = int(c[n])
        return None if held and mode != 'keyon' else c[:n]

    def wave(self, p):
        if self.o['wave'] == 'hold':
            return super().wave(p)
        i = np.floor(p)
        a, b = super().wave(i), super().wave((i + 1) % sim.LOOP)
        return a + (b - a) * (p - i)

    def vibrato(self, c, octave, fnum):
        d, form = self.reg.get(0x80, 0) & 7, self.o['form']
        if d == 0 or form == 'zero':
            return 0.0
        if form == 'now':
            v = ((c + (1 << 16)) >> 10) & 0xFF
            v = np.where(v & 0x80, v ^ 0xFF, v) - 0x40
            return ((v * judge.SMALL[d]) >> 7) / 65536
        table = judge.want_steps(form.split('+')[0], d, fnum, 64)
        if form == 'chip+1' and d == 4:
            table[15] += 1
        return table[c >> 12] * 2.0 ** (octave - 11)

    def tremolo(self, c):
        if self.reg.get(0xE0, 0) & 7 != 7:
            return 1.0
        v = (c >> 10) & 0xFF
        return 10 ** (-np.where(v & 0x80, v ^ 0xFF, v) * 0.09375 / 20)


GOOD = ['chip', 'free', 'stop/zero', 'run', 'run', 'stop']
QUIET = recsim.Recorder(gain_db=-24.0, white_db=-75.0)


def but(**kw):
    """GOOD の一部を変えた見込み。並びは opl4vibstep.py の答えの順"""
    return [kw.get(k, g) for k, g in zip(('form', 'clock', 'mid', 'rekey', 'early', 'am'), GOOD)]


# (名前, 模型の答え, パッチの壊し方, 見込みの答え)。見込みの並びの中の None は、答えが 1 つに決まらないので見ない所。
# 'ちがう' は、正しいパッチの答え（GOOD）と違えばよい。'止まる' は、答えを出さずに止まること
CASES = [
    ('実チップの形', {}, None, GOOD),
    ('openMSX の形', dict(form='openmsx', clock='reset'), None, but(form='openmsx', clock='reset')),
    ('openMSX の式に bit9 の 1.5 倍', dict(form='openmsx-bit9'), None, but(form='openmsx-bit9')),
    ('比例', dict(form='prop', clock='reset'), None, but(form='prop', clock='reset')),
    ('段の値が 1 か所だけ 1 違う', dict(form='chip+1'), None, but(form='?')),
    # 深さ 7 でも ±0.75 にしかならず、位相の当てはめが成り立つかは雑音しだい
    ('上流の ymfm の足し方', dict(form='now', clock='reset'), None, but(form='?', clock=None, mid=None, rekey=None, early=None)),
    ('振れない', dict(form='zero'), None, but(form='none', clock='?', mid='?', rekey='?', early='?')),
    # キーオンで LFO が 0 に戻らないので、段の番号が音ごとにずれ、段の値も先行も読めない
    ('リセットを見ない（上流の ymfm）', dict(lforst='keyon', clock='reset'), None, but(form='?', clock='?', mid='run', early='?', am='run')),
    ('リセットの間は位置を保つ', dict(lforst='freeze'), None, but(mid='stop/freeze')),
    ('リセットの間も見えない所で進む', dict(lforst='behind'), None, but(mid='stop/behind')),
    ('キーオンで 0 に戻る', dict(rekey='zero', clock='reset'), None, but(clock='reset', rekey='zero', early='zero')),
    ('キーオフの間は止まる', dict(rekey='freeze', clock='reset'), None, but(clock='reset', rekey='freeze', early='zero')),
    ('書き込みが遅い（5ms）、眠りが 15ms まで伸びる', dict(write_ms=5.0, sleep_ms=15.0), None, GOOD),
    ('録音が小さく、雑音が大きい', dict(rec=QUIET), None, GOOD),
    ('mid1 の途中で 250ms 引っかかる', dict(hitch_ms=250.0, hitch_at='mid1 #0'), None, but(mid='?')),
    ('early1 の間が 250ms 伸びる', dict(hitch_ms=250.0, hitch_at='early1 #0'), None, but(early='?')),
    ('波形を補間しない', dict(wave='hold'), None, GOOD),
    ('壊す：波形番号の後を待たない', dict(load_ms=30.0), None, 'ちがう'),
    ('壊す：LFO をリセットしたまま', {}, 'lforst', but(form='none', clock='?', mid='?', rekey='?', early='?', am='?')),
    ('壊す：音が 1 つ鳴らない', {}, 'mute', '止まる'),
]


def broken(how):
    j = json.loads(PATCH.read_text(encoding='utf-8'))
    for ch in j['chips']['OPL4']['channels']:
        if how == 'mute' and ' d5_f200 #0' in ch['_comment']:
            ch['key_on'] = []
        if how == 'lforst':
            for r in ch['key_on']:
                if r['reg'] == '0x68':
                    r['val'] = f"0x{int(r['val'], 16) | 0x20:02X}"
    return j


def run_case(args):
    i, run = args
    _name, over, how, _want = CASES[i]
    patch = PATCH
    if how:
        patch = Path(run) / f'case{i}.json'
        patch.write_text(json.dumps(broken(how), ensure_ascii=False), encoding='utf-8')
    wav = Path(run) / f'case{i}.wav'
    o = dict(BASE, **over)
    sim.make(patch, o, wav, seed=i + 1, rec=o.pop('rec', None), voice=StepVoice)
    res, why = judge.judge_wav(patch, wav)
    return i, why or [v for _k, v in res[1]], None if why else res[3]


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description='opl4vibstep.py の判別力を確かめる模型')
    ap.add_argument('run_dir')
    ap.add_argument('--jobs', type=int, default=4, help='同時に走らせる数')
    ap.add_argument('--only', type=int, nargs='+', help='CASES の番号（0 から）')
    a = ap.parse_args()
    Path(a.run_dir).mkdir(parents=True, exist_ok=True)
    pickup = a.only or range(len(CASES))
    bad, t0 = 0, time.perf_counter()
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for i, got, lines in ex.map(run_case, [(i, a.run_dir) for i in pickup]):
            name, _over, _how, want = CASES[i]
            stopped = isinstance(got, str)
            ok = (stopped if want == '止まる' else got != GOOD if want == 'ちがう' else
                  not stopped and all(w in (None, g) for w, g in zip(want, got)))
            bad += not ok
            print(f"{'OK' if ok else 'NG'}  {i:2d} {name}：{got if isinstance(got, str) else ' | '.join(got)}"
                  + ('' if ok or isinstance(want, str) else f"（見込み {' | '.join(w or '-' for w in want)}）"), flush=True)
            if not ok and lines:
                print('\n'.join(f'      {t}' for t in lines))
    print(f'NG の数：{bad} / {len(pickup)}（{time.perf_counter() - t0:.0f} 秒）')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
