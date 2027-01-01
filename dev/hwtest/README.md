# 実チップの試験：対照と測り方

この文書は、実チップ（MSXGCA に挿したカートリッジ、SPFM FM の塔、SPFM Light の台に挿したモジュール）を FMEngineTest と
FitomHwIF のプラグイン（`fitom_hw.dll`）で鳴らし、エミュレータで鳴らした対照と比べる手順を持つ。
読者は、実機の試験をする開発者と AI。決めたことの理由、見つけたこと、経緯は `plan.md` に書く。

## 確度

- **確認済み** — 動かして確かめた
- **未検証** — 作ったが、実機や本物の録音では動かしていない
- **推測** — 根拠を一行添える

この手順を実機と本物の録音で通したのは、MSE 単体の OPLL、`MSE+FM-PAC` の OPLL、`MSE+FS-CA1` と `MSE+AudioWave` の Y8950 の FM 部、
直挿しの `Y8960` の 5 チップ（OPM はミキサーを下げて）、`MSE+MoonSound`（MSXBlaster）の OPL4 の FM 部と AWM（`OPL4AWM`・`OPL4VIBEG`。`OPL4VIBSTEP` は 2 つに分けて）と、SPFM FM の塔
（3000000 bps の版）の OPNA（と `OPNASSGEG`）・OPM（OPM4M）・OPNB と、SPFM Light の台の
`RE1-YM2608`（OPNA）・`RE1-YM3812_3526`（YM3812）・`RE1-Y8950`（Y8950 の FM 部）と、SPFM Light の台の `RE1-YM2151` の
YM2151 と YM2414 の `OPMKEY`・`OPZKEY`・`OPZFREQ`・`OPZFINE` と、RE1-MB00 のマザー（RE1-EXT400 につないだもの）の
`RE1-YM3812_3526`（YM3812）・`RE1-Y8950`（Y8950 の FM 部と ADPCM）・`RE1-YM2413` に載せた YM2423（`OPLLX`）だけ（記録は `plan.md` の
「過去の記録」と「経緯」から辿る）。ほかのカートリッジとチップは、対照の描画と、
録音機の模型（`recsim.py`）で作った WAV での判定までしか確かめていない（**未検証**）。

## 何と何を比べるか

- 実機：FMEngineTest → IHWPlugin → `fitom_hw.dll`（MSXGCA）→ MGA → カートリッジのチップ。リアルタイム再生のライン出力を
  録音する
- 対照：FMEngineTest → IHWPlugin → FitomEmuIF → エンジン。オフライン描画。チップに対応するエンジンを全部使い、
  エンジンどうしの幅を「エミュレータの答えの幅」として持つ

どちらも同じパッチ（`patches/`）を鳴らす。

## 録音に由来するものの扱い

| 由来 | 扱い |
|---|---|
| 直流、ゆっくりした揺れ | 測る前に 10Hz の高域通過を掛ける（対照にも同じものを掛ける） |
| 雑音の床、ハム | 再生の前の空白から測る（ポップに引っ張られないよう中央値で）。音量は雑音の電力を差し引く。S/N の足りない値は「判定できない」にする |
| 前の音の余韻、ハム（音程のある区間） | 音量・定位を、その音の周波数のピークで取る。周波数の違う音やハムは効かない |
| 録音の利得 | 区間ごとの（実機 − 対照）の差の中央値を利得とみなして引く。壊れた区間が 1 つあっても動かない |
| 利得のふらつき、雑音の揺れ、タイミング | 同じ列を 2 回以上録り、回ごとの幅を許容に足す |
| 録音機のクロック | 全区間に共通の音程の比として、区間ごとの外れとは別に出す（チップのクロックのずれと区別できない） |
| リアルタイム再生のタイミングの誤差 | 区間ごとに発音を探し直す |
| 飽和 | 飽和した区間は、音量・定位を「判定できない」にする |
| アナログ段の帯域 | 倍音（h2〜h5）は比べない。音量の許容（±3dB）に含める |

## ファイル

