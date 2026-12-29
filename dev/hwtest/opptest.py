"""YM2164（OPP）だけにある 2 つの働きを、実チップで鳴らして録り、Nuked-OPM と YM2151-LLE の見込みと比べる。
  塗る値：テストレジスタ 09h の b4 を 1 にすると、00h〜07h と 20h〜FFh の全部が上書きされ、0 に戻しても残る
  TL の動き：TL（60h〜7Fh）を b7=1 で書くと、00h〜07h の速さで少しずつ動く

    py opptest.py model OPPSIM DIR                 2 つのコアの見込みを DIR に描く（OPPSIM は oppref/oppsim.c を組んだ exe）
    py opptest.py take DIR --port COMn --device NAME [--light-slot 0] [--takes 3] [--part PART ...]
                                                   SPFM Light の台で鳴らし、録音を DIR に置く。走らせる前に利用者に一声かける
    py opptest.py show DIR                         見込みと録音を並べ、録音がどの見込みと合うかを出す
    py opptest.py fine OPPSIM                      塗った値が全ビット 1 より 1 つ小さかったら測定に出るかを、コアで計算する

FMEngineTest とパッチを使わない。時刻ごとの音量で判定するが、FMEngineTest は書き込みを送った時刻を残さず、遅れも積もるため。
fitom_hw.dll を直に呼び、時刻表どおりに書いて、送った時刻を残す。録音は、ほかの試験と同じ tones-mga.ps1 の -RecordOnly（隣の openMSX_Y8960）。

部分（PARTS）ごとに 1 つの短い曲で、どれも頭に目印の音（440Hz、TL = MARK_TL）がある。音量はこの目印を 0 dB とする。
  id           09h の b3 で音が止まり、01h の b3 では止まらないか（YM2164。YM2151 は逆）。これが通らない回は、ほかを読まない
  fill-*       塗ってから、GROUPS の組を 1 つだけ書き直さずに鳴らす。残した組が塗られた値のまま鳴る。pitch は音の高さと
               左右で見る組、level は音量で見る組
  none-*       同じ手順で、塗らないもの（対照）
  range        1 回塗って、KC を全 8 チャンネル、MUL を C2 を除く 24 スロットで見る
  bits         上に出ないビット（AM の許可・AMS・KS・DT2・D1L・CON・FB）と、残る 8 スロット（C2）の MUL
  v03〜vFF     TL を 80→16 と 16→80 へ b7=1 で動かす。00h は部分の名前の値
  direct       b7=0 で書く
  stop         止まる位置。直に書いた 15・16・17 と、上げ下げで着いた 16 の音量を、1 つの音の中で比べる
  midway       動いている途中に書き直す

合う・合わないの許容（TOL_*）は、2 つのコアの差と、2026-12-27 の録音 3 回の外れより広く、見込みどうしの差より狭く取ってある。

take は、部分ごとに別のプロセスで鳴らす（台は、開いたプロセスが終わるまで放されない）。混んだ PC では書き込みが数十 ms 以上
遅れるので、送った時刻を記録し、区間の頭が LATE_MS より大きくずれた回は捨てて録り直す。
"""
import argparse, ctypes, json, math, os, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from mkhw import CATALOGS, INPUTS, RECORDER, check_fresh, provenance
from notes import read_wav

HERE = Path(__file__).resolve().parent
CLOCK = 3579545
FS_CHIP = CLOCK / 64
STEP = 1.2e-3           # 書き込み 1 件の間隔（秒）。USB を通ると 1 件に約 1ms かかる
MARK = 0.3              # 目印の音の時刻（秒）
MARK_TL = 0x10          # TL = 0 では録音が飽和した
LATE_MS = 15
TRIES = 5
HI, LO = 80, 16         # TL の動きの、小さい音と大きい音
SPEEDS = (0x03, 0x07, 0x10, 0x40, 0xFF)
EIGHTH_DB = 20 * math.log10(2) / 64     # TL の 1/8 段
SLOTS = (0, 8, 16, 24)  # レジスタの並び。M1・M2・C1・C2
KEYS = {0: 0x08, 16: 0x10, 8: 0x20, 24: 0x40}
SILENT = -45.0          # 録音の雑音の床は、目印から −50 dB 前後。これより下は同じとみなす
TOL_HZ, TOL_SWEEP, TOL_PERIOD, TOL_DB, TOL_HARM = 4e-4, 0.02, 0.05, 3.5, 1.0
LOW_HZ = 50             # これより低い音は、区間に数周期しか入らず、1Hz までしか決まらない

# 残す組: (基の値の差し替え, 先に書くもの, 鳴らす ms, 見方)。基の値は、00h・FFh・塗らないの 3 つが違う音になるように選ぶ
LFO_PM = ((0x18, 0xC8), (0x19, 0xFF), (0x1B, 2))
LFO_AM = ((0x18, 0xC8), (0x19, 0x7F), (0x1B, 2))
LV = (45, 95, 195, 295, 595)
GROUPS = {
    '00h': ({0x60: HI, 0x28: 0x7A}, (), 420, ('level', (3520,), (25, 95, 195, 295))),
    '20h': ({0x20: 0x47}, (), 200, ('sides',)),
    '28h': ({}, (), 300, ('pitch',)),
    '30h': ({0x30: 0x80}, (), 300, ('pitch',)),
    '38h': ({0x38: 0x50}, LFO_PM, 800, ('sweep',)),
    '40h': ({}, (), 300, ('pitch',)),
    '60h': ({0x60: 0x20}, (), 420, ('level', (220,), LV[:4])),
    '80h': ({0x80: 0x0A}, (), 700, ('level', (220,), LV)),
    'A0h': ({0xA0: 0x0A, 0xE0: 0xFF}, (), 700, ('level', (220,), LV)),
    'C0h': ({0xC0: 0x4A}, (), 700, ('level', (220, 311.1, 380.8), LV)),
    'E0h': ({0xE0: 7}, (), 150, ('level', (220,), (45, 95, 195, 395))),     # 鍵を離した後（AFTER）を見る
    '00h+60h': ({0x60: 0x20}, (), 700, ('level', (220,), LV)),
    'b4中の書き込み': ({}, (), 300, ('pitch',)),
}
AFTER = 'E0h 離した後'
KEEP = {'00h+60h': (0x00, 0x60), 'b4中の書き込み': (0x40,)}
PITCH = ('20h', '28h', '30h', '38h', '40h', 'b4中の書き込み')
# 名前: (残す組, 基の値の差し替え, 先に書くもの, キーオン, 見方)
BITS = {
    'AMの許可(A0h)': (0xA0, {0x38: 3}, LFO_AM, 0x40, ('swing',)),
    'AMS(38h)': (0x38, {0xA0: 0x80}, LFO_AM, 0x40, ('swing',)),
    'KS(80h)': (0x80, {0xA0: 0x08, 0xE0: 0xFF, 0x28: 0x5A}, (), 0x40, ('level', (880,), (45, 95, 195, 395))),
    'DT2(C0h)': (0xC0, {0xE0: 0xFF}, (), 0x40, ('pitch',)),
    'D1L(E0h)': (0xE0, {0xA0: 0x0C}, (), 0x40, ('level', (220,), (95, 195, 295, 395))),
    'CON・FB(20h)': (0x20, {0x20: 0xC0}, (), 0x08, ('harmonics',)),
}
BASE = {0x20: 0xC7, 0x28: 0x4A, 0x30: 0, 0x38: 0, 0x40: 1, 0x60: 0, 0x80: 0x1F, 0xA0: 0, 0xC0: 0, 0xE0: 0x0F, 0x00: 0x10}
PARTS = ['id', 'fill-pitch', 'fill-level', 'none-pitch', 'none-level', 'range', 'bits',
         *(f'v{n:02X}' for n in SPEEDS), 'direct', 'stop', 'midway']
MARKED = '目印'


# ---- 曲

class Seq:
    """書き込みの時刻表。ev = [(秒, レジスタ, 値)]、seg = {区間の名前: (頭, 終わり)}"""

    def __init__(self):
        self.t, self.ev, self.seg = 0.1, [], {}
        self.quiet()
        self.voice({0x60: MARK_TL})
        self.t = MARK - STEP
        self.key(0x40)
        self.note(MARKED, 200)
        self.key(0)
        self.wait(60)

    def w(self, *pairs):
        for r, v in pairs:
            self.ev.append((self.t, r, v))
            self.t += STEP

    def wait(self, ms):
        self.t += ms / 1000

    def note(self, name, ms):
        self.seg[name] = (self.t, self.t + ms / 1000)
        self.wait(ms)

    def quiet(self):
        """全チャンネルを離し、CH0 を最速で消して、テストレジスタ・雑音・LFO を戻す"""
        self.w((9, 0), *((8, c) for c in range(8)), *((0xE0 + o, 0x0F) for o in SLOTS),
               (0x0F, 0), (0x18, 0), (0x19, 0), (0x19, 0x80), (0x1B, 0))
        self.wait(60)

    def voice(self, over=None, skip=()):
        """CH0 の C2 だけを正弦波で鳴らす音色を、4 スロットぶん書く"""
        for g, v in {**BASE, **(over or {})}.items():
            if g in skip:
                continue
            if g < 0x40:
                self.w((g, v))
            else:
                self.w(*((g + o, v if o == 24 or g != 0x60 else 0x7F) for o in SLOTS))

    def key(self, v):
        self.w((8, v))

    def fill(self, during=()):
        self.w((9, 0x10))
        self.wait(3)
        if during:
            self.w(*during)
            self.wait(3)
        self.w((9, 0))
        self.wait(3)