| ファイル | 役割 |
|---|---|
| `patches/*.json` | 試験用のパッチ。FMEngineTest のパッチから `mkpatches.py` で作る（出所は各ファイルの `_comment`）。手で直さない |
| `targets.py` | 試験の名前（ふつうはチップ名）・パッチ・対照のエンジンの対応、クロックの差し替え |
| `mkpatches.py` | `patches/` を作る（`opl4awm.json` を除く） |
| `mkawm.py` | `patches/opl4awm.json`（OPL4 の AWM）を作る。FMEngineTest に AWM のパッチが無いので、FITOM_X の音色表から作る |
| `mksccmirror.py` | `patches/sccmirror.json`（SCC）と `patches/sccexmirror.json`（Y8960 の SCC）を作る。9890h-989Fh が 9880h-988Fh のミラーかを見る試験 |
| `sccmirror.py` | SCC のミラーの試験を、鳴らした WAV から判定する（`compare.py` の代わり。下の「SCC のミラーの試験」） |
| `mkchvol.py` | `patches/opl2chvol.json`（YM3812）と `patches/opl2exchvol.json`（Y8960 の OPL2EX）を作る。9 チャンネルの音量が揃っているかを見る試験 |
| `chvol.py` | チャンネルの音量の試験を、鳴らした WAV から判定する（`compare.py` の代わり。下の「OPL2 のチャンネルの音量の試験」） |
| `mkopz.py` | `patches/opzkey.json`（OPZ）と `patches/opmkey.json`（OPM の対照）を作る。OPZ のキーオンの方式・左右の出力・打ち直しの落ち込みを見る試験。周波数の試験の `patches/opzfreq.json` と `patches/opzfine.json` も作る |
| `opzkey.py` | OPZ の試験を、鳴らした WAV から測り、仮説ごとの見込みと並べる（`compare.py` の代わり。下の「OPZ のキーオン・出力・打ち直しの試験」） |
| `opzfreq.py` | OPZ の周波数の試験を、鳴らした WAV から測り、2 つの見込みと比べる（`compare.py` の代わり。下の「OPZ の周波数の試験」と「OPZ の FINE の項の回り込みの試験」） |
| `mkssgeg.py` | `patches/opnassgeg.json`（OPNA）を作る。SSG-EG の反転して保持するモードと、鳴っている途中の書き換えを見る試験 |
| `ssgeg.py` | OPNA の SSG-EG の試験を、鳴らした WAV から測り、2 つの見込みと比べる（`compare.py` の代わり。下の「OPNA の SSG-EG の試験」） |
| `mkopl4vibeg.py` | `patches/opl4vibeg.json`（OPL4 の AWM）を作る。ビブラートの振れと、D2R・DAMP の速さを見る試験 |
| `opl4vibeg.py` | OPL4 の AWM のビブラートと EG の試験を、鳴らした WAV から測り、候補の見込みと比べる（`compare.py` の代わり。下の「OPL4 の AWM のビブラートと EG の試験」） |
| `opl4vibegsim.py` | 上の判定を確かめる模型。答えを変えた録音を計算で作る |
| `mkopl4vibstep.py` | `patches/opl4vibstep.json`（OPL4 の AWM）を作る。ビブラートの段ごとの値と、LFO のリセットの効き方を見る試験 |
| `opl4vibstep.py` | OPL4 の AWM のビブラートの段の試験を、鳴らした WAV から測り、候補の式と比べる（`compare.py` の代わり。下の「OPL4 の AWM のビブラートの段の試験」） |
| `opl4vibstepsim.py` | 上の判定を確かめる模型。`opl4vibegsim.py` の模型の LFO を差し替えたもの |
| `opzref/` | OPZ の試験の判定を描画で確かめる道具。ymfm を直接回すもの（`opzrender.cpp`）と、YM2414-LLE を回して SO・SH1・SH2 を WAV に解くもの（`lle_render.c`・`lle_decode.py`）、パッチを書き込みの時刻表にするもの（`timeline.py`）。組み方は各ファイルの頭 |
| `opptest.py` | OPP のテストレジスタと TL の動きの試験。見込みの描画、実機で鳴らして録ること、判定までを 1 本で行う（下の「OPP のテストレジスタと TL の動きの試験」）。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `oppref/` | 上の試験の見込みを描く道具。Nuked-OPM と YM2151-LLE に書き込みの列を通すもの（`oppsim.c`）。組み方はファイルの頭 |
| `pgstop.py` | テストレジスタの、位相を 0 に戻し続けるビットの試験。見込みの描画、実機で鳴らして録ること、判定までを 1 本で行う（下の「テストレジスタの位相のビットの試験」）。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `dt2key.py` | DT2 を使う音のキーコードと、速さ 62 のアタックの試験（下の「DT2 のキーコードと、速さ 62 のアタックの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `csmkey.py` | CSM（タイマー A のあふれで自動的にキーオンする）の試験（下の「CSM の試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `opzrel.py` | YM2414 のリリースの速さ 0 と、リバーブの試験（下の「OPZ のリリースとリバーブの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `opzrev.py` | YM2414 のリバーブの、`opzrel.py` で見ない所の試験（下の「OPZ のリバーブの続きの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `tlramp.py` | YM2164・YM2414 の、TL を少しずつ動かす機能の試験（下の「OPP と OPZ の TL の動きの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `rekey.py` | キーを打ち直したときのエンベロープの始まりと、YM2414 だけの機能のビットの試験（下の「打ち直しと、キーオンのビットの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `konmap.py` | 08h のどのビットがどのオペレータを鳴らすかの試験（下の「打ち直しと、キーオンのビットの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `opmq.py`・`opmq2.py`・`opmq3.py`・`opmq4.py` | OPM・OPP・OPZ の、エミュレータどうしで答えが分かれる所をまとめた試験（下の「OPM 系のまとめの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `opnq.py` | 同じものの OPN 系（YM2203・YM2608・YM2612・YM3438・YMF276）（下の「OPN 系のまとめの試験」）。測り方は `opmq.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `opll2.py` | YM2420（OPLL2）が YM2413 と違う所の試験（下の「OPLL2 と OPLL の比べ」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `oplltest.py` | OPLL のテストレジスタ（0Fh）の b0・b1・b3 の細かい働きの試験（下の「OPLL のテストレジスタとビブラートの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `opllbus.py` | OPLL の 0Fh の b3 の間の、EG の速さの試験（下の「OPLL のテストレジスタとビブラートの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `opllvib.py` | OPLL のビブラートと、いちばん低いオクターブの高さの試験（下の「OPLL のテストレジスタとビブラートの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `oplvib.py` | OPL 系のビブラートの試験（下の「OPL 系のビブラートとテストレジスタの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `opllow.py` | OPL 系のいちばん低いオクターブの高さの試験（下の「OPL 系のビブラートとテストレジスタの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `opltest.py` | OPL 系のテストレジスタ（01h）の試験（下の「OPL 系のビブラートとテストレジスタの試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `rhyphase.py` | OPL 系と OPLL のリズムの、ハイハットとシンバルの位相の試験（下の「ハイハットとシンバルの位相の試験」）。鳴らす部分は `pgstop.py` と共通。`take` は実機に送るので、走らせる前に利用者に一声かける |
| `pgref/` | 上の 14 の試験の曲を模型で鳴らす道具。ymfm（`ymfmsim.cpp`）と、OPLL の 2 種だけを Nuked-OPLL か emu2413 で鳴らすもの（`opllsim.c`）。組み方は各ファイルの頭。`opmq.py` と `opnq.py` の曲は、`opmsim.cpp` と `opnsim.cpp` で、ymfm のほかに fmgen・Nuked・YM2414-LLE でも鳴らす。この 2 つは `CMakeLists.txt` で組む |
| `sccprobe.ps1` | MGA に 1 命令ずつ送り、Konami SCC のカートリッジの ROM の頭と SCC の窓（波形の RAM）を読み戻す。カートリッジに読み書きが届いているかを見る。実機に送るので、走らせる前に利用者に一声かける |
| `mkadpcm.py` | `patches/y8950adpcm.json`（Y8950 の ADPCM）を作る。`--image DIR` で、ADPCM の RAM に書く像（正弦波）とカタログを DIR に書く（像はリポジトリに置かない） |
| `adpcmrb.ps1` | MGA に 1 命令ずつ送り、Y8950 の ADPCM の RAM に像の頭を書いて読み戻す（`-Mode` で書き方を選ぶ。`MSE+FS-CA1`・`MSE+AudioWave` の構成で、スロットは `-Slot`）。`-Ramp` で像の代わりに 00 01 02 … を書く。`-ReadReg08` で、`$08` をその値にしてもう一度読み戻し、`$08` = 00 の読み戻しと頭の 128 バイトを並べる（02 で 64Kbit DRAM の番地の数え方を見る）。実機に送るので、走らせる前に利用者に一声かける |
| `control.py` | 対照を描画して測り、`control/` に書く |
| `control/<エンジン>_<チップ>.csv` | 対照の測定値（区間ごと） |
| `control/<エンジン>_<チップ>.env.json` | 対照の 10ms 枠の包絡。録音の位置合わせに使う |
| `control/binaries.txt` | 対照に使った実行物のコミットとハッシュ |
| `control_wav/` | 聞き比べ用の WAV（git 非追跡。`listen.py` が作る） |
| `notes.py` | WAV を区間ごとに測る。測る値の定義は先頭の説明 |
| `compare.py` | 実機の測定値（1 回以上）を対照の幅と比べ、外れに `*`、判定できないものに `?` を付ける。判定の手順は先頭の説明 |
| `recorder.py` | 録音機の無音を録った WAV から、雑音の床・ハムの線・直流・L/R の相関を出す |
| `mkhw.py` | 実機で鳴らすプロファイルとテストスイートを作る（走らせない）。写す実行物の素性を `binaries.txt` に書き、古い実行物があれば止まる |
| `plugreset.py` | 作業用のディレクトリの `fitom_hw.dll` でプロファイルを開き、`HWPlugin_Reset` でチップをリセットするだけ（RE1 のマザーの録音の前に使う）。実機に送るので、走らせる前に利用者に一声かける |
| `listen.py` | 録音と対照を耳で聞き比べる WAV を作る（`control_wav/` に書く。git 非追跡） |
| `bands.py` | 録音と対照の、1/3 オクターブ帯域ごとの大きさの表を出す（高域を見る。判定ではない） |
| `recsim.py` | 録音機の模型（直流、ハム、白色雑音、利得のふらつき、クロックのずれ、帯域、L/R の漏れ、ポップ） |
| `checkalign.py` | 位置合わせの精度を、簡単な模型（利得・雑音・ずれだけ）で確かめる |
| `checkjudge.py` | 判定を、録音機の模型で端から端まで確かめる（正常で印が出ないこと、壊した区間に印が出ること） |

Python は numpy の入った 3.x で走らせる（scipy は要らない）。

## カートリッジとパッチ

MGA は音声出力を持たず、±12V を出さず、スロットに正確な 3.579545MHz を出せない（利用者の情報）。そのため、
Y8960 以外は、MSX SOUND ENHANCER（MSE）のパススルースロットに挿して鳴らす。
MSE には外部電源をつなぎ、クロックは自前を選ぶ。録音は MSE の出力から取る。Y8960 は MGA に直接挿せる
（MGA の電源で足りれば。足りなければ MSE 経由の定義で鳴らす）。Y8960 は音をスロットに戻さないので、どちらの構成でも
録音は Y8960 の出力から取る。MoonSound（互換の MSXBlaster も）は +12V を使うので、12V の無い MGA には直接挿せない。
`MSE+MoonSound` で鳴らし、録音は MoonSound のライン出力から取る（MSE の出力はモノラルになる）。

| カートリッジ（`--cartridge`） | チップ（`--chip`） | パッチ | 対照のエンジン |
|---|---|---|---|
| `MSE+FM-PAC` | OPLL | `opll.json` | DSAemuEngine、YMFMEngine、NukedEngineApi |
| `MSE+FS-CA1` | Y8950 | `y8950.json` | DSAemuEngine、YMFMEngine |
| `MSE+AudioWave`（下の注） | Y8950 | `y8950.json` | DSAemuEngine、YMFMEngine |
| `MSE+FS-CA1`、`MSE+AudioWave` | Y8950（ADPCM。`--test Y8950ADPCM`。下の注） | `y8950adpcm.json` | DSAemuEngine、YMFMEngine |
| `MSE+SFG-01`、`MSE+SFG-05` | OPM | `opm.json` | YMFMEngine、NukedEngineApi、FmGenEngine |
| `MSE+Makoto` | OPNA | `opna.json`（8000000 Hz） | YMFMEngine、FmGenEngine |
| `MSE+MoonSound` | OPL4（FM 部。`--test OPL4`） | `opl4.json` | YMFMEngine |
| 同上 | OPL4（AWM。`--test OPL4AWM`） | `opl4awm.json` | YMFMEngine |
| 同上 | OPL4（AWM のビブラートと EG。`--test OPL4VIBEG`） | `opl4vibeg.json` | YMFMEngine |
| 同上 | OPL4（AWM のビブラートの段。`--test OPL4VIBSTEP`） | `opl4vibstep.json` | YMFMEngine |
| `MSE+SCC` | SCC（`--test SCC`） | `scc.json` | DSAemuEngine |
| 同上 | SCC（ミラーの試験。`--test SCCMIRROR`。下の「SCC のミラーの試験」） | `sccmirror.json` | DSAemuEngine |
| `MSE+SCC+` | SCCP | `sccp.json` | DSAemuEngine |
| `Y8960`、`MSE+Y8960` | OPLLEX | `opllex.json` | DSAemuEngine、Y8960emuEngine |
| 同上 | OPL2EX（`--test OPL2EX`） | `opl2ex.json` | DSAemuEngine、Y8960emuEngine |
| 同上 | OPL2EX（チャンネルの音量の試験。`--test OPL2EXCHVOL`。下の「OPL2 のチャンネルの音量の試験」） | `opl2exchvol.json` | DSAemuEngine |
| 同上 | SSGEX | `ssgex.json`（1789772 Hz） | DSAemuEngine |
| 同上 | SCCEX（`--test SCCEX`） | `sccex.json` | DSAemuEngine |
| 同上 | SCCEX（ミラーの試験。`--test SCCEXMIRROR`） | `sccexmirror.json` | DSAemuEngine |
| 同上 | OPM | `opm.json` | YMFMEngine、NukedEngineApi、FmGenEngine |
| `MSE`（`--chip MSE/OPLL`） | OPLL | `opll.json` | DSAemuEngine、YMFMEngine、NukedEngineApi |

MSE の PSG（`MSE/SSG`）のパッチは無い。

AudioWave は FS-CA1 の互換機（利用者の情報）。MGA に直接挿すと、初期化は通るが音が出ないので、
`MSE+AudioWave` で鳴らす。録音は AudioWave のライン出力から取る（MSE の OPLL と SSG はそこに出ない。利用者の情報）。
この取り口では音が R にだけ入り、Y8950 はモノラルなので、`compare.py` の定位（`pan`）の印は読まない。
I/O を開く手順（FS-CA1 と同じ、メモリの 7FFFh に 01h）と挿入の検出（`SCHK`）は実機で通った。クロック（自前の
3.579545MHz）は、MSE の自前のクロックと同じ値なので、どちらで動いているかは録音で分けられない（**未検証**）。
先頭の空きは FS-CA1 と同じ 3000ms にしてある（電源を入れた後に音が絞られる間が AudioWave にもあるかは確かめていない）。

Y8950 は FM 部（`Y8950`）と ADPCM（`Y8950ADPCM`）の 2 つの試験を持つので、`mkhw.py` で `--test` を書いて選ぶ（書かないと止まる）。
ADPCM の試験は、プラグインが `HWPlugin_Init` で ADPCM の RAM に書く像が要る。`py mkadpcm.py --image <DIR>` で像とカタログを
リポジトリの外に作り、`mkhw.py` に `--pcm-catalog <DIR>/y8950adpcm_catalog.json` を付ける（`control.py`・`listen.py` の
`--pcm-catalog` にも同じものを渡す）。`MSE+AudioWave` では、再生した音程が注記より 15〜45% 高く化けた（`plan.md` の未決事項
「Y8950 の ADPCM の像が再生で化ける」）。`control/` に ADPCM の対照はまだ無い（`control.py --out` で描いたものを `compare.py --control` で使った）。

SPFM FM の塔（`--interface SPFM_TOWER`）は、カートリッジの代わりにチップを選ぶ。録音は塔の LINE OUT から取る。

| チップ（`--chip`） | 試験の名前 | パッチ | 対照のエンジン |
|---|---|---|---|
| OPNA | `OPNA` | `opna.json`（8000000 Hz） | YMFMEngine、FmGenEngine |
| OPNA（SSG-EG の試験。`--test OPNASSGEG`。下の「OPNA の SSG-EG の試験」） | `OPNASSGEG` | `opnassgeg.json`（8000000 Hz） | YMFMEngine |
| OPM | `OPM4M` | `opm4m.json`（4000000 Hz） | YMFMEngine、NukedEngineApi、FmGenEngine |
| OPNB | `OPNB` | `opnb.json`（FM 4 音と SSG 3 音。ADPCM は鳴らさない） | YMFMEngine、FmGenEngine |

SPFM Light の台（`--interface SPFM_LIGHT`）は、スロットに挿したモジュールを `--module` で書く（`rebirth_modules.json` の
name）。録音は台の音声出力から取る（利用者の情報。端子を間違えると、録音の頭から 50・60Hz 系の大きな雑音だけが入る）。
台の出力には音量のつまみがあり、飽和しない位置に合わせてから録る。実機で通したのは `RE1-YM2608`（OPNA）と `RE1-YM3812_3526`（YM3812）と
`RE1-Y8950`（Y8950 の FM 部）と、
`RE1-YM2151` の YM2151 と YM2414 の `OPMKEY`・`OPZKEY`・`OPZFREQ`・`OPZFINE` だけ。
`RE1-Y8950` の ADPCM は鳴らなかった（`plan.md` の未決事項）。ほかのモジュールは未検証。音が出ないときは、モジュールに
オシレータが載っているかも見る（OPNA のモジュールに載っていなかったことがある）。
台は開くたびにリセットのコマンドを送る（`SPFMLight::initSequence`）ので、チップは毎回リセットの後の状態から鳴る。
逆に、FMEngineTest が終わってもチップは止まらず、最後の状態のまま鳴り続ける（MGA のように電源を切らない）。`y8950.json` の HH は
鍵を離しても止まらない（音色の RR が 0）ので、次の回の録音の頭に入り、`notes.py` が雑音の床を取り違える。回ごとに、録音を始める前に
台を一度開いてリセットする。`mkhw.py` は台のとき、作業用のディレクトリに lead だけを鳴らすスイート `suite_reset_<名前>.json` を作る
（像の転送をしないよう `pcm_catalog` を外したプロファイルで開く）。`FMEngineTest.exe suite_reset_SPFM_LIGHT_Y8950.json` のように走らせる。
作業用のディレクトリの `chip_waits.json` の写しで待ちを変えるときは、範囲を重ねない。重ねると読み込みが断り、`HWPlugin_Init` が
−4 で止まる。既にある範囲を分けて書く（例：00h〜1Ah を 00h〜0Eh・0Fh・10h〜1Ah に）。
台が開けないとき（`HWPlugin_Init` が -2）は、速さと初期化の応答を疑う。手元の SPFM FM の塔は、仕様書に無い 3000000 bps の版で、
初期化に仕様書に無い "T2" を返した（プラグインは塔を、SCCI と同じく 3000000・1500000・625000 bps の順に試して開く）。台の応答は "LT"、速さは 1500000 bps だけを試している。

| モジュール（`--module`） | 載せたチップ（`--chip`） | `--module-clock` | 試験の名前 | 対照のエンジン |
|---|---|---|---|---|
| `RE1-YM2203` | OPN | | `OPN_8M` | YMFMEngine、FmGenEngine |
| 同上（オシレータを 4MHz に替えたとき） | OPN | 4000000 | `OPN_4M` | 同上 |
| `RE1-YM2608` | OPNA | | `OPNA` | YMFMEngine、FmGenEngine |
| `RE1-YM2612/3438` | OPN2（YM3438 は `--chip OPN2C`） | | `OPN2_8M` | YMFMEngine、NukedEngineApi、FmGenEngine |
| `RE1-YMF288M+` | OPN3（YMF288） | | `OPNA` | YMFMEngine、FmGenEngine |
| 同上 | `--chip OPN2L`（YMF276） | | `OPN2_8M` | YMFMEngine、NukedEngineApi、FmGenEngine |
| `RE1-YM2413` | OPLL（YM2413） | | `OPLL` | DSAemuEngine、YMFMEngine、NukedEngineApi |
| 同上（YM2423 に差し替えたもの） | OPLLX（`--chip OPLLX`） | | `OPLLX` | NukedEngineApi |
| `RE1-YM3812_3526` | OPL2（`--test OPL2`） | | `OPL2` | DSAemuEngine、YMFMEngine、NukedEngineApi |
| 同上 | OPL2（チャンネルの音量の試験。`--test OPL2CHVOL`） | | `OPL2CHVOL` | DSAemuEngine |
| `RE1-Y8950` | Y8950（FM 部。`--test Y8950`） | | `Y8950` | DSAemuEngine、YMFMEngine |
| 同上 | Y8950（ADPCM。`--test Y8950ADPCM`。`--pcm-catalog` が要る） | | `Y8950ADPCM` | DSAemuEngine、YMFMEngine |
| `RE1-YMF262-M` | OPL3 | | `OPL3` | YMFMEngine、NukedEngineApi |
| `RE1-89XX` | PSG（AY-3-8910。YMZ294 は `--chip SSG`） | | `PSG` | EPSGemuEngine |
| `RE1-YM2151` | OPM（OPZ の試験の対照。`--test OPMKEY`。下の「OPZ のキーオン・出力・打ち直しの試験」） | | `OPMKEY` | YMFMEngine |
| 同上（YM2414 に差し替えたもの） | OPZ（`--chip OPZ --test OPZKEY`） | | `OPZKEY` | YMFMEngine |
| 同上（YM2414 に差し替えたもの） | OPZ（周波数の試験。`--chip OPZ --test OPZFREQ`） | | `OPZFREQ` | YMFMEngine |
| 同上（YM2414 に差し替えたもの） | OPZ（FINE の項の回り込みの試験。`--chip OPZ --test OPZFINE`） | | `OPZFINE` | YMFMEngine |
| 同上（YM2164 に差し替えたもの） | OPP（`mkhw.py` は使わない。下の「OPP のテストレジスタと TL の動きの試験」） | | | |

RE1-MB00GS のマザー（`--interface RE1`）は、SPFM Light と同じモジュールの定義（上の表）で鳴らす。ポートの代わりに、マザーの
FT245R の EEPROM のデスクリプションを `--description` で書く（プロファイルの `description`）。スロットは `--re1-slot`（0〜15。
RE1-EXT400 の CN3 が 0、CN4 が 1）。プラグインは Windows では FTDI の D2XX でマザーを開くので、マザーには FTDI の標準の
ドライバを付けたまま使う。ほかのプログラムが開いていると開けない。マザーは開いてもチップをリセットしない（SPFM Light の台と
違う）。FMEngineTest は `HWPlugin_Reset` を呼ばないので、録音の前に毎回 `py plugreset.py <作業用のディレクトリ> hw_RE1_<チップ>.json`
を走らせる（/IC はバスに共通なので、マザーにつないだどのモジュールのチップもリセットされる）。`mkhw.py` はこの行を最後に出す。
実機で通したのは `RE1-YM3812_3526`（`OPL2`）と `RE1-Y8950`（`Y8950` と `Y8950ADPCM`）と、`RE1-YM2413` に載せた YM2423（`OPLLX`）だけ。`Y8950ADPCM` は、像の書き込みを
含めて `HWPlugin_Init` が 4 秒弱かかる（8192 バイトの像。録音の長さに足す）。`RE1-YM3812_3526` の録音は、全区間で R が L より
約 3.6dB 大きく、`compare.py` の定位の印が全区間に出る（モノラルのチップなので、出力の側の差とみている。推測）。
鳴らないときは、まずマザーの電源のスイッチと、ここの手順のパッチ（`patches/`）で鳴るかを見る。即席に書いた音色で判定しない
（OPL 系は EG-TYP が 0 だと持続せず、SL が 0 ならキーオンの直後に消える）。

```
py mkhw.py <作業用のディレクトリ> --interface RE1 --description "<デスクリプション>" --module RE1-YM3812_3526 --re1-slot 0 --test OPL2
```

- `--module-clock` は、モジュールのオシレータが定義の `clock` と違うときに書く。そのクロックのパッチと対照が無ければ
  `mkhw.py` が止まる（3.579545MHz の OPN の試験は無い）
- 対照のエンジンが名前を持たないチップ（OPN3、OPN2L、OPN2C、`RE1-89XX` の SSG・EPSG）は、レジスタが互換のチップのパッチで
  鳴らす（`targets.py` の `HW_PATCH_CHIP`）。FMEngineTest は、プラグインの経路ではパッチのチップ名を Open の表の鍵と表示に
  しか使わない（確認済み：FMEngineTest の `src/main.cpp` の `HWPluginTarget` を読んだ）。`opna.json` は ADPCM のレジスタも
  分周のレジスタ（2Dh〜2Fh）も書かない（確認済み：パッチの書き込みを全部数えた）ので、どちらも無い YMF288 にも使う
- OPN2L（YMF276）と OPN2C（YM3438）の対照は、YM2612 のエンジンのもの。YM2612 とは DAC の作りが違う（私の記憶。資料は
  読んでいない）。エンジンがその違いを持つかも読んでいないので、音量の印が出たら、まずここを疑う
- `OPN_8M`・`OPN_4M` のパッチは、初期化の頭で 2Dh を書いて分周を FM 1/6・SSG 1/4 に固定し、SSG の 3 音の注記を
  「クロック / (32 × TP)」で書き直してある（元のパッチの注記はその半分。`targets.py` の `OPN_FIX`）。`OPNA` のパッチは 2Dh を
  書かないので、YM2608・YMF288 はリセットの後の分周のまま鳴る
- `OPN_8M`・`OPN_4M`・`OPN2_8M` のパッチは、FM の音の RR を 15 にしてある（`targets.py` の `FAST_RELEASE`）。OPN 系の元の
  パッチは RR が 1 で、キーオフの後も音がほとんど下がらず、次の区間に重なる。`OPNA`・`OPNB` のパッチは元のまま（重なる）
- YMF288 は、SSG を FM・リズムとデジタルで混ぜて出す。資料（`YMF288.pdf` の 5-2-2）では、SSG の 1 チャンネル（レベル 15）は
  FM の 1 スロット（TL = 0）の 0.25 倍。OPNA（SSG は別のアナログ出力）とは、SSG と FM の大きさの比が違ってよい
- OPL3 のスネア（SD）とハイハット（HH）は、対照では右に振り切っている（確認済み：対照の `pan_head`。推測：SD と HH は、
  パッチが右に振った CH7 のオペレータを使う）。模型で、
  別の区間の左右を入れ替えた回に SD の定位の印が 1 つ出た（原因は未確認）。SD の定位の印だけでは、実機の不具合と言えない
- `OPL2`（YM3812）の録音は、`plan.md` の未決事項「OPL2EX の打楽器が対照より低い理由」の決め手に
  なる。`opl2.json` と `opl2ex.json` は、チップ名のほかは同じ（確認済み：中身を比べた）。YM3812 の録音を、`OPL2` の対照の
  ほかに OPL2EX の対照でも測り（`notes.py patches/opl2ex.json <録音> --ref control/DSAemuEngine_OPL2EX.env.json`、
  `compare.py OPL2EX <CSV> --all`）、打楽器の 5 音の `rel` を、Y8960 の録音（2026-11-09）の値と並べる（確認済み：エンジンの
  WAV でこの手順が通る）
- SN76489 は鳴らせない（モジュールの定義と書き込みの手順が無い）
- `OPLLX`（YM2423）のパッチ `opllx.json` は `opll.json` のチップ名を替えたもので、書き込みは同じ。YM2423 は制御が YM2413 と同じで、
  内蔵の音色の ROM が違う（利用者の情報）。対照は Nuked-OPLL の YM2423 の ROM の表で描く。DSAemuEngine は OPLLX を YM2413 の ROM で
  鳴らすので外した（描いた対照が `OPLL` と全区間で同じだった）。Nuked の表が実チップと合っているかは、この試験の範囲の外
  （`compare.py` は音色を比べない）。`control/` に `OPLLX` の対照はまだ無い（`control.py --only OPLLX --out` で描いたものを
  `compare.py --control` で使った。`control/` に足すには、`control/binaries.txt` と同じ実行物のマシンで `--only OPLLX` を回す）

試験の名前は、`notes.py` に渡すパッチ、`compare.py`・`listen.py`・`recorder.py`・`bands.py` の引数、対照のファイル名
（`control/<エンジン>_<試験の名前>.csv`）に使う。ふつうはチップ名と同じで、違うのは塔の OPM（`OPM4M`）、OPL4 の AWM
（`OPL4AWM`）、RE:Birth のモジュールの OPN と OPN2（`OPN_8M`・`OPN_4M`・`OPN2_8M`。クロックを名前に持つ）。塔の OPM は SFG と Y8960 の OPM（3579545 Hz）とクロックが違うので、パッチと対照を分けている。
`opm4m.json` は `opm.json` と書き込みが同じで、クロックと注記の周波数だけが違う（音程は 4000000 / 3579545 倍の 292〜585Hz）。
OPL4 は FM 部と AWM の 3 つの試験が同じチップとクロックなので、`mkhw.py` で `--test` を書いて選ぶ（書かないと止まる）。

`opl4awm.json` は、内蔵の波形 ROM の 6 音色（オルガン、フルート、リコーダー、クラリネット、矩形波、クワイア）を 1 音ずつ
鳴らす。波形番号と音程・音量の校正値は FITOM_X の音色表、レジスタの値の式と書き込みの並びは FITOM_X の AWM の運転手と同じ。
初期化で NEW2（FM 部の 105h）を立てる。波形番号を書いた直後に、待たずに音量・定位・音程・キーオンを書く（FITOM_X と同じ）。
実チップは波形番号を書くと音色のヘッダを読む（約 300µs。データシートの値として openMSX の注記にある。データシートは読んで
いない）ので、AWM が鳴らなければ、まずこの間の書き込みを疑う。

Y8960 のパッチは、元のチップ（OPLL・OPL2・SSG・SCC）のパッチのチップ名を替えたもので、書き込みは同じ。Y8960 が足した
レジスタ（音色バンク・定位・音量）は書かず、リセットの値（元のチップの音色、中央の定位、最大の音量）のまま鳴らす。
`MSE+Y8960` で Y8960 のチップを選ぶときは、`--chip Y8960/OPLLEX` のように名前で書いてもよい（種類が 1 つしかないので
`--chip OPLLEX` でも選べる）。Y8960 は書き込んだ版（Config と BIOS）で振る舞いが変わる（`../../../openMSX_Y8960` の
`doc/fork/y8960/hardware-notes.md` の冒頭の表）ので、録った結果を `plan.md` に書くときは版を添える。

MSXBlaster（MoonSound の互換機）は、I/O の番地が MoonSound と同じ（利用者の情報）なので、`MSE+MoonSound` の定義で鳴らす。

## 対照を作り直す

`control/` の値は、`control/binaries.txt` の版で作ったもの。エンジンや FMEngineTest を更新したとき、
パッチや `notes.py` の測り方を変えたときに作り直す。このリポジトリを Release で組み、FitomEmuIF・各エンジンの
リポジトリを、このリポジトリの隣に置いて Release で組んでおく。

```
py mkpatches.py                           # パッチを作り直すときだけ（src/patches/ から作る）
py mkawm.py ../../../FITOM_X              # AWM のパッチを作り直すときだけ
py control.py <作業用のディレクトリ> --pcm-catalog <PCM のカタログ>   # WAV は作業用のディレクトリに残る（リポジトリの外に置く）
py checkalign.py <同じディレクトリ>        # 位置合わせの精度
py checkjudge.py <同じディレクトリ>        # 判定。最後の「NG の数」が 2 であること（OPL2EX と OPL2 の「1 回だけ」。結果の読み方）
```

試験を足したときは、`control.py`・`checkalign.py`・`checkjudge.py` に `--only <試験の名前> ...` を付けると、その試験だけを
描いて確かめる（ほかの対照は描き直さない。今の実行物のハッシュが `control/binaries.txt` のものと違えば止まる。コミットの違いでは
止まらない）。
上の「NG の数が 2」は、`control/` に対照のある 20 の試験を `--only` に並べて回した値（**確認済み**。2026-12-30、201 項目）。

`--pcm-catalog` には、FITOM の `pcm_image_catalog.json` の形のカタログを渡す。OPL4 の AWM の対照は、カタログのキー
`OPL4AWM` の像（内蔵の波形 ROM、YRW801）で描く。像はリポジトリに置かず、`control/binaries.txt` に sha256 の頭 16 桁だけを書く。
同じ ROM か確かめるときは、その値と比べる。

同じ版の実行物なら、描き直しても 1 バイトも変わらない（**確認済み**。2027-01-01、20 の試験を 2 回ずつ）。

## 実機で鳴らす

MGA とカートリッジのあるマシンで行う。**走らせる前に利用者に一声かける。**

1. FitomHwIF を、このリポジトリの隣で Release で組む（`fitom_hw.dll` と隣の `msxgca_cartridges.json`、`ftdi1.dll`、
   `libusb-1.0.dll`）。このリポジトリも Release で組む。FitomHwIF を別の場所に置いたときは、`mkhw.py` に `--plugin-repo` で渡す
2. 録音の経路を決める。録音機の自動の音量調整、雑音の抑制、OS の音の「拡張」は切る（推測：どれも区間ごとに音量を
   変えるので、相対の音量の比較を壊す）。48000 Hz、16bit、ステレオで録る（44100 Hz でも測れる）。
   録音の道具：`openMSX_Y8960` の `doc/fork/y8960/level/tones-mga.ps1` の `-RecordOnly <秒>`（MGA に触れずに
   録音だけをする。実機の録音で使っている）
3. 録音機の無音を測る。つないで、何も鳴らさずに 10 秒録る。MSE の電源は、MGA が `SPON` を送るまで入らない
   （外部電源をつないでいても、外部電源のリレーはスロット電源で駆動される）ので、この録音は MSE の出力を見ていない。
   録音機とケーブルだけの床になる

   ```
   py recorder.py silence.wav --chip OPLL
   ```

   いちばん大きい区間を −6dBFS 前後に合わせたときに、いちばん小さい区間が雑音の床から 16dB 以上上に来るかを見る
   （届かない区間は「判定できない」になる）。ハムの線が強ければ、配線を見直す
4. 録る大きさを合わせる。1 回鳴らして、いちばん大きい音が −6dBFS 前後で、飽和しないように録音の利得を決める。
   以後、利得を変えない
5. プロファイルとスイートを作る。`--port` は必須（省くと MGA を探して電源を入れにいく）

   ```
   py mkhw.py <作業用のディレクトリ> --port COMn --cartridge MSE+FM-PAC
   ```

   SPFM FM の塔は `--interface SPFM_TOWER --chip OPNA` で作る（`--chip` は OPNA・OPM・OPNB のどれか 1 つ。`--cartridge` は
   書かない。チップとクロックは塔で決まっている）。塔の録音は、塔の LINE OUT から取る。
   塔のポートを開いている間、録音に 1kHz とその倍音が -83dBFS 前後で出る（USB の雑音とみている）ので、試験の音程に 1kHz の
   倍数を使わない

   SPFM Light の台は `--interface SPFM_LIGHT --module <モジュール>` で作る（上の表。スロットは `--light-slot`、既定は 0）

   ```
   py mkhw.py <作業用のディレクトリ> --port COMn --interface SPFM_LIGHT --module RE1-YM2203
   ```

   鳴らすパッチは、チップ名と装置のクロックが合う試験を `targets.py` から選ぶ。最後に出る「測る試験の名前」を、手順 7 の
   `notes.py` のパッチと `compare.py` の引数に使う（塔の OPM は `OPM4M` で、パッチは `patches/opm4m.json`）

   作業用のディレクトリの `binaries.txt` に、写した実行物の素性（元のリポジトリと HEAD、入力に未コミットの変更があるか、
   sha256 の頭 16 桁、更新日時）と、録音の道具（`tones-mga.ps1`）の素性が入る。録った結果を `plan.md` に書くときは、この
   行を添える。`fitom_hw.dll` か `FMEngineTest.exe` が組むときの入力より古い、または DLL の隣の `msxgca_cartridges.json`・
   `chip_waits.json` がリポジトリのものと違うと止まるので、そのリポジトリを Release で組み直す。組み直しても止まるときは、
   `mkhw.py` の `INPUTS` に、その実行物を組み直させないファイルが入っている（`--allow-stale` で通して `INPUTS` を直す）

   鳴らすチップは 1 回に 1 つ（`notes.py` が 1 つのパッチの区間を測るため）。省くと MSE のものを除いたチップ
   （`MSE+FM-PAC` なら `FM-PAC/OPLL`）で、それが 2 つ以上あると止まる（`Y8960` は 5 つ）。そのときは `--chip` で選ぶ。
   MSE の OPLL を鳴らすときは `--chip MSE/OPLL`。
   カートリッジのクロックとパッチのクロックが違うと止まる（FMEngineTest がそのチップを飛ばすため）

   `FM-PAC/OPLL` は、電源を入れてから約 1.5 秒は書き込みが効かない（`docs/profile-reference.md`）。`FS-CA1/Y8950` は、電源を
   入れてから約 2.2 秒、音が出口で約 49dB 絞られる。Y8960 は、電源を入れた直後は書き込みが届かない（Flash から SRAM へ BIOS を
   写している間とみている）。プラグインは FM-PAC と FS-CA1 では待たないので、これらのチップ（Y8960 は MSE のものを
   除く全部）では、作業用のディレクトリに、先頭の空き（lead）を 3000ms に延ばしたパッチを書く（`--lead-ms` で変える）。
   Y8960 の `init`（9000h に 3Fh。SCC の窓を出す）は lead では守れないので、プリセットの `power_on_wait_ms`（1000）で、`SPON` と
   `SRST` の間と、`SRST` と `init` の間にプラグインが待つ（`SPON` の直後の `SRST` は効かない）。`SCCEX` だけが鳴らなければ、まず作業用のディレクトリの `msxgca_cartridges.json` のこの値を見る。
   OPM はミキサーの値（リセットで最大）のままだと録音が飽和する（直挿し、録音機の利得を変えない条件で）。作業用のディレクトリの
   定義の `init` に 7FFDh = 20h を足して下げる。手順 7 の `notes.py` には
   元のパッチ（`patches/opll.json`）を渡してよい。位置合わせは対照の包絡との相互相関で決まり、lead の長さの違いを吸収する
   （確認済み：lead が 200ms のパッチで、録音側の頭の空きが 3 秒の録音 1 回を測り、位置が合った）
6. 録る。録音を始めてから **1 秒以上待って**（雑音の床をここで取る）、作業用のディレクトリで
   `FMEngineTest.exe suite_hw_<カートリッジ>.json` を走らせる。終わってから 1 秒ほど録ってから止める。
   録る長さは `mkhw.py` が出す時間に 3 秒ほど足す。**同じことを 3 回録る**（回ごとの揺らぎを測るため。2 回以上）
7. 回ごとに測り、まとめて比べる。`--ref` には、そのチップのどれか 1 つのエンジンの包絡を渡す（位置合わせにだけ使う）

   ```
   py notes.py patches/opll.json take1.wav --ref control/YMFMEngine_OPLL.env.json --csv take1.csv
   py notes.py patches/opll.json take2.wav --ref control/YMFMEngine_OPLL.env.json --csv take2.csv
   py notes.py patches/opll.json take3.wav --ref control/YMFMEngine_OPLL.env.json --csv take3.csv
   py compare.py OPLL take1.csv take2.csv take3.csv
   ```

   `notes.py` が「雑音の床を取れた長さが 1 秒に足りない」と言ったら、録り直す。
   「注記の音程が見えた区間が半分に足りない」と言ったら、鳴っていないか、全体の位置がずれている。区間ごとの `f0`・`fnear` を、
   前後の区間の `fexp` と見比べる（各区間に隣の区間の音程が入っていれば、位置のずれ）

## 結果の読み方

- `*` は、対照のエンジンの幅から、許容と回ごとの幅を足しても外れた値。`?` は、S/N が足りない・飽和した、などで
  判定できなかった値。`--all` で全部の行を出す
- 対照の幅そのものが広い区間（エンジンどうしで食い違う区間）は、外れなくても実機の答えを決めたことにはならない
- 全体の音程の比：チップのクロックと録音機のクロックの積。全区間が一様にずれたチップは区間ごとの印にならず、ここに出る
  （±0.3% を超えると `*`）。スロットのクロックを使うチップでは、MSE の水晶のずれがこの比に出る。録音機のクロックの
  ずれは、通常 ±0.02% 以下（推測：一般的な水晶の精度から）
- 比は、対照のエンジンの音程の中央値に対する値。OPLLEX・OPL2EX は、2 つのエンジンの音程が 0.004% 以内で揃っている（確認済み：
  対照の `fnear`）ので、レジスタからの計算値どおりの音程の実機は、比が約 1.000 と出る
- OPM4M の対照の音程は、3 つのエンジンとも注記の周波数に対して ±0.02%。注記どおりの音程の実機は、比が約 1.000 と出る
- OPL4AWM の注記の音程は、FITOM_X の音色表の校正値（ALSA が実機で測った値の写し）が合っていれば鳴る音程。対照の YMFMEngine は、
  注記に対して 0〜+0.5%（確認済み：対照の fnear）。対照のエンジンが 1 つなので、エンジンの間の幅は無い
- OPL2 も、1 回だけ録って比べると CY の音量に印が出ることがある（次の項の OPL2EX と同じ）
- OPL2EX を 1 回だけ録って比べると、CY の音量（`rel`）に、正常でも印が出ることがある（録音機の模型の 1 回分で起きた。
  3 回分では出ない）。3 回録る
- 音量は、録音の利得を除いた相対の値で比べる
- 打楽器・雑音の音色は、音程を比べない。音量（peak）と、発音の頭で取った定位だけを見る
- 「鳴らない」`*` は、録音でその区間に見込まれる S/N が十分あるのに、鳴っていなかったもの。見込みが足りなければ `?`
- 発音の位置の精度：模型の録音で、ほとんどの区間で 10ms 以内、立ち上がりの遅い音や余韻の重なる区間で 100ms まで
  外れる。位置がずれると `attack`・`rel20` が動くので、この 2 つは `compare.py` では比べない

## SCC のミラーの試験

SCC の 9890h-989Fh（周波数・音量・チャンネルの有効）が 9880h-988Fh のミラーかを見る。Konami SCC（`MSE+SCC`）と
Y8960 の SCC（`Y8960`）で同じ書き込みをする。CH.A だけを鳴らし、どちらの番地に書くかで区間を分けてある。区間ごとに、
ミラーが効くときと効かないときで、鳴る音程か無音かが違う（値は `mksccmirror.py`、見込みはパッチの `_sccmirror`）。

| 区間 | 9890h 系に書くもの | ミラーが効くとき | 効かないとき |
|---|---|---|---|
| S1 | 無し（すべて 9880h 系） | 261Hz | 261Hz（基準） |
| S2 | 周波数・音量・有効 | 439Hz | 無音 |
| S3 | 周波数 | 330Hz | 195Hz（9880h 系に先に書いた値） |
| S4 | 音量 | 261Hz | 無音 |
| S5 | 有効 | 294Hz | 無音 |
| S6 | 無し（すべて 9880h 系） | 261Hz | 261Hz（基準。途中で壊れていないこと） |

```powershell
py mkhw.py <RUN_DIR> --port COMn --cartridge MSE+SCC --chip SCC --test SCCMIRROR
py mkhw.py <RUN_DIR> --port COMn --cartridge Y8960 --chip SCCEX --test SCCEXMIRROR
# いつもどおり鳴らして録る（「実機で鳴らす」）。判定は compare.py ではなく sccmirror.py
py sccmirror.py patches\sccmirror.json <録音.wav> [<録音2.wav> ...]
```

区間ごとに `MIRRORED`（ミラーが効く見込みに合う）、`NOT mirrored`（効かない見込みに合う）、`unclear`（どちらでもない）を出す。
S1・S6 が `reference ok` でなければ、位置合わせか録音がおかしいので、その録音の判定は使わない（そう書いて出す）。
位置は、S1 の音程（261.4Hz）の持続音を探して合わせる。録音の最初の音で合わせないのは、実機の録音では電源を入れた音が
S1 より前に入るため。`--ref` に対照の WAV か包絡を渡すと、対照に合わせる。対照は
`py control.py <RUN> --only SCCMIRROR SCCEXMIRROR --out <DIR>` で描ける。ミラーの見込みが違っても、S1・S3・S6 が両方の
見込みで鳴るので、どちらの対照に合わせても位置は合う。対照でミラーが効くのは、SCCEX が DSAemuEngine `047946d` から、SCC が
`c56a21a`（emu2212 v1.18）から。ミラーが効かない側の見本には、それより前の DSAemuEngine（`46c2fbe` など）の描画を使う。
音が鳴っているかは、同じ区間のスペクトルで、音程の窓のピークが近くの床（音程の ±30% の中央値）より 24dB 以上高く、
基準の区間の音から 20dB 以内であることで決める。床を同じ区間から取るのは、電源が入ると録音の床が 20〜25dB 上がるため。

`MSE+SCC` は、作業用のディレクトリの `msxgca_cartridges.json` に `"power_on_wait_ms": 3000` を足し、電源を入れて 3 秒
待ってから初期化（9000h に 3Fh）を書いて鳴らした。リポジトリの定義（待ち無し）で鳴るかは確かめていない。SCC が鳴らない
ときは、`sccprobe.ps1` で ROM と SCC の窓を読み戻す。パススルーのカートリッジの端子の接触が悪いと、`SCHK` が `0000` になり、
ROM の頭（4000h）が `FF` で読める（2026-11-16 に 1 回。挿し直すと `0010` と `41 42` になった）。

確かめたこと（2026-11-16）：
- 実機（Konami SCC と Y8960 の SCC、各 3 回）：S2-S5 がすべて `MIRRORED`。S1 の音程で合わせても、`--ref` で合わせても同じ
- 鳴らなかった実機の録音 3 本（電源の音と、電源の後の床だけ）：どれも「判定は使わない」。`--ref` で合わせても同じ
- 判別力：鳴らなかった録音に DSAemuEngine `46c2fbe` の `SCC`（ミラーを持たない）の描画を足した WAV と、描画そのもの（`--offline`）は、
  S2-S5 がすべて `NOT mirrored`。`f612489`（ミラーを持つ）の描画は、`SCC`・`SCCEX` とも S2-S5 がすべて `MIRRORED`（2026-12-14）
- 閾値：鳴らなかった録音の全体で、雑音だけの窓の「近くの床からの高さ」は最大 +12dB。実機で鳴った音は最小 +37dB
- `recsim.py` の模型と `checkjudge.py` の悪い模型は、今の判定では走らせていない

## OPL2 のチャンネルの音量の試験

OPL2 の 9 チャンネルの音量が揃っているかを見る。YM3812（SPFM Light の `RE1-YM3812_3526`）と Y8960 の OPL2EX（`Y8960`）で
同じ書き込みをする。各チャンネルで、キャリアだけ（CAR）とモジュレータだけ（MOD）を、330.0Hz の同じ音色の正弦波で鳴らす
（AR 15・DR 0・SL 0・持続・RR 15・TL 0。CON = 1 で、鳴らさない側は TL 63・AR 0）。試す区間の前に毎回、CH0 のキャリアの
基準（REF）を挟む（値は `mkchvol.py`、区間の並びはパッチの `_chvol`）。

| 区間 | 鳴らすもの |
|---|---|
| MARK1 | CH0 のキャリア、261.7Hz（位置合わせの目印） |
| REF01、CAR CH0、REF02、CAR CH1、…、REF09、CAR CH8 | 基準と、各チャンネルのキャリアだけ（330.0Hz） |
| REF10、MOD CH0、…、REF18、MOD CH8 | 基準と、各チャンネルのモジュレータだけ（330.0Hz） |
| REF19、MARK2 | 基準と、終わりの目印（261.7Hz） |

1 区間は発音 500ms・余韻 200ms で、全体は約 28 秒（先頭の空きを除く）。どの区間も同じ大きさで鳴るので、録音の利得は
1 区間が −6dBFS 前後になるように合わせる。

```powershell
py mkhw.py <RUN_DIR> --port COMn --interface SPFM_LIGHT --module RE1-YM3812_3526 --test OPL2CHVOL
py mkhw.py <RUN_DIR> --port COMn --cartridge Y8960 --chip OPL2EX --test OPL2EXCHVOL
# いつもどおり鳴らして録る（「実機で鳴らす」。台は録る前にリセットのスイートを走らせる）。判定は compare.py ではなく chvol.py
py chvol.py patches\opl2chvol.json <録音.wav> [<録音2.wav> ...]
```

`chvol.py` は、試す区間の 330Hz の大きさを、両隣の基準の平均との差（`rel`）にする。録音の利得のゆっくりした揺れは、これで
消える。判定は 18 区間の `rel` の中央値からの差（`dev`）で行う：|dev| ≤ 0.5dB で `equal`、dev ≤ −1.0dB で `LOWER`、
dev ≥ 1.0dB で `HIGHER`、その間は `unclear`、S/N 30dB 未満は `?`。閾値は録る前に決めた。位置は MARK1 の音程の持続音を探して
合わせる（`sccmirror.py` と同じ。`--ref` に対照の WAV か包絡を渡すと対照に合わせる。対照は
`py control.py <RUN> --only OPL2CHVOL OPL2EXCHVOL --out <DIR>`）。MARK1・MARK2 が鳴っていなければ、その録音の判定は使わない。
録音を複数渡すと、区間ごとの `dev` の平均と回ごとの幅を最後に出す。

jtopl の master のチャンネルごとの音量の段（`hdl/jtopl_acc.v`。注記では CH1 −3dB、CH2・CH3 −2dB）が注記どおりに掛かれば、
CAR CH1〜CH3 が `LOWER` になる。

確かめたこと（2026-11-17。`recsim.py` を通す分は 2026-12-30）：
- DSAemuEngine の描画（`--offline`）：OPL2・OPL2EX とも、18 区間すべて `equal`（dev 0.00dB）
- 判別力：描画の CAR CH1 を −3dB、CAR CH2・CH3 を −2dB にした WAV で、その 3 区間だけが `LOWER`。`recsim.py`（既定値）で 3 回ずつ
  録った WAV を目印で合わせると、揃った方は全部 `equal`（|dev| の最大 0.05dB）、段を掛けた方は同じ 3 区間だけが `LOWER`
- 何も鳴らない録音は「判定は使わない」
- 実機では未検証

## OPZ のキーオン・出力・打ち直しの試験

OPZ（YM2414）のキーオンの方式、左右の出力、リリースの途中で打ち直したときの落ち込み（ダンプ）を見る。資料（上流の ymfm、sr4、
oykenkyu、Undocumented Sound Chips、YM2414-LLE）がここで食い違う。同じ書き込みを本物の YM2151 でも鳴らし（`OPMKEY`）、判定の
道具と録音の経路の確かめにする。資料の食い違いと結果の記録は、`plan.md` の「過去の記録」から辿る。

どの区間も CH0 の C2 だけを正弦波で鳴らす。区間の群（値は `mkopz.py`、区間の並びはパッチの `_opzkey`）：

| 群 | 区間 | 見るもの |
|---|---|---|
| MARK | MARK1、MARK2 | 位置合わせの目印。08h と 20h の bit6 の両方でキーオンし、どの仮説でも鳴る |
| K | K1〜K7 | キーオンの方式。08h だけ、20h の bit6 だけ、両方で入れて片方で切る、08h のスロットマスク |
| P | P11〜P46 | 左右の出力。20h の bit7・bit6 と 30h の bit0 の 6 通りを、テストレジスタ（0Ah・15h）の 4 通りの値で |
| D | D1A・D1B、D2A・D2B | 打ち直し。A で鳴らして離し、リリースの途中に B で打ち直す |
| S | SD2 | キーオンしない区間。D の組の間で、前の組のリリースの尾を消す |

```powershell
py mkopz.py   # パッチを作り直すときだけ
py mkhw.py <RUN_DIR> --port COMn --interface SPFM_LIGHT --module RE1-YM2151 --chip OPZ --test OPZKEY
py mkhw.py <RUN_DIR> --port COMn --interface SPFM_LIGHT --module RE1-YM2151 --light-slot 1 --test OPMKEY
# いつもどおり鳴らして録る（「実機で鳴らす」。台は録る前にリセットのスイートを走らせる）。判定は compare.py ではなく opzkey.py
py opzkey.py patches\opzkey.json <録音.wav> [<録音2.wav> ...]
py opzkey.py patches\opmkey.json <録音.wav> [<録音2.wav> ...]
```

`opzkey.py` は区間ごとに、L・R に鳴っているか（`LR`・`L`・`R`・`-`。区間の音程に無く、別の音程で鳴れば頭に `~`）、鍵を離した
後に止まるか（`stop`・`cont`）、D の B では打ち直しの落ち込み（`DAMP`・`continuous`）を出し、仮説ごとの見込みと並べる。見込みは
区間の書き込みを仮説ごとの模型に通して出す（模型の中身は `opzkey.py` の先頭の説明）。位置は、MARK1 と MARK2 の間隔から書き込み
1 件の時間を求めて時刻表を直し、区間ごとにその音程が鳴り始める位置で追い直す（リアルタイム再生では、区間の頭の書き込みの時間
だけ遅れが積もる）。`control/` に対照は無い（判定は仮説ごとの模型と比べ、対照とは比べない）。

確かめたこと（2026-11-29）：
- 判別力：上流の ymfm（`81aec25`）の OPZ の描画は模型 `ymfm` と、YM2414-LLE の描画は模型 `lle` と、ymfm の OPM の描画は模型 `opm`
  と、35 区間すべてで合う。`ymfm` と `lle` は 32 区間で見込みが違う
- 実機の OPM（3 回）：模型 `opm`（データシート）と 35 区間すべてで合い、打ち直しは continuous
- 実機の OPZ（3 回）：区間ごとの記号は 3 回とも同じ。キーオン（K）と打ち直し（D）は `lle` と合い、`ymfm` と違う。出力（P）は、
  L と R を入れ替えると `lle` と合う。左右が逆だったのはモジュールの側の事情で、2026-12-06 に利用者が直した（`plan.md` の経緯の
  2026-12-06「OPZ の 20h の bit7 の左右」）。直した後には測り直していない
- 鳴らない録音（台の別の端子から録ったもの）は、「最初の目印（MARK1）の音が見つからない」と出して判定を使わない
- ymfm-fix（`b0c1d2a`。2026-12-14）の OPZ の描画は、模型 `lle` と 35 区間すべてで合い、模型 `ymfm` とは 32 区間で違う。打ち直しは
  2 組とも DAMP（−39.7dB、−40.0dB）。OPM の描画は上流の `81aec25` とバイトで同じ

判定の道具や模型を変えたら、描画で確かめ直す。`opzref/` の道具を組み（各ファイルの頭。YMEngine と YM2414-LLE をこのリポジトリの
隣に置く。YM2414-LLE は GPL-2.0 なので、このリポジトリには入れない）、作業用のディレクトリで描く。模型 `ymfm` は上流の ymfm
（`81aec25`）の振る舞いなので、`opzrender` に組み込むのも `81aec25` にする。YMEngine の `extern/ymfm` は OPZ を YM2414-LLE に合わせて
直したフォーク（ymfm-fix）で、そのまま組み込むと模型 `ymfm` とは合わない：

```powershell
py opzref\timeline.py patches\opzkey.json <DIR>\opz.txt      # 最後の区間の終わり（ms）を出す。描く長さはそれに 500ms 足す
<DIR>\opzrender.exe OPZ <DIR>\opz.txt <DIR>\ymfm_opz.wav <長さ ms>
<DIR>\lle_render.exe <DIR>\opz.txt <DIR>\lle_opz.bin <長さ ms>   # 実時間の約 3 倍かかる
py opzref\lle_decode.py <DIR>\lle_opz.bin <DIR>\lle_opz.wav
py opzkey.py patches\opzkey.json <DIR>\ymfm_opz.wav <DIR>\lle_opz.wav --offline
```

上流の ymfm の描画は模型 `ymfm` と、LLE の描画は模型 `lle` と、35 区間すべてで合うこと（OPM は `opmkey.json` を `opzrender.exe OPM` で描き、
模型 `opm` と合うこと）。2 つを一緒に渡すと、最後の「回をまとめて」に、記号が違う区間が 33 出る。

## OPZ の周波数の試験

OPZ の倍率のモード（MUL・FINE・DT2）と固定周波数のモード（FXR・FXF・FINE）で鳴る周波数を測り、YM2414-LLE の読みと
Undocumented Sound Chips の式の 2 つの見込みと比べる（`patches/opzfreq.json`。値は `mkopz.py` の `FREQ_RATIO`・`FREQ_FIXED`・
`freq_predict()`）。どの区間も CH0 の C2 だけを正弦波で鳴らし、KC は 4Ah。固定周波数は、録音の経路の低域で削られないよう
250Hz 以上の設定にしてある。

```powershell
py mkhw.py <RUN_DIR> --port COMn --interface SPFM_LIGHT --module RE1-YM2151 --chip OPZ --test OPZFREQ
# いつもどおり鳴らして録る。判定は opzfreq.py
py opzfreq.py patches\opzfreq.json <録音.wav> [<録音2.wav> ...]
```

`opzfreq.py` は区間ごとに、測った周波数、2 つの見込みとの比、判定（`LLE`・`page`・`both`・`neither`。許容は ±0.1%）を出す。
チップと録音機のクロックの比は MARK1・MARK2 で取って見込みに掛ける。位置合わせは `opzkey.py` と同じ。

確かめたこと（2026-11-29）：
- 判別力：YM2414-LLE の描画は、21 区間すべてで LLE の見込みに合う（16 区間は LLE だけ、5 区間は両方の見込みが同じ値）。
  上流の ymfm（`81aec25`）の描画は、MUL = 0・FINE = 8 と FXF = 0・FINE = 8 の 2 区間だけ `neither`。ymfm-fix（`b0c1d2a`。2026-12-14）の
  描画は、21 区間すべてで LLE の見込みに合う
- 実機の OPZ（3 回）：21 区間すべてで LLE の見込みに合い、判定は 3 回とも同じ

## OPZ の FINE の項の回り込みの試験

OPZ の倍率のモードで、FINE の項（FINE × 周波数）が 20 ビットで回り込むかを見る（`patches/opzfine.json`。値は `mkopz.py` の
`FINE_WRAP`・`fine_wrap_predict()`）。YM2414-LLE は FINE の項を `((FINE × 周波数) & FFFFFh) >> 4` で出す（`opz_lle.c` の
`pg_add2`、`8f41d04` の 1616 行）ので、高い KC で FINE が大きいと積が 2^20 を越え、FINE の項が 2^16 の倍数だけ減って低く鳴る。
KC 7Eh で、回り込む設定 4 つ（W04〜W07）と、積が 2^20 に届かない対照 3 つ（W01〜W03）を鳴らす。見込みは LLE の読み（回り込む）と
回り込まない読み（`nowrap`）の 2 つで、対照では同じ値になる。区間の作りは `OPZFREQ` と同じ（CH0 の C2 だけを正弦波で）。

```powershell
py mkhw.py <RUN_DIR> --port COMn --interface SPFM_LIGHT --module RE1-YM2151 --chip OPZ --test OPZFINE
# いつもどおり鳴らして録る。判定は opzfreq.py
py opzfreq.py patches\opzfine.json <録音.wav> [<録音2.wav> ...]
```

判定は `OPZFREQ` と同じで、2 つ目の見込みの名前が `page` から `nowrap` に替わる。見込みはどれも 8kHz 未満（`opzfreq.py` が
ピークを探す上限）。

確かめたこと（2026-12-06）：
- 判別力：YM2414-LLE の描画は、回り込む 4 区間で `LLE`、対照の 3 区間で `both`。ymfm の描画は、回り込む 4 区間で `nowrap`、
  対照の 3 区間で `both`。ymfm は ymfm-fix の `main`（`99e68a6`）の `src/` で `opzrender.cpp` を組んだ。上流の ymfm（`81aec25`）で
  組むと、MUL = 0 の FINE の扱いが違うので、W06・W07 が `neither` になる。ymfm-fix の `b0c1d2a`（2026-12-14）は FINE の項を回り込ませ、
  回り込む 4 区間が `LLE` になるので、回り込まない側の見本には使えない
- 見込みは、ymfm-fix の `doc/fork/tests/opz/pg_cmp.cpp` が YM2414-LLE の `pg_add` と ymfm の位相の増分から出した周波数と、
  全区間で 0.01Hz まで同じ
- 実機の OPZ（3 回）：回り込む 4 区間すべてで LLE の見込みに合い（比 1.0000）、対照の 3 区間は `both`。判定は 3 回とも同じ。
  実チップも FINE の項を 20 ビットで回り込ませる

## OPP のテストレジスタと TL の動きの試験

YM2164（OPP）だけにある 2 つの働きを測り、Nuked-OPM と YM2151-LLE の見込みと比べる。

- テストレジスタ（09h）の b4 で塗られる値と範囲。2 つのコアで値が違う（Nuked-OPM `f209e6e` は 00h、YM2151-LLE `76f3f10` は FFh）
- TL の動き。TL（60h〜7Fh）を b7=1 で書くと、00h〜07h の速さで少しずつ動く

`mkhw.py`・`FMEngineTest.exe`・`compare.py` は使わない。キーオンや書き込みからの時刻ごとの音量で判定するが、FMEngineTest は書き込みを
送った時刻を残さず、遅れも積もるため、`opptest.py` が `fitom_hw.dll` を直に呼び、時刻表どおりに書いて、送った時刻を残す。録音の道具はほかの試験と同じ（`tones-mga.ps1` の `-RecordOnly`）で、`opptest.py` が走らせる。
曲の部分と、それぞれで見るものは `opptest.py` の先頭の説明にある。

```powershell
# 1 回だけ：コアを組み（oppref/oppsim.c の頭。YM2151-LLE をこのリポジトリの隣に置く）、見込みを描く（約 1 分半）
py opptest.py model <DIR>\oppsim.exe <DIR>\run
# 実機に送る。走らせる前に利用者に一声かける。--device は録音の取り込み口の名前の一部（tones-mga.ps1 -ListDevices で出る）
py opptest.py take <DIR>\run --port COMn --device <名前> --light-slot 0
py opptest.py show <DIR>\run
```

先に `id` を読む。`YM2164` と出なければ、載っているチップか、書き込みの届き方が違うので、ほかの結果を使わない。「塗らない音（対照）」に
「合わない」が出た回も使わない。塗った音は、`YM2151-LLE` と合えば FFh、`Nuked-OPM` と合えば 00h、`塗らない` と合えば塗られていない。
Nuked-OPM の塗る値が直った版で組むと、2 つの見込みは同じになる（nukeykt/Nuked-OPM の issue 19）。

- FFh と合っても、全ビットが 1 とは限らない。`py opptest.py fine <DIR>\oppsim.exe` が、1 つ小さい値を見分けられるレジスタと、見分けられない
  レジスタ（00h〜07h・TL・AR・D1R・D2R・D1L・RR）を出す
- 台を開くときのリセットのコマンド（FEh）はスロットを指定しない。もう 1 つのスロットを使っている人がいないことを確かめてから走らせる
- 混んだ PC では書き込みが遅れる。遅れた回は自動で捨てて録り直すが、5 回続けて遅れると止まる。ほかの重い処理が終わってから走らせる

確かめたこと（2026-12-27）：
- 判別力：コアの描画に雑音を足した WAV を録音として渡すと、Nuked-OPM の描画は `Nuked-OPM` と、YM2151-LLE の描画は `YM2151-LLE` と、
  塗らない描画は `塗らない` と、全区間で合う（CON・FB など、00h と塗らないが同じ音になる 5 区間は両方と合う）。YM2151 として描いたものは、
  `id` で `YM2151` になる
- 実機の YM2164（4 回。同じ 1 個）：塗った音は 19 区間とも `YM2151-LLE` とだけ合い、対照は 2 つのコアと合う。範囲は、KC の 8 チャンネルと
  MUL の 32 スロットの全部。TL の動きは 2 つのコアと同じ。4 回のうち 1 回が `take` で録ったもの（全部の部分で 1 回 約 2 分半。遅れて録り直した
  部分が 2 つ）。3 回は、`opptest.py` にまとめる前の道具で録った（書き込みの列は同じで、曲の終わりか頭の、鳴っていない鍵を離す 1 件だけが違う）

## テストレジスタの位相のビットの試験

FM のチップのテストレジスタには、全オペレータの位相を 0 に戻し続けるビットがある。立てている間は音が止まり、戻すと位相 0 から鳴り直す。
それを `pgstop.py` で測る。測り方と、曲の作りは `pgstop.py` の先頭の説明にある。`opptest.py` と同じく `fitom_hw.dll` を直に呼ぶので、
`mkhw.py`・`FMEngineTest.exe`・`compare.py` は使わない。

| `CHIP` | チップ | ビット | 鳴らすもの | 実機で鳴らしたか |
|---|---|---|---|---|
| `opna` | YM2608 | 21h の b3 | SPFM Light の台の `RE1-YM2608` | 確認済み |
| `y8950` | Y8950 | 01h の b2 | 同 `RE1-Y8950` | 確認済み |
| `opl2` | YM3812 | 01h の b2 | 同 `RE1-YM3812_3526` | 確認済み |
| `opl` | YM3526 | 01h の b2 | 同上に YM3526 を載せたもの | **未検証** |
| `opm` | YM2151 | 01h の b3 | 同 `RE1-YM2151` | 確認済み |
| `opp` | YM2164 | 09h の b3 | 同上に YM2164 を載せたもの | 確認済み |
| `opz` | YM2414 | 09h の b3 | 同上に YM2414 を載せたもの | 確認済み |
| `opll` | YM2413 | 0Fh の b2 | MGA に挿した MSE の OPLL。RE1 のマザーでは `RE1-YM2413`。`--re1` を付けると SPFM Light の台の `RE1-YM2413` | 確認済み（下の注）。`--re1` は**未検証** |
| `opl3` | YMF262 | 01h の b2 | RE1 のマザーの `RE1-YMF262-M` | **未検証**（音が止まることだけ、`opltest.py` で確認済み） |
| `opll2` | YM2420 | 0Fh の b2 | RE1 のマザーか SPFM Light の台の `RE1-YM2413` に、YM2420 を載せたもの | RE1 のマザーで確認済み。SPFM Light の台では**未検証** |
| `opl4` | YMF278B の FM 部 | 01h の b2（下側のポート） | `MSE+MoonSound`。録音は MoonSound のライン出力から | 確認済み（下の注） |

`opll` と `opl4` は、1 本にまとめる前の道具で鳴らした。まとめた後の `take` は、SPFM Light の台でだけ走らせた（MGA を開く部分は**未検証**）。

```powershell
# 見込みの 3 通り（戻る・凍る・効かない）を描いて、判定がそれを見分けることを見る
py pgstop.py synth opna <DIR>
# 実機に送る。走らせる前に利用者に一声かける。1 本 約 15 秒。--slot は SPFM Light の台のスロット（MGA では使わない）
py pgstop.py take opna <DIR> --port COMn --device <名前> --slot 0 --takes 3
# RE1 のマザーは、ポートの代わりにデスクリプションを書く。スロットは 0〜15（RE1-EXT400 の CN3 が 0）
py pgstop.py take opll <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 1 --takes 3
py pgstop.py tally opna <DIR>
```

RE1 のマザーは、開いた後に毎回 `HWPlugin_Reset` を呼んでから録る。マザーに挿した全部のチップがリセットされる。`dt2key.py` など、
`pgstop.py` の `take` を使うほかの試験も同じ口で開ける（鳴らしたのは `opll` と `opll2` だけ）。

`tally` は、書き込みが 3 ms より遅れた区間を、鳴り方を見ずに外してから数える。混んだ PC では外れる区間が増えるので、録り足す。読み方：

- 止めている間の成分が床まで落ちていれば、音は止まっている
- 戻した後の位相の関係が、止める前の値によらず 1 つか、1 標本ぶん（8.5〜9.5 度）離れた 2 つの値になっていれば、位相は 0 に戻っている。止める前の値が
  そのまま残っていれば、止まった所で凍っている
- 対照（00h と、別のビット）で大きさか位相が動いた回は使わない
- 減衰の進みが止めない音と同じなら、エンベロープは止まっていない

チップを足すときは、`pgstop.py` の `CHIPS` にクラスを足し、`synth` で 3 通りが分かれることを見てから鳴らす。

判定の道具を変えたら、ymfm の描画でも確かめ直す。ymfm-fix を隣に置いて `pgref/ymfmsim.cpp` を組み（組み方はファイルの頭）、
`py pgstop.py model <CHIP> <DIR>\ymfmsim.exe <DIR>` を走らせる。

確かめたこと（2026-12-28）：
- 判別力：`synth` の 3 通りが、9 種とも分かれる。ymfm-fix の `be55612`（このビットを持たない）の描画は、9 種とも「効かない」。`da5200b` を
  合わせた描画は、9 種とも「戻る」
- 実機：上の表の 8 種とも「戻る」。値は ymfm-fix の `doc/fork/plan.md` §1.9
- まとめる前の道具と同じ録音（41 本）を通すと、集計の数字が全部同じ
- `opl3`（2026-12-29）：`synth` の 3 通りが分かれ、ymfm-fix `5223e0c` の描画は「戻る」

## DT2 のキーコードと、速さ 62 のアタックの試験

OPM・OPP・OPZ で、DT2 を使う音の KSR と DT1 が、DT2 を足す前と後のどちらのキーコードで決まるかを見る。あわせて、速さ 62 のアタックが
即座に最大になるかを見る（`dt2key.py`。測り方は先頭の説明）。録り方は上の試験と同じ。

```powershell
py dt2key.py take opz <DIR> --port COMn --device <名前> --slot 0    # 走らせる前に利用者に一声かける。1 本 約 21 秒
py dt2key.py show opz <DIR>\kc_opz_1.wav                            # 物差しと、音ごとの読みと、鳴り始めの形
py dt2key.py tally opz <DIR>                                        # 遅れなかった音だけで、読みを数える
```

速さ 62 と 63 の鳴り始めは `show` にだけ出る。録音の経路の歪みが乗るので、速さ 63 の音（即座に最大になる）と並べて読む。

確かめたこと（2026-12-28）：
- 判別力：DT2 を足す前のキーコードを使う ymfm（ymfm-fix `be55612` の `ym2414`）の描画は 14 項目とも「足す前」、足した後を使うもの
  （同じ版の `ym2151`・`ym2164` と、`773eaef` を合わせた `ym2414`）は 14 項目とも「足した後」
- 実機：YM2151・YM2164・YM2414 とも「足した後」。速さ 62 は、YM2414 だけが 0.5 ms ほどかけて立ち上がる。値は ymfm-fix の
  `doc/fork/plan.md` §1.8 と §1.2

## CSM の試験

CSM は、タイマー A（OPL ではタイマー 1）があふれるたびに、書き込みなしでキーオンする働き。それがあるか、始動でもキーオンするか、
アタックが最大の速さでない音も鳴るか、キーオンがどれだけ続くかを見る（`csmkey.py`。測り方は先頭の説明）。録り方は上の試験と同じ。

| `CHIP` | チップ | CSM のビット | 効くチャンネル | 実機で鳴らしたか |
|---|---|---|---|---|
| `opm` | YM2151 | 14h の b7 | 全部 | 確認済み（下の注） |
| `opp` | YM2164 | 同じ | 全部 | **未検証** |
| `opz` | YM2414 | 無い（14h の b7 は働かない） | — | 確認済み（下の注） |
| `opna` | YM2608 | 27h の b7-b6 = 10 | CH3 | 確認済み |
| `opl2` | YM3812 | 08h の b7 | 全部 | 確認済み |
| `opl` | YM3526 | 同じ | 全部 | **未検証** |
| `y8950` | Y8950 | 同じ | 全部 | 確認済み |

`opm` の最後の区間（動いているタイマーに CSM のビットだけを足す）と、`opz` の「CSM、RR 3」から後ろの区間は、実機では鳴らしていない。

```powershell
py csmkey.py take opm <DIR> --port COMn --device <名前> --slot 0    # 走らせる前に利用者に一声かける。1 本 約 15 秒
py csmkey.py show opm <DIR>\csm_opm_1.wav                           # 区間ごとの大きさ、鳴り始めの回数、最初の音の時刻
py csmkey.py tally opm <DIR>                                        # 遅れなかった区間だけを、録音ごとに並べる
```

レジスタのキーオンの区間が鳴っていない録音は使わない。「無い」と言うときは、CSM のあるチップで同じ曲を鳴らした録音を対照に付ける。
アタックの遅い区間は、始動がエンベロープの刻みのどこに当たるかで、立ち上がりの速さが 2 通りに分かれる（ymfm の描画も同じ）。

確かめたこと（2026-12-28）：
- 判別力：ymfm-fix の `2d767bb`（YM2414 から CSM を外した版）の描画は、YM2151・YM2608・YM3812・Y8950 で、最初の音が
  1 周期の後、YM2414 で無音になる。同じ版を、始動でもキーオンするように変えて描くと、YM2608・YM3812・Y8950 とも、最初の音が 0 ms になり、
  回数が 1 回増える
- 実機：YM2151・YM2608・YM3812・Y8950 は始動と同時に鳴る。アタックが最大の速さでない音は、YM2151 は鳴り、YM2608・YM3812・Y8950 は
  鳴らない。動いているタイマーに CSM のビットだけを足すと、YM2608・YM3812・Y8950 は次のあふれまで鳴らない。YM2414 は、鳴らした CSM の区間のどれでも鳴らない。
  値は ymfm-fix の `doc/fork/plan.md` §1.6

## OPZ のリリースとリバーブの試験

YM2414 で、RR 0 で離した音がどう消えるかと、リバーブ（途中から消え方が遅くなる機能）が、どこまで下がると、どのオペレータの大きさで始まるかを
見る（`opzrel.py`。測り方は先頭の説明）。録り方は上の試験と同じで、`CHIP` は `opz` だけ。

```powershell
py opzrel.py take opz <DIR> --port COMn --device <名前> --slot 0    # 走らせる前に利用者に一声かける。1 本 約 20 秒
py opzrel.py tally opz <DIR>                                        # 遅れなかった区間だけをまとめる
```

確かめたこと（2026-12-28）：
- 判別力：ymfm（ymfm-fix の `e5e095f`）の描画は、RR 0 の区間でほとんど下がらず、リバーブはどの区間でもオペレータごとに −18 dB で始まり、キーを
  押したままの減衰では始まらない。実機の録音は、同じ集計で違う値になる
- 実機：RR 0 は、15h の b0 が 1 なら RR 11 と同じ速さで消え、0 なら下がらない。リバーブは C2 の大きさで始まり、C0h の b3 が 0 なら −12 dB、
  1 なら −18 dB。YM2414-LLE の答えと同じ。値は ymfm-fix の `doc/fork/plan.md` §1.2

## OPZ のリバーブの続きの試験

YM2414 のリバーブの、上の試験で見ない所を見る（`opzrev.py`。測り方は先頭の説明）。リバーブの速さがリリースより速いとき、リバーブ 1〜7 の速さ、
リバーブの途中で一部のオペレータだけを鳴らし直すか EG シフトを書き換えたとき、15h = 3 で 1 つのチャンネルが 2 つに割れるか。録り方は上の試験と
同じで、`CHIP` は `opz` だけ。

```powershell
py opzrev.py take opz <DIR> --port COMn --device <名前> --slot 0    # 走らせる前に利用者に一声かける。1 本 約 15 秒
py opzrev.py tally opz <DIR>                                        # 遅れなかった区間だけをまとめる
```

「100 ms 後に C2 だけを鳴らす」の区間は、すぐ前の「4 つを離したまま」と、すぐ後ろの「M1 以外を鳴らす」の 2 つと並べて読む。前と同じなら、
切り替わったことを覚えている。後ろと同じなら、C2 の大きさを毎回見ている。

確かめたこと（2026-12-28）：
- 判別力：ymfm（ymfm-fix の `9a7c630`）の描画は、C2 だけを鳴らし直す区間、EG シフトを書き換える区間、15h = 3 の区間で、実機と違う値になる
- 実機：YM2414 を 6 回録った。全部の区間が YM2414-LLE の描画と合う。リバーブの方が速ければ途中から速く消え、切り替わったことはキーオンまで
  覚えていて、15h = 3 ではチャンネル 8 が 2 つに割れる。値は ymfm-fix の `doc/fork/plan.md` §1.2

## OPP と OPZ の TL の動きの試験

TL を bit7 = 1 で書くと、音の大きさが一度に変わらず、00h（OPZ は 00h〜07h）の値で決まる速さで少しずつ動く機能の試験（`tlramp.py`。測り方は
先頭の説明）。動く速さ、止まる位置、止まった後に揺れるか、00h を小さくしたときに効くまでの時間を見る。録り方は上の試験と同じ。

| `CHIP` | チップ | 実機で鳴らしたか |
|---|---|---|
| `opp` | YM2164 | 確認済み |
| `opz` | YM2414 | 確認済み |

```powershell
py tlramp.py take opz <DIR> --port COMn --device <名前> --slot 0    # 走らせる前に利用者に一声かける。1 本 約 15 秒
py tlramp.py tally opz <DIR>                                        # 遅れなかった区間だけをまとめる
```

- 「止まる位置」は、動き終わった大きさと、同じ TL を bit7 = 0 で書いた大きさの差。0 なら目標ちょうどに止まっている
- 「待ち」が負の値で揃うのは、TL が一度に変わっているとき。動く機能が無い
- 描画では、止まる位置が ±0.2 dB ほど散る。音を小さく描いているためで、実機の録音では 0.02 dB に収まる

確かめたこと（2026-12-28）：
- 判別力：この機能の無い ymfm（ymfm-fix の `88c8641`）の描画は、YM2414 の 1/8 段あたりの標本数が、00h の値によらず 1 より小さい（一度に変わる）
- 実機：YM2164・YM2414 を 3 回ずつ録った。どちらも、00h の値 + 1 標本ごとに 1/8 段動き、止まった後は揺れない。YM2414 は上からも下からも
  目標ちょうどに止まり、YM2164 は音が大きくなる向きだけ 7/8 段手前に止まる。値は ymfm-fix の `doc/fork/plan.md` §1.2 と §1.8

## 打ち直しと、キーオンのビットの試験

OPM・OPP・OPZ の 3 つに同じ曲を鳴らして、チップの違いを見る 2 本（測り方は、それぞれの先頭の説明）。録り方は上の試験と同じ。

- `rekey.py`：リリースの途中で打ち直すと、今の大きさから続けて大きくなるか、一度落ちてから（ダンプ）大きくなるか。あわせて、YM2414 だけの機能のビットを
  書いて、ほかのチップに効かないことを見る
- `konmap.py`：08h の b3〜b6 のどれが、どの番地のオペレータを鳴らすか

| `CHIP` | チップ | 実機で鳴らしたか |
|---|---|---|
| `opm` | YM2151 | **未検証** |
| `opp` | YM2164 | 確認済み |
| `opz` | YM2414 | 確認済み |

```powershell
py rekey.py take opp <DIR> --port COMn --device <名前> --slot 0    # 走らせる前に利用者に一声かける。1 本 約 5 秒
py rekey.py tally opp <DIR>                                        # 遅れなかった区間だけをまとめる
py konmap.py take opz <DIR> --port COMn --device <名前> --slot 1   # 走らせる前に利用者に一声かける。1 本 約 7 秒
py konmap.py tally opz <DIR>
```

- 録音の取り込み口の名前が、ライン入力とマイク入力で同じことがある。`--device` は番号で渡す（`tones-mga.ps1 -ListDevices`）
- `rekey.py` の「底」は 1 ms の窓の値なので、−60 dB まで落ちる音でも −35〜−50 dB に出る。AR が大きいほど浅い
- `rekey.py` が「鳴っていない」と出したら、08h のビットが違う。YM2414 は b4 が M2、b5 が C1 で、YM2151・YM2164 と逆
- YM2414 の基板の右の出力は、段がそろわない（TL を 6 dB ずつ下げると、7.3 dB と 4.7 dB が交互に出る。fmgen-fix の測定、基板は 1 枚）。右は目印の音が、曲によって 0.1〜7.3 dB 小さく、
  最大値は左より大きいことがある。判定の道具は、目印の音の大きさで左右を選ぶので、左を読む（`pgstop.py` の `read`）。録音を手で見るときも、左を使う

確かめたこと（2027-01-01）：
- 判別力：`rekey.py` は、ymfm の OPM・OPP・OPZ と、OPP にわざとダンプを足した版の描画を、全区間で見分ける。`konmap.py` は、08h のビットが YM2151 と同じ
  ymfm（ymfm-fix の `0c9a187`）と、直した ymfm（同 `9f91943`）の描画で、OPZ の表が違う
- 実機：YM2164 は続きから、YM2414 はダンプ（4 つのオペレータとも）。YM2164 に YM2414 だけの機能のビットは効かない。08h の b4 と b5 は、YM2164 が C1・M2、
  YM2414 が M2・C1。値は ymfm-fix の `doc/fork/plan.md` §1.2（E8）と §1.8

## OPM 系のまとめの試験

YM2151・YM2164・YM2414 の、エミュレータどうしで答えが分かれる所を、1 本の曲（約 35〜60 秒）にまとめて鳴らす。減衰とアタックの
速さ、LFO で揺らした音の音程とキーコード、D1L の書き換え、変調した音の倍音、左右の区切り、ノイズ、CSM、32 個の重ね。OPZ は、
2 つの LFO、`1Ch`・`1Eh`、LFO の同期、`15h` = 0、EG シフトも入る。

| 曲 | チップ | 見ること |
|---|---|---|
| `opmq.py` | opm・opp・opz | 上のとおり |
| `opmq2.py` | opm・opp・opz | 4 つのオペレータの鳴り始めの標本の差、TL の直線性（録音の側の点検）、OPZ の `1Eh` の感度と、2 つ目の LFO の同期 |
| `opmq3.py` | opm・opp | 鳴り始めの差が、CSM の鍵と別のチャンネルでも同じか |
| `opmq4.py` | opz | 左右の和が 16 ビットを越えたとき、頭打ちになるか回り込むか |

```
cmake -S pgref -B <組む場所> -A x64          # 模型の道具。1 回だけ。要るリポジトリは pgref/CMakeLists.txt の頭
cmake --build <組む場所> --config Release
# 実機に送る。走らせる前に利用者に一声かける
py opmq.py take opm <DIR> --port "RE1:<デスクリプション>" --device <録音の取り込み口> --slot 0
py opmq.py sim opm <DIR> <組む場所>\Release\opmsim.exe   # 模型。OPZ は LLE が遅く、4 分ほど
py opmq.py tally opm <DIR>                               # 録音と模型を、区間ごとに並べる
```

- 区間の名前の頭の番号（M6・Z9 など）は、fmgen-fix の `doc/plan.md` の項目。答えもそこにある
- 倍音の差は、録音の側の高域の落ち方（滑らかな成分）を除いた値。同じ石の録音どうしの揺れは 0.01 dB
- 左だけを読む。手元の YM2414 の台は、右の出力だけ DAC の段がそろわない
- 「M24 ノイズ波形の AM と PM の相関」の `lle` の欄（−1.00）は使わない。この道具を通したときだけの値で、模型の中の値を直に読むと
  −0.50（ymfm-fix のセッションからの知らせ）。理由は見ていない
- 大きい区間は 0 dBFS に近い。`opmq4.py` は特に大きいので、録音の利得を下げて録る

確認済み（2027-01-01、YM2151・YM2164・YM2414 を 1 個ずつ、RE1 のマザーで 26 本）：録音に使ったときの道具と、書き込みの列が同じ。
同じ録音を今の模型と並べると、変調した音の倍音は、fmgen-fix `c99f0f9` が 3 つの石とも 0.05〜0.07 dB、YM2414-LLE が 0.06〜0.07 dB で合う。
Nuked-OPM は M1 の鍵が 1 標本早く、ALG 0〜3 で 3〜4 dB 違う。

## OPN 系のまとめの試験

同じ形の、YM2203（`opn`）・YM2608（`opna`）・YM2612（`opn2`）・YM3438（`opn2c`）・YMF276（`opn2l`）の曲（43〜53 秒）。**実機では鳴らしていない（未検証）。**

| 区間 | チップ | 決まること |
|---|---|---|
| N4 | 全部 | S1 の鍵だけが 1 標本遅いか。CSM の鍵では 4 つ同時か |
| N3・N13 | 全部 | CSM の間、CH3 の TL が外れるか。F-Number の上位を全チャンネルで使い回すか |
| M12 | 全部 | 変調した音の倍音。オペレータの間の遅れ |
| M6・M7・M27 | 全部 | 速い減衰と遅い減衰（速さ 2〜7）。通り過ぎた SL に書き換えたとき、減衰が続くか |
| N2 | 全部 | SSG-EG の 8 つの形と、鳴っている途中の書き換え |
| N8 DAC | opn・opn2・opn2c・opn2l | YM2203 の DAC の丸め、YM2612 の DAC の段差、YMF276 が 9 ビットで出すか |
| N8 片方 | opn2・opn2c・opn2l | 出さない側に、段差の分が漏れるか |
| N6・N7 | opn のほか全部 | LFO の速さと形。切っている間も AM が掛かり続けるか |
| N8 24 個・左右の位相 | opna・opn2l | 和の頭打ちと、左右の区切り |
| 頭打ち | opna | FM とリズムの和が、同じ所で頭打ちになるか（リズムを鳴らす模型は無いので、FM だけの区間と比べる） |
| S4・S7・S8 | opn・opna | SSG の音量の 16 段と 32 段、エンベロープの周期 0 |

```
# 実機に送る。走らせる前に利用者に一声かける。1 本 約 55 秒
py opnq.py take opna <DIR> --port "RE1:<デスクリプション>" --device <録音の取り込み口> --slot 0
py opnq.py sim opna <DIR> <組む場所>\Release\opnsim.exe   # 模型。数秒
py opnq.py tally opna <DIR>
```

- モジュールは `RE1-YM2203`・`RE1-YM2608`・`RE1-YM2612/3438` と、変換基板で YMF276 を載せた `RE1-YMF288M+`。オシレータはどれも 8 MHz のもの。YM2203 は、ほかのチップの 2 倍の速さで
  動くので、オクターブを 1 つ下げてある
- いちばん大きいのは、opna・opn2l の「24 個を重ねる TL 00」と、ほかのチップの「DAC 4 個 TL 00」。ここが −3 dBFS を越えないように利得を決める
- 模型の `nuked` は、opn2 が YM2612 の DAC（段差あり）、opn2c が YM3438 の DAC（段差なし）。`opn` の `nuked` は DAC の丸めを持たず、
  `fmgen` と `ymfm` は持つ。どちらに合うかで、丸めがあるかが決まる
- YMF276 の模型は手元に無い。`opn2l` には、3 つの形の見本を並べる：`nuked` と `fmgen` が YM3438 と同じ 9 ビット、`ymfm` がチャンネルごとに
  14 ビットで頭打ち、`opnb` がチャンネルで区切らず 16 ビットで頭打ち。「DAC 4 個 TL 00」と「24 個を重ねる」で、どれに合うかを見る
- SSG と FM の大きさの比は測らない。モジュールの回路で決まる

判別力（**確認済み**。2027-01-01、模型の描画を録音に見立てて、48 kHz に落とし、−80 dBFS の雑音と 80 ppm の時計のずれを足した）：

- 元の模型とは、倍音 0.00〜0.17 dB（YM2203 の DAC の区間は 0.3〜1.5 dB）、SSG-EG の形 0.01〜0.12 dB（C〜F の AR 31 は 0.4 dB まで）、
  LFO の速さ 0.001 Hz で合う
- YM2612 の段差：ある模型の描画に対して、無い模型は 1.4〜9.3 dB ずれる。YM2203 の丸めは、無い描画に対して、ある模型が 3.6〜5.8 dB ずれる
  （TL 10h より大きい音で見る。小さい音では差が雑音に埋もれる）
- YMF276 の 3 つの形：「DAC 4 個 TL 00」で、合う見本は 0.0〜0.4 dB、合わない見本は 11〜14 dB ずれる
- 鳴り始めの差は 0.1 標本まで読める。YM2612 だけは、段差のために、同時に鳴る 2 つでも 0.7 標本と出るので、模型の値と比べる
- `take` は、偽のプラグインと偽の録音機で最後まで通した

## OPLL2 と OPLL の比べ

YM2420（OPLL2）は、YM2413 のオクターブと F ナンバーのレジスタの配置を変えたもの。ほかの所も同じかを `opll2.py` で測る。同じ曲を
YM2413（対照）と YM2420 に流し、測った値を並べる。曲の中身と測り方は `opll2.py` の先頭の説明にある。

2 つのチップを同じ条件で録るために、RE1 のマザーに `RE1-YM2413` のモジュールを 2 枚挿し、1 枚に YM2413、1 枚に YM2420 を載せて、1 本ずつ交互に録る。
モジュールが 1 枚なら、SPFM Light の台で石を挿し替えて鳴らす（`opll` には `--re1` を付ける。何も付けなければ MGA に挿した MSE で鳴る）。

```powershell
# 実機に送る。走らせる前に利用者に一声かける。1 本 約 40 秒。両方の録音を同じ <DIR> に置く
py opll2.py take opll <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 1 --takes 1
py opll2.py take opll2 <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 2 --takes 1
# 石を挿し替える形（SPFM Light の台）
py opll2.py take opll <DIR> --port COMn --device <名前> --slot 0 --re1 --takes 5
py opll2.py take opll2 <DIR> --port COMn --device <名前> --slot 0 --takes 5
py opll2.py compare <DIR>
# 片方ずつの値は tally、録音 1 本ずつは show
py opll2.py tally opll2 <DIR>
# 位相を 0 に戻し続けるビットは、いつもの道具で
py pgstop.py take opll2 <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 2 --takes 3
```

読み方：

- 「配置」は、同じ生の値を書いた 10 個の音程が、どちらの配置で読んだ値かを出す。YM2413 が「YM2413 の配置」と出ていれば、測り方は正しい
- ほかの種類は、違うものだけが出る。録音が 5 本に満たないうちは決めない。内蔵の音色は LFO で大きさが動くので、違うと出たら 7 本まで録り足す
- 「番地」の 0Fh が「音が変わる」と出ることが、テストレジスタの区間が効いていることの対照。YM2420 で 0Fh が「何も起きない」と出て、08h〜0Dh の
  どれかが「音が変わる」と出れば、テストレジスタが移っている

実チップの答え（2026-12-29、YM2413 と YM2420 を 7 本ずつ）と、模型の描画（Nuked-OPLL `1269cf5`、emu2413 `cfcf038`（1.7.1）、ymfm-fix `862a475`）。
どちらも、YM2413 と YM2420 で同じ：

| 区間 | 実チップ | Nuked-OPLL | emu2413 | ymfm-fix |
|---|---|---|---|---|
| 鳴っている途中の 10h | 10h だけで変わる | 同じ | 同じ | 同じ |
| 折り返し | CH1〜CH7 に重なる | 同じ | 同じ | 何も起きない |
| 08h〜0Dh | 何も起きない | 同じ | 同じ | 同じ |
| 0Fh の b0 | 最大の大きさになる（EG・音量・AM が全部効かない） | 同じ | EG だけが効かない（-11dB、AM は残る） | 何も起きない |
| 0Fh の b1 | LFO が止まり、戻すと頭から | 同じ | 同じ | 何も起きない |
| 0Fh の b2 | 音が止まる | 同じ | 同じ | 同じ |
| 0Fh の b3 | 音の両脇 388Hz おきに成分が出て、減衰が止まる | 両脇 237Hz に成分が出て、減衰が止まる | 両脇 237Hz に成分が出て、減衰は続く | 何も起きない |
| 0Fh の b4〜b7 | 何も起きない | 同じ | 同じ | 同じ |
| 「変調 TL 10h・FB 0、打ち直し」の 5 倍音 | -25.4dB | 実チップと違い無し | 同じ | -12〜-10dB |

2 つのチップの違いは、オクターブと F ナンバーの配置だけだった（ほかに比べた 108 項目は違い 0）。詳しい値は ymfm-fix の `doc/fork/plan.md` の §1.4 と §1.10。
「打ち直し」の 5 倍音は ymfm-fix の `a4582dd` から、「折り返し」は `8c3b16e` から、実チップと同じになる。
`compare` の「違い 0」は、許す量の内側という意味で、差が無いという意味ではない（倍音は 2.5dB と録音ごとの幅まで数えない）。

確かめたこと（2026-12-28。模型の描画）：

- 誤検出：同じ模型の YM2413 と YM2420 を、LFO と書き込みの時刻をばらした 9 本ずつから選んで比べた（3 つの模型で 200 通りずつ）。「違う」が
  1 つでも出た割合は、3 本ずつで 17〜19%、5 本ずつで 1〜2%、7 本ずつで 0。出たのは内蔵の音色だけ
- 判別力：Nuked-OPLL の描画で、テストレジスタを 09h に移したもの、DR・RR・AR を 1 段変えたもの、音量を 1 段変えたものを、それぞれ
  違うと数えた。10h だけの書き込みが効かないチップを作ると「20h を書くまで変わらない」と出る
- `pgstop.py` の `opll2` は、`synth` の 3 通りが分かれ、3 つの模型とも「戻る」

## OPLL のテストレジスタとビブラートの試験

`opll2.py` の「テスト」の区間では大まかな働きまでしか分からない所を、3 本の曲で測る。区間の中身と測り方は、それぞれの先頭の説明にある。

| 曲 | 見るもの | 1 本の長さ |
|---|---|---|
| `oplltest.py` | 0Fh の b0（最大の大きさ）、b1（LFO とノイズ）、b3（LFO と EG） | 14 秒 |
| `opllbus.py` | 0Fh の b3 の間、データ線の D2 の値で EG の速さがどう変わるか | 5 秒 |
| `opllvib.py` | ビブラートの端数と桁上がり、いちばん低いオクターブの 1 ビット | 19 秒 |

```powershell
# 実機に送る。走らせる前に利用者に一声かける
py oplltest.py take opll <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 3 --takes 7
py opllbus.py take opll <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 3 --takes 3
py opllvib.py take opll <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 3 --takes 3
py oplltest.py tally opll <DIR>
# 模型。--takes を付けないと録音の名前が _model になり、tally は読まない（show で読む）
py oplltest.py model opll <DIR>\opllsim.exe <DIR> --takes 7
```

実チップの答え（2026-12-29、RE1 のマザーの `RE1-YM2413` に載せた YM2413 1 個。遅れで外した区間 0）と、模型の描画（Nuked-OPLL `1269cf5`、
emu2413 `cfcf038`（1.7.1））。YM2420 では録っていない（**未検証**）：

| 項目 | 実チップ | Nuked-OPLL | emu2413 |
|---|---|---|---|
| b0 の間、キーオフの済んだチャンネルと、鳴らしていないチャンネル | 鳴らない | 同じ | F ナンバーを書いてあれば、最大の大きさで鳴る |
| b1 の間のノイズ | 止まる。HH と SD から雑音が消える | 同じ | 鳴り続ける |
| b3 の間の AM | 128 標本で一周するのこぎり波 | 210 標本の三角波 | 210 標本の三角波 |
| b3 の間のビブラート | 高さのずれが 0（速すぎて平均になる） | 同じ | 同じ |
| b3 の間の EG、D2 = 0 | 速さ 47 以下は止まり、48 は普段と同じ、49〜51 は 48 の 2 倍 | 同じ | 普段と同じ |
| b3 の間の EG、D2 = 1 | 速さ 43 以下は止まり、44 以上は全部 48 と同じ | 同じ | 普段と同じ |
| b3 を下ろした後、EG の段が動くまで（速さの小さい音） | 約 42 ms の倍数。21 回のうち 7 回ほどは 5〜20 ms ずれる | 38〜41 ms（下の注） | 揃わない |
| b1 と b3 を両方立てたときの AM | 止まる | 同じ | 同じ |
| ビブラートの端数と桁上がり | 端数は捨てる。10 ビットを超えた桁は残る | 同じ | 同じ |
| いちばん低いオクターブ | 下の 1 ビットは、倍率を掛ける前に落ちる | 同じ | 倍率を掛けた後に落ちる（倍率 2 以上のビブラートの深さが違う） |

- のこぎり波の向きは、b3 を立てる直前の AM で変わる。減衰量が上がる途中（1.30 周目）で立てると、35 回のうち 31 回は「上がって急に戻る」、4 回は
  「下がって急に戻る」。下がる途中（1.65 周目）では 14 回とも後者。下ろした直後の AM の向きは、49 回とも b3 の間の向きと同じ。向きの見直しが、
  普段の LFO の段（64 標本に 1 回）でだけ起きる形なら、全部がこのとおりになる
- D2 は、最後にチップへ書いた値の b2。番地を書いたバイトも含む。`0Fh` という番地は b2 が 1 なので、b3 を下ろすとき、番地を書いてからデータを書くまでの
  間だけタイマーに 1 が入る。下ろした後の段のずれは、これで説明が付く（1 標本を 18 に割った時刻で書き込みを入れた Nuked-OPLL の描画が、
  実チップと同じ散り方になる）。`pgref/opllsim.c` は書き込みを標本の頭に揃えるので、ずれが出ない
- 02h を下ろした後のノイズの列は、21 組のうち 1 組だけが録音どうしで揃う（相関 0.95。ほかは 0.10〜0.15）。下ろす時刻が 1 標本の中のどこかで列が変わる
- 直す前と後の ymfm の値は、ymfm-fix の `doc/fork/plan.md` の §1.10 と §1.11

## OPL 系のビブラートとテストレジスタの試験

`CHIP` は `y8950`・`opl2`（YM3812）・`opl3`（YMF262）・`opl`（YM3526）・`opl4`（YMF278B の FM 部）。区間の中身と測り方は、それぞれの先頭の説明にある。

```powershell
# 実機に送る。走らせる前に利用者に一声かける。1 本 13〜18 秒
py oplvib.py take opl3 <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 2 --takes 3
py opllow.py take opl3 <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 2 --takes 3
py opltest.py take opl3 <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 2 --takes 3
py oplvib.py tally opl3 <DIR>
```

実チップの答え（2026-12-29、RE1 のマザーの `RE1-Y8950`・`RE1-YM3812_3526`（YM3812）・`RE1-YMF262-M` を 1 個ずつ、曲ごとに 3 本ずつ。遅れで外した
区間 0）。`opl` と `opl4` は鳴らしていない（**未検証**）。ビブラートと低いオクターブは、3 つとも同じ：

- ビブラートが F ナンバーに足す値は、端数を捨てた整数。F ナンバーの上位 3 ビットが 1 で BDh の b6 が 0 なら、ビブラートは掛からない
- 足した値が 10 ビットを超えても、0 の側へ折り返さない（F ナンバー 1019 に 7 を足す段で、そのまま高くなる）
- いちばん低いオクターブの奇数の F ナンバーは、1 つ下の偶数と同じ高さになる（倍率 0.5 では、その 1 つ上のオクターブの奇数も）

テストレジスタ（01h）は、チップで分かれる：

| ビット | Y8950 | YM3812 | YMF262 |
|---|---|---|---|
| b0 | 最大の大きさになり、AM も消える。鳴らしていない CH9 は鳴らない | 同じ | 最大の大きさになり、AM も消える。鳴らしていない CH9 も鳴り出す |
| b1 | 何も起きない | 同じ | LFO が止まり、戻すと頭から |
| b2 | 音が止まる | 同じ | 同じ |
| b3 | LFO が速くなり、音の両脇 237Hz に成分が出る。減衰は続く | 同じ | 何も起きない |
| b4 | 何も起きない | 同じ | 全オペレータの減衰量が 0 に戻り続け（鳴らしていない CH9 も鳴り出し、減衰しない）、LFO も速くなる。戻すと、鳴り始めと同じ大きさから減衰し直す |
| b5・b6 | 何も起きない | 同じ（b5 は波形を選ぶ許可） | 何も起きない |
| b7 | LFO が止まり、戻すと頭から | 同じ | 何も起きない |

ymfm-fix `5223e0c` の描画は、`oplvib.py` と `opllow.py` の判定が 3 つのチップとも実チップと同じ。01h は、b2 のほかを見ない。

## ハイハットとシンバルの位相の試験

リズムのハイハットとシンバルは、2 つのオペレータの位相（ハイハットの h、シンバルの t）のビットから作った 1 ビットで、2 つの位相の間を行き来する。音程をごく低くすると、
その 1 ビットが方形波として録れるので、h の b2・b3・b7 と t の b3・b5 の 32 通りの組ごとの向きを、録音から直に読む。測り方は `rhyphase.py` の先頭の説明にある。
`CHIP` は `y8950`・`opl2`（YM3812）・`opl3`（YMF262）・`opl`（YM3526）・`opl4`（YMF278B の FM 部）・`opll`・`opll2`。

```powershell
# 実機に送る。走らせる前に利用者に一声かける。1 本 2〜10 秒
py rhyphase.py take opl3 <DIR> --port "RE1:<デスクリプション>" --device <名前> --slot 2 --takes 3
py rhyphase.py tally opl3 <DIR>
py rhyphase.py model opl3 <DIR>\ymfmsim.exe <DIR> --takes 3
```

実チップの答え（2026-12-29、RE1 のマザーの `RE1-Y8950`・`RE1-YM3812_3526`（YM3812）・`RE1-YMF262-M`・`RE1-YM2413` を 1 個ずつ、3 本ずつ。Y8950 の 1 本の
1 区間だけ、書き込みの遅れで外した）。ほかのチップは鳴らしていない（**未検証**）：

- 1 ビットの式は、4 つとも `(h2 ^ h7) | (h3 ^ t5) | (t3 ^ t5)`。32 通りの全部が合う
- シンバルの 2 つの位相は、Y8950・YM3812・YM2413 が 100h と 300h（正弦波の頂点）、YMF262 が 80h と 280h（3 dB 小さい）。YMF262 は NEW が 0 でも 1 でも同じ
- OPLL の h は、チャンネル 8 の 1 つ目のオペレータ（ハイハット）の位相

集計は行列の計算が多い。何本も並べて走らせるときは、環境変数 `OMP_NUM_THREADS` を 1 にする（しないと互いに詰まる。1 本ずつなら 1 本 20 秒ほど）。

「1 の高さ − 0 の高さ」の符号は、TOM の鳴り始めの位相から決めた録音の極性による。TOM の鳴り始めが ±90 度に近い録音では、符号が裏返ることがある。

ymfm-fix `eb391bc` の描画は、OPL 系も OPLL も実チップと同じ表になる。上流の ymfm（`7c14828`）は、OPL 系では 32 通りのうち 4 つを外し、OPLL では h をバスドラムの
オペレータから取るので、表が読めない。

## OPNA の SSG-EG の試験

SSG-EG の 2 つの振る舞いで、ymfm と Nuked-OPN2 が分かれる所を YM2608 で鳴らす（`patches/opnassgeg.json`。値と区間の作りは
`mkssgeg.py` の先頭の説明）。どちらも CH1 の S4 だけを鳴らす。

- H（反転して保持するモード、SSG-EG 0Dh）：50ms 鳴らして 20ms 離すのを 100 回。減衰で 0dB まで上った後の保持が、鳴り続けるか
  消えるかを音符ごとに数える。ymfm は全部鳴り、Nuked-OPN2 は一部が消える（上流の issue 49）
- W（鳴っている途中の書き換え）：SSG-EG を前の値にしてキーオンし、200ms 後にレジスタだけを書き換えて 300ms 鳴らす。のこぎりの
  包絡の向きが書き換えで裏返るか（Nuked-OPN2）、変わらないか（ymfm）を見る。4 通りで、最後は書き換えない対照（上流の issue 50）

```powershell
py mkssgeg.py   # パッチを作り直すときだけ
py mkhw.py <RUN_DIR> --port COMn --interface SPFM_TOWER --chip OPNA --test OPNASSGEG
# いつもどおり鳴らして録る。判定は ssgeg.py
py ssgeg.py patches\opnassgeg.json <録音.wav> [<録音2.wav> ...]
```

`ssgeg.py` は、H の音符の数と、鳴る・消える・? の数、消えた音符の番号を出す。W は区間ごとに、書き換えの前（A）と後（B）の
のこぎりの向き（上り・下り・?）と上りの割合、3 つの見込み（A、ymfm の B、Nuked-OPN2 の B）、B の判定（`ymfm`・`nuked`・`both`・
`neither`）を出す。数え方と閾値は `ssgeg.py` の先頭の説明。

判定の道具を変えたら、描画で確かめ直す。描画は ymfm-fix（このリポジトリの隣に置く）の `doc/fork/tests/` の `ssgeg_eg_cmp`
（ymfm の ym2612 と Nuked-OPN2 を同じ書き込みで回して WAV を書く）で作る（組み方は ymfm-fix の `doc/fork/tests/README.md`。
Nuked-OPN2 は LGPL なので、このリポジトリには入れない）。作業用のディレクトリで：

```
py opzref\timeline.py patches\opnassgeg.json <DIR>\tl.txt
py <ymfm-fix>\doc\fork\tests\ssgeg\tl2writes.py <DIR>\tl.txt <DIR>\writes.txt
<DIR>\ssgeg_eg_cmp.exe <DIR>\writes.txt 0 32 - 0 0 <DIR>\r     # r_ymfm.wav と r_nuked.wav を書く。書き込みの間隔は 32 周期
py ssgeg.py patches\opnassgeg.json <DIR>\r_ymfm.wav <DIR>\r_nuked.wav --offline
```

確かめたこと（2026-12-06）：
- 判別力：ymfm（ymfm-fix の `main`、`3d4cca6`）の描画は、H が 100 音符とも鳴り、W1〜W3 が `ymfm`、W4 が `both`。Nuked-OPN2
  （`335747d`）の描画は、H が 25 音符消え（評価の、上流の issue 49 の vgm では 121 回中 24〜29 回）、W1〜W3 が `nuked`、W4 が `both`。
  W の上りの割合は、下りで 0.01〜0.07、上りで 0.93〜0.95
- 描画は YM2612 のもの（Nuked-OPN2 と ymfm の ym2612）で、クロックだけ 8000000 Hz にしている。ymfm は YM2608 と YM2612 の FM を同じ
  コードで扱う。実チップの YM2608 の SSG-EG が YM2612 と同じかは**推測**（同じ OPN 系の EG という一般的な理解）
- 実機の OPNA（SPFM FM の塔の YM2608、3 回）：H は 3 回とも 100 音符を拾い、消える音符が 32・22・23（どの音符かは回ごとに違う）。
  W は 3 回とも W1〜W3 が `nuked`、W4 が `both`（上りの割合は、下りで 0.00〜0.08、上りで 0.90〜0.94）。どちらも Nuked-OPN2 の側で、
  今の ymfm とは違う。塔の書き込みは 1 件 5.2〜5.6ms で、W の A の頭は MARK からの見込みより 150〜670ms 遅れた

## OPL4 の AWM のビブラートと EG の試験

AWM（YMF278B の PCM 部）の、ビブラートの振れの大きさと、減衰の速さを測る（`patches/opl4vibeg.json`。値と区間の作りは
`mkopl4vibeg.py` の先頭の説明）。どの区間も、内蔵の波形 ROM の矩形波（波形 207）を CH0 で鳴らす。

- P・V（ビブラート）：深さ 7・LFO の速さ 1 の振れを、同じ音程でビブラート無しの P に対するセントで測る。F-number 0 と 200h を、
  Octave +3・+1・-1 で鳴らす。振れの大きさ（F-number の単位で ±24・±48・±60）と、F-number に足すのか比例するのかを見る
- VR（LFO のリセット）：Octave -1 の V と同じ設定で、68h の bit5 を立てたまま鳴らす。振れが消えれば、立っている間 LFO が
  止まる（openMSX の形）。V と同じに振れれば、止まらない（ymfm の形）
- E（減衰）：D2R 4 と 8 の速さ。EG が 2 サンプルに 1 回進むなら 8.1 と 129dB/s、毎サンプルなら 16.2 と 258dB/s
- D・S（DAMP）：D1R の段（D。対照）と D2R の段（S）で DAMP を書き、-12dB までの速さを見る。遅い段を通れば 5.8ms、通らなければ
  0.7ms

```powershell
py mkopl4vibeg.py   # パッチを作り直すときだけ
py mkhw.py <RUN_DIR> --port COMn --cartridge MSE+MoonSound --test OPL4VIBEG
# いつもどおり鳴らして録る（約 43 秒。録音は MoonSound のライン出力から）。判定は opl4vibeg.py
py opl4vibeg.py patches\opl4vibeg.json <録音.wav> [<録音2.wav> ...]
```

`opl4vibeg.py` は、区間ごとの測定値と、合った候補の名前を出し、最後に群ごとの答えを 6 行で出す。候補の名前と閾値は
`opl4vibeg.py` の先頭の説明。どの候補にも合わなければ「?」になるので、そのときは区間ごとの測定値を読む。
録音の山は -3.8〜-5.9dBFS で、飽和は無い（**確認済み**：3 回。MSXBlaster のライン出力から CUBILUX のライン）。

F-number 200h の答えの `bit9 60` は、段の大きさを F-number の bit9 で 1.5 倍して切り捨てる形（60 が 88 になる）。実チップの形
（**確認済み**：段ごとの値は下の「OPL4 の AWM のビブラートの段の試験」で測った）。`prop 60` は 90 で、2% しか違わない。どちらかを
F-number のほかの値で確かめるには `OPL4VIBSTEP` を使う。

この試験のパッチは、次の 2 つを守る。破ると、ビブラートや EG の設定が効かないまま音だけは鳴る。
- 波形番号（08h〜）を書いたら待つ。チップが音色のヘッダを読んで 80h・98h・B0h・C8h・E0h を上書きするため（約 300us 後。
  openMSX の `YMF278.cc` の注記）。波形番号だけを書く 20ms の区間を、音の区間の前に置いてある
- VR のほかは、キーオンの書き込みで 68h の bit5（LFO のリセット）を 0 にする。1 の間は LFO が止まる（実チップ。VR で測った）。
  ymfm-fix の `ed07aa9` より前の ymfm はキーオンの瞬間にだけ見るので、その描画ではこの誤りに気づけない

判定の道具を変えたら、模型と描画の両方で確かめ直す。ymfm-fix の `ed07aa9` より前の ymfm は小さな振れしか出さないので、±24・±48・±60 の判別は模型で見る。

```
py opl4vibegsim.py --check <DIR>                    # 答えを変えた 11 組と、パッチを壊した 2 組。NG の数が 0 であること
py control.py <DIR> --only OPL4VIBEG --pcm-catalog <PCM のカタログ> --out <DIR2>
py opl4vibeg.py patches\opl4vibeg.json <DIR>\out\YMFMEngine_OPL4VIBEG.wav --offline
```

確かめたこと（2026-12-21）：
- 模型（`opl4vibegsim.py`）：振れ 3 通り × 足し算・比例、60 の bit9、EG の 1 倍・2 倍、DAMP の選び方 2 通り、LFO のリセットの効き方 2 通り、書き込み 1 件 5ms、途中の 250ms の
  引っかかりで、答えが模型に入れた値と合う。上の 2 つを破ったパッチでは、振れが `none` になる
- 判別力：ymfm-fix の `8205be6`（EG の直しの前）の描画は `2x`、D が `slow2x`、S が `fast`。`3014b4b`（後）は `1x`、`slow`、`fast`。
  ビブラートはどちらも、VR も含めて `oct`（直す前の ymfm の足し方。Octave -1 で ±3 セント）。この 2 つの
  描画は、同じ番号に同じ周期の矩形波を入れた代用の像で行った
- 本物の YRW801 の像：YMEngine の `e82b7ec` の描画（`control.py`）は、`8205be6` と同じ答え。ymfm-fix の `70cca37` を直接回した描画は、
  実機と同じ答え。YMEngine `e205dc1` を通した描画（2026-12-22）も同じ。P の区間の大きさの揺れは 0.13dB 以内
- 実機：3 回とも、全部の群で同じ答えになった（`60`、`bit9 60`、`none`、`1x`、`slow`、`slow`。`plan.md` の経緯の 2026-12-21）

## OPL4 の AWM のビブラートの段の試験

AWM のビブラートは、1 周 64 段の階段で動く。その段ごとの値（F-number に足す量）と、LFO のリセット（68h の bit5）の効き方を
測る（`patches/opl4vibstep.json`。音の作りは `mkopl4vibstep.py` の先頭の説明）。`OPL4VIBEG` は振れの両端だけを見る試験で、
深さ 1〜6 と、F-number のどのビットが効くかは、この試験で見る。

- steps（段の値）：LFO のいちばん遅い速さ（1 段が約 93ms）で鳴らし、段ごとの周波数を読む。深さ 7 は F-number 7 通り、深さ 1〜6 は
  3 通り。深さ 7・4・3 は 1 周の全部も鳴らす
- mid・rekey・early（LFO の位相）：鳴っている途中で bit5 を立てて下ろす、bit5 を触らずに鳴らし直す、bit5 を下ろしてから間を
  空けてキーオンする
- am（トレモロ）：bit5 を立てている間、トレモロも止まるか

```powershell
py mkopl4vibstep.py   # パッチを作り直すときだけ
py mkhw.py <RUN_DIR> --port COMn --cartridge MSE+MoonSound --test OPL4VIBSTEP
# いつもどおり鳴らして録る（約 76 秒。録音は MoonSound のライン出力から）。判定は opl4vibstep.py
py opl4vibstep.py patches\opl4vibstep.json <録音.wav> [<録音2.wav> ...]
```

`opl4vibstep.py` は、音ごとの測定値と、式ごとに合わない段の数を出し、最後に 6 つの答えを出す。答えの名前と閾値は
`opl4vibstep.py` の先頭の説明。音は無音で区切って拾うので、途中で音が欠けた録音では、答えを出さずに止まる。

| 答え | 実チップ | openMSX の形 |
|---|---|---|
| 段の値の式 | `chip` | `openmsx` |
| LFO の刻みの時計 | `free` | `reset` |
| 鳴っている途中の LFO のリセット | `stop/zero` | `stop/zero` |
| 鳴らし直した音の LFO | `run` | `run` |
| リセットを下ろした後の LFO | `run` | `run` |
| リセットの間のトレモロ | `stop` | `stop` |

実チップの列は録音から測った値（**確認済み**。下の「確かめたこと」）。openMSX の列は、`YMF278.cc` の式と LFO の扱いを模型に入れたときの
答えで、openMSX の音を録ったものではない（**未検証**）。

時計の `free` は、bit5 が LFO の位置を 0 に戻すだけで、位置を進める時計（速さ 0 で 1023.75 サンプルに 1 回。4 回で 1 段）を止めも
揃えもしない、という意味。そのため、音の頭の段 0 は、音ごとに 0〜23ms だけ短い（出力の「先行」）。段の値を読むときは、音の頭から
数えた固定の窓を使わず、段の境目を録音から探す。固定の窓では次の段が混ざる。

この試験のパッチも、`OPL4VIBEG` の節の 2 つ（波形番号の後に待つ、キーオンで bit5 を 0 にする）を守る。加えて、bit5 は音の 20ms 前に
立てておく。オフライン描画は同じ時刻に並んだ書き込みの間に 1 サンプルも進めないので、音の頭で立ててすぐ下ろすと、ymfm-fix の
`6f5dd9f` より前の ymfm はリセットを見落とし、LFO が前の音の続きから進む。音は Octave 0 で鳴らす。
Octave が高いと、矩形波の高次の倍音が 44.1kHz で折り返して基音のそばに来るため、段の値の読みが濁る。

判定の道具を変えたら、模型と描画の両方で確かめ直す。

```
py opl4vibstepsim.py <DIR>      # 答えを変えた 17 組と、パッチを壊した 3 組。NG の数が 0 であること。--only 番号 で一部だけ
py control.py <DIR> --only OPL4VIBSTEP --pcm-catalog <PCM のカタログ> --out <DIR2>
py opl4vibstep.py patches\opl4vibstep.json <DIR>\out\YMFMEngine_OPL4VIBSTEP.wav
```

`control.py` は、描いた後の測定に数分かかる（区間が多く、位置合わせの候補が増えるため）。判定に使うのは `out` の WAV だけなので、
測定の終わりは待たなくてよい。

確かめたこと（2026-12-21）：
- 模型（`opl4vibstepsim.py`）：段の値の式 4 通り、時計 2 通り、リセットの効き方 4 通り、鳴らし直しの 3 通りで、答えが模型に入れた値と合う。
  624 段のうち、深さ 4 の段だけを 1 か所 1 ずらした録音では、式の答えが「?」になる。途中の 250ms の引っかかりでは、その音の答えだけが
  「?」になる
- 判別力：ymfm-fix の `21c1be3`（直しの前）を直接回した描画は、段の値も LFO も「?」で、トレモロは `run`。`70cca37`（後）は
  `chip`、`reset`、`stop/zero`、`run`、`run`、`stop` で、時計のほかは実チップと同じ。YMEngine `e205dc1`（ymfm-fix `70cca37`）を通した描画
  （FMEngineTest と FitomEmuIF の経路。2026-12-22）も同じ答え。像は本物の YRW801
- 実機：このパッチを通しで鳴らした録音は、まだ無い（**未検証**）。bit5 を音の 20ms 前にも立てることのほかは同じ書き込みを、
  2 つの譜面に分けて録ったものを 2 回ずつつなぐと、2 回とも表の実チップの列になり、段の値の整数からの外れは最大 0.05

## 耳で聞き比べる

`compare.py` が見るのは、基音の周波数・大きさ・定位と、打楽器の音量だけで、音色は比べない。音色は、録音と対照を
区間ごとに「対照 → 実測」の順に並べた WAV で聞く。

```
py listen.py take1.wav --label MSE_OPLL_take1    # 既定：OPLL、DSAemuEngine、出力先 control_wav/
```

`control_wav/`（git 非追跡）に、対照（`DSAemuEngine_OPLL.wav`）、録音の再生部分（`MSE_OPLL_take1.wav`）、
聞き比べ（`AB_MSE_OPLL_take1_vs_DSAemuEngine.wav` と、区間の一覧の `.txt`）を書く。

- 対照は FitomEmuIF のオフライン描画で作る。FitomEmuIF.dll が `HWPlugin_InitOffline` を持つ版でないと、描画が
  飛ばされて失敗する。エンジンは 1 つだけ描く（`--engine`。`targets.py` の対照のエンジンから選ぶ）。`--chip` は試験の名前で、
  `OPL4AWM` には `--pcm-catalog` も要る（`control.py` と同じ）
- 聞き比べでは、実測の利得を、音程のある区間の基音の大きさの差の中央値で対照に合わせる。音色の違いは揃えない。
  全体を −6dBFS に揃えるので、聞く前に再生音量を下げておく
- 録音の再生部分には、電源を入れたときの衝撃音が頭に入ることがある
- 聴感は、聞く人の聴力と再生系の帯域に依る。高域の違いを拾える保証が無いので、判定の根拠には使わない。音色は
  `compare.py` も比べていない（基音と倍音 h2〜h5 まで）ので、高域は測定でも未確認
- 確認済み：MSE 単体の OPLL の録音 1 回と DSAemuEngine で、MSE+FS-CA1 の Y8950 の録音 1 回と DSAemuEngine・YMFMEngine で
  通した（描いた対照は `control/` の CSV と同じ値）。ほかのチップとエンジンは未検証

## 高域を帯域で比べる

`compare.py` は基音と倍音 h2〜h5 までしか比べない。それより上は、帯域ごとの大きさの表で見る。

```
py bands.py --control control_wav/DSAemuEngine_OPLL.wav take1.wav take2.wav take3.wav
```

- 区間ごとに 1/3 オクターブ帯域（250Hz〜20kHz）の大きさを出し、録音の利得を引いて対照と比べる。帯域ごとに、差
  （実測 − 対照）の中央値と範囲、回ごとの幅を出す。|中央値| が 6dB 以上の帯域に `!` を付ける（目安で、判定ではない）
- 録音の雑音の床から 10dB 上がらない帯域は使わない。実機のアナログ段の帯域は引いていない
- 対照の WAV は `listen.py` が `control_wav/` に描く
- 確認済み：MSE 単体の OPLL の録音 3 回と、MSE+FM-PAC の OPLL の録音 3 回（先頭の空きを 3000ms に延ばしたもの）を、DSAemuEngine で通した。
  MSE+FS-CA1 の Y8950 の録音 3 回（同じく 3000ms）を、DSAemuEngine と YMFMEngine で通した。録音に合成した音を足したコピーで、その帯域だけに
  差が出ることを見た。ほかのチップとエンジンは未検証

## 実機を使うときの注意

- 実機で走らせる前、ポートに何かを送る前に、利用者に一声かける
- MGA に break を送らない。MGA の試作機が応答しなくなったことがある
- MGA 以外のシリアルポートには送らない（`fitom_hw.dll` は、VID:PID が MGA のポートだけを開く）
- 試験のプロファイルには `port` を必ず書く。省くと、プラグインが VID:PID で MGA を探して電源を入れにいく