def build(part):
    s = Seq()
    if part == 'id':
        s.quiet()
        s.voice({0x60: MARK_TL})
        s.key(0x40)
        s.note('前', 250)
        for r in (0x01, 0x09):
            s.w((r, 8))
            s.note(f'{r:02X}h=08h', 250)
            s.w((r, 0))
            s.note(f'{r:02X}h=00h', 250)
        s.key(0)
    elif part[:4] in ('fill', 'none'):
        fill, how = part.split('-')
        for g, (over, pre, ms, _) in GROUPS.items():
            if (how == 'pitch') != (g in PITCH):
                continue
            v = {**BASE, 0x60: MARK_TL, 0x28: 0x3A, **over}
            v = {k: v[k] for k in (*[k for k in BASE if k != 0], 0)}
            s.quiet()
            s.w(*pre)
            s.voice(v)
            during = ((0x58, 4),) if g.startswith('b4') else ()
            if fill == 'fill':
                s.fill(during)
            elif during:
                s.w(*during)
                s.wait(3)
            s.voice(v, KEEP.get(g) or (int(g[:2], 16),))
            s.key(0x40)
            if g == '00h':
                s.wait(60)
                s.w((0x78, 0x80 | LO))
            s.note(g, ms)
            if g == 'E0h':
                s.key(0)
                s.note(AFTER, 600)
            s.key(0)
            s.wait(30)
    elif part == 'range':
        s.quiet()
        for c in range(8):
            for o in SLOTS:
                s.w((0x40 + c + o, 1))
            s.w((0x28 + c, 0x3A))
        s.fill()
        for reg in ('KC', 'MUL'):
            for c in range(8):
                s.w((0x20 + c, 0xC7), (0x30 + c, 0), (0x38 + c, 0), (c, 0x10))
                if reg == 'MUL':
                    s.w((0x28 + c, 0x3A))
                for o in SLOTS:
                    s.w((0x60 + c + o, MARK_TL), (0x80 + c + o, 0x1F), (0xA0 + c + o, 0), (0xC0 + c + o, 0),
                        (0xE0 + c + o, 0x0F))
                    if reg == 'KC' and o == 24:
                        s.w((0x40 + c + o, 1))
                for o in SLOTS[:3] if reg == 'MUL' else (24,):     # C2 の MUL は KC を見るときに書き直している
                    s.w((8, KEYS[o] | c))
                    s.note(f'{reg} ch{c} +{o:02X}h', 130)
                    s.w((8, c))
                    s.wait(40)
    elif part == 'bits':
        for fill in ('塗る', '塗らない'):
            for g, (keep, over, pre, kon, _) in BITS.items():
                v = {0x60: MARK_TL, 0x28: 0x3A, **over}
                s.quiet()
                s.w(*pre)
                s.voice(v)
                s.w((0x60, MARK_TL))        # CON の試験で M1 も鳴らす
                if fill == '塗る':
                    s.fill()
                s.voice(v, (keep,))
                s.w((0x60, MARK_TL))
                s.key(kon)
                s.note(f'{g} {fill}', 420)
                s.key(0)
                s.wait(30)
        s.quiet()
        for c in range(8):
            s.w((0x58 + c, 1))
        s.fill()
        for c in range(8):
            s.w((0x20 + c, 0xC7), (0x28 + c, 0x3A), (0x30 + c, 0), (0x38 + c, 0), (0x78 + c, MARK_TL), (0x98 + c, 0x1F),
                (0xB8 + c, 0), (0xD8 + c, 0), (0xF8 + c, 0x0F))
            s.w((8, 0x40 | c))
            s.note(f'MUL ch{c} +18h', 130)
            s.w((8, c))
            s.wait(40)
    else:
        def start(kc, tl, n):
            s.quiet()
            s.voice({0x60: tl, 0x28: kc, 0x00: n})
            s.key(0x40)
            s.wait(60)

        tl = 0x78
        if part[0] == 'v':
            n = int(part[1:], 16)
            ms = min((n + 1) * 8 * (HI - LO) / FS_CHIP * 1000 * 1.1 + 60, 1200)
            for a, b in ((HI, LO), (LO, HI)):
                start(0x7A, a, n)
                s.w((tl, 0x80 | b))
                s.note(f'{a}→{b}', ms)
                s.key(0)
                s.wait(20)
        elif part == 'direct':
            for n in (0x00, 0x10, 0xFF):
                start(0x7A, HI, n)
                for a, b in ((HI, LO), (LO, HI)):
                    s.w((tl, b))
                    s.note(f'00h={n:02X}h {a}→{b}', 100)
                s.key(0)
        elif part == 'stop':
            start(0x4A, LO, 0)
            for k in range(6):
                for name, pre, v in (('直に16', None, LO), ('直に17', None, LO + 1), ('80→16', HI, 0x80 | LO),
                                     ('10→16', 10, 0x80 | LO), ('直に15', None, LO - 1)):
                    if pre is not None:
                        s.w((tl, pre))
                        s.wait(10)
                    s.w((tl, v))
                    s.wait(30)
                    s.note(f'{name} {k}', 200)
            s.key(0)
        elif part == 'midway':
            for name, w in (('b7=1 で 100', (tl, 0x80 | 100)), ('b7=1 で 16', (tl, 0x80 | LO)), ('b7=0 で 80', (tl, HI)),
                            ('00h を 40h', (0, 0x40))):
                start(0x7A, HI, 0x10)
                s.w((tl, 0x80 | LO))
                s.note(f'前 {name}', 78)
                s.w(w)
                s.note(f'後 {name}', 400)
                s.key(0)
        else:
            sys.exit(f'{part} という部分は無い（{"・".join(PARTS)}）')
    s.quiet()
    assert all(b[0] >= a[0] for a, b in zip(s.ev, s.ev[1:])), '時刻表の順が乱れている'
    return s


# ---- コアの描画と、実チップの録音

def render(oppsim, core, chip, s):
    """時刻表をコアに通した波形（FS_CHIP、2 列）。書き込みは 1 件 3 標本"""
    lines, pos = [], 0
    for t, r, v in s.ev:
        at = int(t * FS_CHIP)
        if at > pos:
            lines.append(f's {at - pos}')
            pos = at
        lines.append(f'w {r:02x} {v:02x}')
        pos += 3
    lines.append(f's {int((s.t + 0.2) * FS_CHIP) - pos}')
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / 'in.txt', Path(tmp) / 'out.raw'
        a.write_text('\n'.join(lines) + '\n')
        subprocess.run([str(oppsim), core, chip, str(a), str(b)], check=True, capture_output=True)
        return np.fromfile(b, '<i4').astype(np.float32).reshape(-1, 2) / 32768


def cmd_model(a):
    out, sim = Path(a.dir), Path(a.oppsim).resolve()
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(p, c, c, 'opp') for p in PARTS for c in ('lle', 'nuked')] + [('id', 'opm', 'nuked', 'opm')]
    with ThreadPoolExecutor(max((os.cpu_count() or 2) // 2, 1)) as ex:
        for (p, name, *_), x in zip(jobs, ex.map(lambda j: render(sim, j[2], j[3], build(j[0])), jobs)):
            np.save(out / f'{p}_{name}.npy', x)
    for p in PARTS:
        s = build(p)
        print(f'{p}: {s.t:.1f} 秒、書き込み {len(s.ev)} 件')


class Plugin:
    """fitom_hw.dll で、SPFM Light の台の 1 スロットを開く。port が「RE1:デスクリプション」なら、RE1 のマザーのスロット（CN3 が 0）を開く"""

    def __init__(self, plugin_dir, port, slot):
        self.dll = ctypes.CDLL(str(plugin_dir / 'fitom_hw.dll'))
        H = ctypes.c_void_p
        for name, args, res in (('Init', [ctypes.c_char_p], ctypes.c_int),
                                ('Open', [ctypes.c_char_p, ctypes.POINTER(H)], ctypes.c_int),
                                ('GetClock', [H], ctypes.c_int),
                                ('Write', [H, ctypes.c_uint16, ctypes.c_uint8], ctypes.c_int),
                                ('Reset', [H, ctypes.c_uint], ctypes.c_int),
                                ('Close', [H], None), ('Shutdown', [], None)):
            f = getattr(self.dll, 'HWPlugin_' + name)
            f.argtypes, f.restype = args, res
        self.h = H()
        kind, where = ('RE1', {'description': port[4:]}) if port.startswith('RE1:') else ('SPFM_LIGHT', {'port': port})
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'opp.json'
            prof = {'interfaces': [{'type': kind, **where, 'slots': [slot]}]}
            p.write_text(json.dumps(prof), encoding='utf-8')
            self.check('Init', self.dll.HWPlugin_Init(str(p).encode('utf-8')))
        o = json.dumps({'type': kind, 'slot': slot['slot']})
        r = self.dll.HWPlugin_Open(o.encode('utf-8'), ctypes.byref(self.h))
        if r != 0:
            self.dll.HWPlugin_Shutdown()
        self.check('Open', r)
        if kind == 'RE1':
            # RE1 は、開いてもチップがリセットされず、前に鳴らした音が残る。/IC は、ほかのスロットのチップにも効く
            r = self.dll.HWPlugin_Reset(self.h, 1000)
            if r != 0:
                self.close()
            self.check('Reset', r)

    @staticmethod
    def check(name, r):
        if r != 0:
            sys.exit(f'HWPlugin_{name} が {r} を返した')

    def write(self, r, v):
        self.check('Write', self.dll.HWPlugin_Write(self.h, r, v))

    def close(self):
        self.dll.HWPlugin_Close(self.h)
        self.dll.HWPlugin_Shutdown()


def cmd_one(a):
    """部分を 1 回鳴らして録る。区間の頭のずれが大きければ捨てて 3 を返す"""
    out, s = Path(a.dir), build(a.part[0])
    plugin_dir = Path(a.plugin_dir)
    slot = {'slot': a.light_slot, 'module': a.module}
    if a.chip:
        slot['chip'] = a.chip
    mm, k32 = ctypes.windll.winmm, ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    late = []
    with tempfile.TemporaryDirectory() as tmp:
        pl = Plugin(plugin_dir, a.port, slot)
        try:
            clock = pl.dll.HWPlugin_GetClock(pl.h)
            if clock != CLOCK:
                sys.exit(f'装置のクロックが {clock}。この試験は {CLOCK} の時刻で作ってある')
            sec = math.ceil(s.t + 2.5)
            rec = subprocess.Popen(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', a.recorder,
                                    '-Device', a.device, '-OutDir', tmp, '-RecordOnly', str(sec)],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
            said = b''
            for line in rec.stdout:             # この行を出した直後に録り始める
                said += line
                if b'capture device ' in line:
                    break
            else:
                sys.exit('録音が始まらない：' + said.decode('mbcs', 'replace'))
            k32.SetPriorityClass(k32.GetCurrentProcess(), 0x80)
            mm.timeBeginPeriod(1)
            t0 = time.perf_counter() + 1.0
            try:
                for t, r, v in s.ev:
                    while (d := t0 + t - time.perf_counter()) > 0:
                        if d > 0.003:
                            time.sleep(d - 0.002)
                    pl.write(r, v)
                    late.append((t, time.perf_counter() - (t0 + t)))
            finally:
                mm.timeEndPeriod(1)
                for c in range(8):
                    pl.write(8, c)
            rec.stdout.read()
            if rec.wait() != 0:
                sys.exit('録音に失敗した')
        finally:
            pl.close()
        name = f'{a.part[0]}_{a.take}'
        shutil.move(Path(tmp) / 'tones-mga.wav', out / f'{name}.wav')
    (out / f'{name}.json').write_text(json.dumps({'late': late}), encoding='utf-8')
    def drop():
        for e in ('.wav', '.json'):
            (out / (name + e)).unlink()

    try:
        c = Take(out / f'{name}.wav', a.part[0])
    except ValueError as e:
        drop()      # 残すと、次の take が録れた回とみなして飛ばす
        sys.exit(f'{name}: {e}。録音の口、台の出力のつまみ、スロットを見る')
    gone = max((c.seg[n][0] - x[0]) * 1000 for n, x in s.seg.items())
    print(f'{name}: 区間の頭のずれ 最大 {gone:.0f} ms、最大 {20 * np.log10(np.abs(c.x).max()):.1f} dBFS'
          + ('。捨てる' if gone > LATE_MS else ''), flush=True)
    if gone > LATE_MS:
        drop()
        sys.exit(3)


def cmd_take(a):
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    repos = Path(a.repos)
    hwif = Path(a.plugin_repo) if a.plugin_repo else repos / 'FitomHwIF'
    plugin_dir = Path(a.plugin_dir) if a.plugin_dir else hwif / 'build' / 'Release'
    rec = repos / RECORDER[0] / RECORDER[1]
    if not a.allow_stale:
        stale = check_fresh(plugin_dir / 'fitom_hw.dll', hwif, INPUTS['fitom_hw.dll'])
        if stale:
            sys.exit(stale + '（--allow-stale で通す）')
        for f in CATALOGS:
            if (plugin_dir / f).read_bytes() != (hwif / f).read_bytes():
                sys.exit(f'{plugin_dir / f} が {hwif.name} の {f} と違う（--allow-stale で通す）')
    record = [provenance('fitom_hw.dll', plugin_dir / 'fitom_hw.dll', hwif, INPUTS['fitom_hw.dll']),
              provenance(rec.name, rec, repos / RECORDER[0], [RECORDER[1]])]
    (out / 'binaries.txt').write_text('\n'.join(record) + '\n', encoding='utf-8', newline='\n')
    print('\n'.join(record), flush=True)
    for k in range(1, a.takes + 1):
        for part in a.part or PARTS:
            if (out / f'{part}_{k}.wav').exists():
                continue
            for _ in range(TRIES):
                r = subprocess.run([sys.executable, __file__, 'one', str(out), '--part', part, '--take', str(k),
                                    '--port', a.port, '--device', a.device, '--light-slot', str(a.light_slot),
                                    '--module', a.module, '--chip', a.chip, '--plugin-dir', str(plugin_dir),
                                    '--recorder', str(rec)]).returncode
                if r != 3:
                    break
            if r != 0:
                sys.exit(f'{part} の {k} 回目が録れない（{r}）')


# ---- 測る

def tone(m, fs):
    """(周波数, 大きさ dBFS)。FFT の山"""
    m = m - m.mean()
    if np.abs(m).max() < 1e-6:
        return 0.0, -180.0
    h, n = np.hanning(len(m)), 1 << 18
    X = np.abs(np.fft.rfft(m * h, n))
    lo = int(12 * n / fs)
    k = lo + int(X[lo:].argmax())
    a, b, c = np.log(X[k - 1:k + 2] + 1e-12)
    return (k + 0.5 * (a - c) / (a - 2 * b + c)) * fs / n, 20 * np.log10(2 * X[k] / h.sum() + 1e-9)


def band(m, fs, hz, win):
    """(hz のまわりだけの大きさ dBFS, 時刻)。win 秒ごと"""
    t = np.arange(len(m)) / fs
    n, k = max(int(win * fs), 1), max(int(round(fs / hz * max(1, round(win * hz)))), 1)
    c = np.convolve(m * np.exp(-2j * np.pi * hz * t), np.ones(k) / k, 'same')
    count = len(m) // n
    return 20 * np.log10(2 * np.abs(c[n // 2::n][:count]) + 1e-9), (np.arange(count) + 0.5) * n / fs


def sweep(m, fs):
    """LFO で揺れる音の高さ：(下の端, 上の端, 周期 ms)"""
    t = np.arange(len(m)) / fs
    k = int(fs * .012)
    z = np.convolve(m * np.exp(-2j * np.pi * 230 * t), np.hanning(k) / k, 'same')[k:-k]
    f = 230 + np.diff(np.unwrap(np.angle(z))) * fs / 2 / np.pi
    g = np.interp(np.arange(0, len(f) / fs, .002), np.arange(len(f)) / fs, f)
    g = g - g.mean()
    ac = np.correlate(g, g, 'full')[len(g) - 1:]
    neg = np.flatnonzero(ac < 0)
    return np.percentile(f, 1), np.percentile(f, 99), 2.0 * (neg[0] + ac[neg[0]:].argmax()) if len(neg) else 0.0


class Take:
    """1 つの部分の波形。cut() で区間を取る。録音なら、頭の目印で時刻を合わせ、区間の頭を実際に送った時刻に直す"""

    def __init__(self, path, part):
        self.name = path.stem.split('_')[-1]
        s = build(part)
        if path.suffix == '.npy':
            self.x, self.fs, self.seg = np.load(path).astype(float), FS_CHIP, dict(s.seg)
        else:
            self.x, self.fs = read_wav(path)
            self.x = self.x[max(self.start(), 0):]
            late = np.array(json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))['late'])
            base = np.median(late[:20, 1])
            self.seg = {}
            for n, (a, b) in s.seg.items():
                i = np.searchsorted(late[:, 0], a - 1e-9) - 1
                self.seg[n] = (a + max(late[i, 1] - base, 0), b)
        self.ref = tone(self.cut(MARKED, .03, -.02), self.fs)[1]

    def start(self):
        """目印の立ち上がりから、時刻表の 0 秒の標本を決める"""
        y = self.x.sum(1)
        y = y - np.convolve(y, np.ones(480) / 480, 'same')
        n = int(self.fs * 0.002)
        e = np.sqrt((y[:len(y) // n * n].reshape(-1, n) ** 2).mean(1))
        loud = e > 5 * np.median(e[5:200])
        held = np.convolve(loud, np.ones(10), 'valid') == 10       # 台を開いたときのポップを避ける
        if not held.any():
            raise ValueError('目印の音が見つからない')
        i = int(held.argmax())
        top = np.sort(e[i:i + 100])[-40:].mean()
        i += int((e[i:] > max(5 * np.median(e[5:200]), 0.3 * top)).argmax())
        return i * n - int(MARK * self.fs)

    def cut(self, n, head=.02, tail=-.01):
        a, b = self.seg[n]
        return self.x[int((a + head) * self.fs):int((b + tail) * self.fs)].sum(1) / 2

    def look(self, n, how):
        """区間を見方 how で測った値の組"""
        fs = self.fs
        if how[0] == 'pitch':
            f, d = tone(self.cut(n), fs)
            return f, d - self.ref
        if how[0] == 'sweep':
            return sweep(self.cut(n), fs)
        if how[0] == 'sides':
            a, b = self.seg[n]
            y = self.x[int((a + .02) * fs):int((b - .01) * fs)]
            return tuple(band(y[:, c], fs, 220, .05)[0][:-1].mean() - self.ref for c in (0, 1))
        if how[0] == 'swing':
            return (np.ptp(band(self.cut(n), fs, 220, .01)[0][2:-2]),)
        if how[0] == 'harmonics':
            m = self.cut(n, .05, -.02)
            return tuple(band(m, fs, 220 * k, .05)[0][1:-1].mean() - self.ref for k in range(1, 9))
        _, hz, at = how
        m = self.cut(n, 0, 0)
        e = np.max([band(m, fs, f, .01)[0] for f in hz], axis=0) - self.ref
        t = band(m, fs, hz[0], .01)[1] * 1000
        return tuple(e[np.abs(t - p).argmin()] for p in at)


def same(how, p, q):
    """2 つの測った値が、同じ音と言えるか"""
    p, q = np.array(p), np.array(q)
    if how[0] == 'pitch':
        if min(p[1], q[1]) < SILENT:
            return max(p[1], q[1]) < SILENT
        return abs(p[0] - q[0]) < (TOL_HZ * q[0] if q[0] > LOW_HZ else 1)
    if how[0] == 'sweep':
        return bool((np.abs(p[:2] / q[:2] - 1) < TOL_SWEEP).all() and abs(p[2] - q[2]) <= TOL_PERIOD * max(p[2], q[2]))
    if how[0] == 'swing':
        return (p[0] > 50) == (q[0] > 50) and (p[0] > 50 or abs(p[0] - q[0]) < TOL_DB)
    if how[0] == 'harmonics':
        if min(p[0], q[0]) < SILENT:
            return max(p[0], q[0]) < SILENT
        return bool((np.abs((p - p[0]) - (q - q[0])) < TOL_HARM).all())
    return bool((np.abs(np.maximum(p, SILENT) - np.maximum(q, SILENT)) < TOL_DB).all())


def text(how, v):
    db = lambda x: '  無音' if x < -90 else f'{x:6.1f}'
    if how[0] == 'pitch':
        return f'{v[0]:7.1f} Hz' if v[1] > SILENT else '無音'
    if how[0] == 'sweep':
        return f'{v[0]:.1f}〜{v[1]:.1f} Hz、周期 {v[2]:.0f} ms'
    if how[0] == 'sides':
        return f'L {db(v[0])} R {db(v[1])} dB'
    if how[0] == 'swing':
        return f'揺れ {v[0]:.1f} dB'
    if how[0] == 'harmonics':
        return '倍音 1〜8：' + ' '.join(map(db, v)) + ' dB'
    return ' '.join(f'{p}ms {db(x)}' for p, x in zip(how[2], v)) + ' dB'


def load(d, part):
    """({見込みの名前: Take}, [録音の Take])"""
    names = {'nuked': 'Nuked-OPM', 'lle': 'YM2151-LLE'}
    core = {names[c]: Take(d / f'{part}_{c}.npy', part) for c in names if (d / f'{part}_{c}.npy').exists()}
    if not core:
        sys.exit(f'{part} の見込みが {d} に無い。先に model を走らせる')
    return core, [Take(p, part) for p in sorted(d.glob(f'{part}_*.wav'))]


def compare(title, how, cands, takes, score):
    """見込みと録音を並べ、録音ごとに、合う見込みの名前を出す。takes = [(回, 値)]"""
    print(f'[{title}]')
    for n, v in cands.items():
        print(f'    {n:10s} {text(how, v)}')
    for k, v in takes:
        hit = [n for n, c in cands.items() if same(how, v, c)]
        for n in hit or ['どれとも合わない']:
            score[n] = score.get(n, 0) + 1
        print(f'    録音 {k:5s} {text(how, v)}  → {"・".join(hit) or "どれとも合わない"}')


def control(n, how, take, v, plain, score):
    """塗らない音が、どちらのコアとも合うかを数える"""
    k = '合う' if all(same(how, v, p) for p in plain) else f'合わない（{n}、録音 {take}：{text(how, v)}）'
    score[k] = score.get(k, 0) + 1


def total(name, score, takes):
    if takes:
        print(f'== {name}：' + '、'.join(f'{n} {c}' for n, c in sorted(score.items(), key=lambda i: -i[1])) + '\n')


def show_id(d):
    core, takes = load(d, 'id')
    cands = {'YM2164': core['Nuked-OPM'], 'YM2151': Take(d / 'id_opm.npy', 'id')}
    names = ('前', '01h=08h', '01h=00h', '09h=08h', '09h=00h')
    print('[id] ' + '・'.join(names) + ' の音量（dB）')
    how, score = ('sides',), {}
    val = lambda c: tuple(band(c.cut(n), c.fs, 440, .05)[0][:-1].mean() - c.ref for n in names)
    for n, c in cands.items():
        print(f'    {n:10s}', ' '.join(f'{x:7.1f}' for x in val(c)))
    for t in takes:
        hit = [n for n, c in cands.items() if same(how, val(t), val(c))]
        for n in hit or ['どちらでもない']:
            score[n] = score.get(n, 0) + 1
        print(f'    録音 {t.name:5s}', ' '.join(f'{x:7.1f}' for x in val(t)), ' →', '・'.join(hit) or 'どちらでもない')
    total('載っているチップ', score, takes)


def show_fill(d):
    fill, ctrl = {}, {}
    for how in ('pitch', 'level'):
        (fc, ft), (nc, nt) = load(d, f'fill-{how}'), load(d, f'none-{how}')
        for g, (*_, look) in GROUPS.items():
            if (how == 'pitch') != (g in PITCH):
                continue
            n = AFTER if g == 'E0h' else g
            plain = {c: t.look(n, look) for c, t in nc.items()}
            cands = {**{c: t.look(n, look) for c, t in fc.items()}, '塗らない': plain['YM2151-LLE']}
            compare(n, look, cands, [(t.name, t.look(n, look)) for t in ft], fill)
            for t in nt:
                control(n, look, t.name, t.look(n, look), plain.values(), ctrl)
    core, takes = load(d, 'bits')
    for g, (*_, look) in BITS.items():
        plain = {c: t.look(f'{g} 塗らない', look) for c, t in core.items()}
        cands = {**{c: t.look(f'{g} 塗る', look) for c, t in core.items()}, '塗らない': plain['YM2151-LLE']}
        compare(g, look, cands, [(t.name, t.look(f'{g} 塗る', look)) for t in takes], fill)
        for t in takes:
            control(g, look, t.name, t.look(f'{g} 塗らない', look), plain.values(), ctrl)
    print()
    total('塗った音が合う見込み（区間 × 回）', fill, takes)
    total('塗らない音（対照）が 2 つのコアと合うか', ctrl, takes)


def show_range(d):
    score, how = {}, ('pitch',)
    for part, regs in (('range', ('KC', 'MUL')), ('bits', ('MUL',))):
        core, takes = load(d, part)
        for reg in regs:
            seg = [n for n in build(part).seg if n.startswith(reg + ' ch')]
            print(f'[{reg} {len(seg)} 個{"（C2）" if part == "bits" else ""}]')
            for c in (*core.values(), *takes):
                v = [c.look(n, how) for n in seg]
                line = f'{min(p[0] for p in v):.1f}〜{max(p[0] for p in v):.1f} Hz'
                if c not in takes:
                    print(f'    {c.name:10s} {line}')
                    continue
                hit = {n: sum(same(how, p, k.look(q, how)) for p, q in zip(v, seg)) for n, k in core.items()}
                for n, k in hit.items():
                    score[n] = score.get(n, 0) + k
                print(f'    録音 {c.name:5s} {line}  合う数 ' + '、'.join(f'{n} {k}' for n, k in hit.items()))
    print()
    total('塗られた範囲（スロットかチャンネル × 回）', score, takes)


def between_ms(e):
    """1ms ごとの音量の列が、大きい音（−3 dB まで）と小さい音（+6 dB まで）の間を通る時間。小さい音は録音の雑音に近く、落ち着いた
    後にも数 dB 外れる点が出るので、着いた後の点は見ない"""
    a, b = e[:5].mean(), e[-40:].mean()
    loud, quiet = e > max(a, b) - 3, e < min(a, b) + 6
    before, after = (loud, quiet) if a > b else (quiet, loud)
    i = int(np.flatnonzero(after & (np.arange(len(e)) >= 5))[0])
    return i - int(np.flatnonzero(before[:i])[-1]) - 1


def show_ramp(d):
    print('[速さ] 1/8 段あたりの標本数。見込みは (00h の値 + 1)')
    for n in SPEEDS:
        core, takes = load(d, f'v{n:02X}')
        for seg in (f'{HI}→{LO}', f'{LO}→{HI}'):
            row = []
            for c in (*core.values(), *takes):
                e, t = band(c.cut(seg, -.005, 0), c.fs, 3520, .001 if n < 16 else .004)
                e = e - c.ref
                i = np.flatnonzero((e < -5) & (e > -38))
                p = np.polyfit(t[i], e[i], 1)
                off = np.abs(np.polyval(p, t[i]) - e[i]).max()
                row.append(f'{c.name} {EIGHTH_DB * FS_CHIP / abs(p[0]):.2f}（外れ {off:.1f} dB）')
            print(f'    {n:02X}h {seg}  見込み {n + 1}：' + '、'.join(row))
    core, takes = load(d, 'direct')
    print('[b7=0] 変わる前と後の音量と、その間を通る時間（1ms の窓の数）')
    for seg in [n for n in build('direct').seg if n != MARKED]:
        row = []
        for c in (*core.values(), *takes):
            e = band(c.cut(seg, -.01, -.02), c.fs, 3520, .001)[0] - c.ref
            row.append(f'{c.name} {e[:5].mean():.1f}→{e[-40:].mean():.1f} dB {between_ms(e)} ms')
        print(f'    {seg}：' + '、'.join(row))
    core, takes = load(d, 'stop')
    print('[止まる位置] 直に 16 と書いた音量との差（dB。6 回の平均 ± 標準偏差）')
    for c in (*core.values(), *takes):
        v = {q: np.array([tone(c.cut(f'{q} {k}', .01), c.fs)[1] for k in range(6)])
             for q in ('直に15', '直に16', '直に17', '80→16', '10→16')}
        diff = {q: x - v['直に16'] for q, x in v.items() if q != '直に16'}
        print(f'    {c.name:6s}', '、'.join(f'{q} {x.mean():+.3f}±{x.std(ddof=1):.3f}' for q, x in diff.items()))
    core, takes = load(d, 'midway')
    at = (-6, 6, 14, 30, 62, 122, 222, 322)
    print('[途中の書き直し] 書き直した時刻から数えた音量（dB）：' + ' '.join(f'{p:+d}ms' for p in at))
    for seg in [n[2:] for n in build('midway').seg if n.startswith('後')]:
        for c in (*core.values(), *takes):
            a, b = c.seg[f'前 {seg}'][0], c.seg[f'後 {seg}']
            e, t = band(c.x[int(a * c.fs):int(b[1] * c.fs)].sum(1) / 2, c.fs, 3520, .004)
            now = (t - (b[0] - a)) * 1000
            print(f'    {seg} {c.name:6s}', ' '.join(f'{e[np.abs(now - p).argmin()] - c.ref:6.1f}' for p in at))


def cmd_show(a):
    d = Path(a.dir)
    show_id(d)
    show_fill(d)
    show_range(d)
    show_ramp(d)


# ---- 測り方の細かさ

FINE = {    # 名前: (組, 基の値の差し替え, 先に書くもの, キーオン, 全ビット 1 の値, 1 つ小さい値, 見方)
    'KC': (0x28, {}, (), 0x40, 0x7F, 0x7E, ('pitch',)), 'KF': (0x30, {}, (), 0x40, 0xFC, 0xF8, ('pitch',)),
    'MUL': (0x40, {}, (), 0x40, 0x7F, 0x7E, ('pitch',)), 'DT1': (0x40, {}, (), 0x40, 0x7F, 0x6F, ('pitch',)),
    'DT2': (0xC0, {0xE0: 0xFF}, (), 0x40, 0xC0, 0x80, ('pitch',)),
    'PMS': (0x38, {}, LFO_PM, 0x40, 0x73, 0x63, ('sweep',)), 'AMS': (0x38, {0xA0: 0x80}, LFO_AM, 0x40, 0x73, 0x72, ('swing',)),
    'AM の許可': (0xA0, {0x38: 3}, LFO_AM, 0x40, 0x80, 0x00, ('swing',)),
    'KS': (*BITS['KS(80h)'][:4], 0xDF, 0x9F, BITS['KS(80h)'][4]),
    'CON': (0x20, {}, (), 0x08, 0xFF, 0xFE, ('harmonics',)), 'FB': (0x20, {}, (), 0x08, 0xFF, 0xF7, ('harmonics',)),
    '00h〜07h': (0x00, {0x60: HI, 0x28: 0x7A}, (), 0x40, 0xFF, 0xFE, GROUPS['00h'][3]),
    'TL': (0x60, {}, ((0x00, 0x10), (0x78, MARK_TL)), 0x40, 0xFF, 0xFE, GROUPS['60h'][3]),
    'AR': (0x80, {}, (), 0x40, 0x1F, 0x1E, GROUPS['60h'][3]),
    'D1R': (0xA0, {0xE0: 0xFF}, (), 0x40, 0x1F, 0x1E, GROUPS['60h'][3]),
    'D2R': (0xC0, {}, (), 0x40, 0x1F, 0x1E, GROUPS['60h'][3]),
    'D1L': (*BITS['D1L(E0h)'][:4], 0xFF, 0xEF, BITS['D1L(E0h)'][4]),
    'RR': (0xE0, {}, (), 0x40, 0x0F, 0x0E, GROUPS['E0h'][3]),
}


def cmd_fine(a):
    s = Seq()
    for n, (g, over, pre, kon, one, less, how) in FINE.items():
        for k, v in enumerate((one, less)):
            s.quiet()
            s.w(*pre)
            s.voice({0x60: MARK_TL, 0x28: 0x3A, **over, g: v})
            s.w((0x60, MARK_TL))
            s.key(kon)
            if n == 'RR':
                s.wait(150)
                s.key(0)
            elif g == 0x00:
                s.wait(60)
                s.w((0x78, 0x80 | LO))
            s.note(f'{n} {k}', 800 if how[0] == 'sweep' else 420)
            s.key(0)
            s.wait(30)
    t = Take.__new__(Take)
    t.x, t.fs, t.seg, t.name = render(Path(a.oppsim).resolve(), 'nuked', 'opp', s).astype(float), FS_CHIP, s.seg, 'nuked'
    t.ref = tone(t.cut(MARKED, .03, -.02), t.fs)[1]
    for n, (*_, how) in FINE.items():
        p, q = t.look(f'{n} 0', how), t.look(f'{n} 1', how)
        print(f'{n}：{"見分けられない" if same(how, p, q) else "見分けられる"}。全ビット 1 は {text(how, p)}、1 つ小さいと {text(how, q)}')


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('model')
    p.add_argument('oppsim')
    p.add_argument('dir')
    p = sub.add_parser('fine')
    p.add_argument('oppsim')
    p = sub.add_parser('show')
    p.add_argument('dir')
    for name in ('take', 'one'):        # one は take が部分ごとに呼ぶ
        p = sub.add_parser(name)
        p.add_argument('dir')
        p.add_argument('--port', required=True)
        p.add_argument('--device', required=True, help='録音の取り込み口（番号か、名前の一部）')
        p.add_argument('--light-slot', type=int, default=0, choices=[0, 1])
        p.add_argument('--module', default='RE1-YM2151')
        p.add_argument('--chip', default='OPP', help='モジュールに載せたチップ')
        p.add_argument('--part', action='append', choices=PARTS)
        p.add_argument('--plugin-dir')
        if name == 'take':
            p.add_argument('--takes', type=int, default=3)
            p.add_argument('--repos', default=str(HERE.parents[2]))
            p.add_argument('--plugin-repo')
            p.add_argument('--allow-stale', action='store_true')
        else:
            p.add_argument('--take', type=int)
            p.add_argument('--recorder')
    a = ap.parse_args()
    globals()['cmd_' + a.cmd](a)


if __name__ == '__main__':
    main()
