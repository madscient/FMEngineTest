# 実チップの試験：決めたこと・未決事項・経緯

この文書は、`dev/hwtest/` の道具で決めたこと、見送った案、未決事項、経緯を持つ。手順は `README.md`。
読者は、実機の試験をする開発者と AI。新しい測定の記録は、この文書に書く。

## 確度

- **確認済み** — 動かして確かめた。何でどう確かめたかを添える
- **未検証** — 作ったが、動かして確かめていない
- **推測** — 根拠を一行添える

## 過去の記録

2026-11-30 より前の決めたこと・見つけたこと・経緯は、FitomHwIF（非公開）の `dev/plan.md`（`7afb26c`）の
「MSXGCA の実機の試験」「SPFM の仕様との照合」「RE1・RE4・SPFM Light のモジュール定義」「OPZ（YM2414）の実チップの試験」にある。
道具の作りについてそこで決めたことは、この文書で変えるまで続く。そこの未決事項のうち、この道具で続けるものは下の「未決事項」に
写した（文は写しで、2026-11-30 には測り直していない）。

## 決めたこと

1. **道具は FMEngineTest の `dev/hwtest/` に置く**（利用者、2026-11-30）。FitomHwIF の `dev/hwtest/` の追跡ファイル 131 本を、
   手を入れずに写してから（`40a85ed`）直した。git の履歴は FitomHwIF に残る。移す理由（利用者、2026-11-17）：道具が、
   FitomHwIF のプラグインの確かめの外の測定（エミュレータのコアの振る舞いを実チップで確かめるもの）に使われるようになった。
   FMEngineTest は、同じパッチを実チップのプラグインとエミュレータのプラグインで鳴らす要の位置にあり、元のパッチ（`src/patches/`）も
   ここにある。道具と手順は公開してよい（利用者、2026-11-17）。「エミュレータのコアの振る舞い」は、記録の言葉では emu2212 の
   SCC のミラー、jtopl の EG とチャンネルの音量。
   置き場の名前を元と同じにしたので、過去の記録に出てくるパス（`dev/hwtest/mkhw.py` など）は、このリポジトリの中を指す。隣の
   リポジトリを指す既定のパス（`Path(__file__).resolve().parents[2]` の下）は、深さが同じなので変わらない。
   前提：FMEngineTest が公開・MIT のままであること。変える値段：`.gitignore`、`CLAUDE.md`、`README.md`（このリポジトリの）、
   `dev/hwtest/README.md` の手順の例、この文書
2. **新しい測定の記録はこの文書に書く**（利用者、2026-11-30）。`docs/CHANGELOG.md` は FmEngineApi とアプリケーションの経緯のまま
   にする
3. **`dev/hwtest/README.md` は過去の記録を指さず、手順が依っている事実を写す。過去の記録の出所は、この文書の「過去の記録」の
   1 か所に書く**（利用者、2026-11-30）。FitomHwIF は非公開だが、名前は公開の文書に出してよい（利用者、2026-11-30。FitomHwIF の
   セッションで答えたもの。FitomHwIF `7492d51` の `dev/plan.md` の「公開の予定」）。名前は FITOM_X の公開のヘッダ（`IHWPlugin.h`）
   にも出ている
4. **`mkhw.py` は、FitomHwIF のリポジトリの場所を `--plugin-repo` で受ける**（省くと `--repos` の下の `FitomHwIF`）。
   `fitom_hw.dll` は `--plugin-dir`（省くと `--plugin-repo` の `build/Release`）。`FMEngineTest.exe` は、このリポジトリの
   `build/bin/Release` から取る。カタログ（`msxgca_cartridges.json`・`rebirth_modules.json`・`chip_waits.json`）と DLL の古さの
   検査は、`--plugin-repo` のものと比べる
5. **試験用のパッチの出所の文から「FitomHwIF の」を外し、`mkpatches.py` の出所は `src/patches/` を最後に変えたコミットにする**
   （2026-11-30。道具の中のことなので私が決めた）。理由：同じリポジトリでは、HEAD が道具の変更でも進み、出所の文が意味なく
   変わる。`mkpatches.py` は引数を取らず、このリポジトリの `src/patches/` から作る
6. **openMSX_Y8960 の `doc/fork/y8960/level/` は移さない。openMSX_Y8960 の側で、`dev/hwtest` を指す所をこのリポジトリに向け直す**
   （利用者、2026-11-30）。FitomHwIF の記録（「MSXGCA の実機の試験」の決めたことの 18）では移す対象に入れていたのを覆す。
   中を見ると（2026-11-30。確認済み：`git ls-files` と各ファイルの頭と import の行を読んだ。中身の動きは追っていない）、69 本
   （直下 23 本、`rhythm-ws/` 46 本）は次のとおり：
   - openMSX と実機を同じ音列で比べる較正（10 本。`tones.txt`・`tones.tcl`・`tone-levels.py` など）。openMSX_Y8960 自身の確かめ。
     `tones.tcl` は openMSX の中で走り、`tone-levels.py` は openMSX_Y8960 の `share/extensions/HRA_Y8960.xml` を読む
   - 録音と再生（2 本。`tones-mga.ps1`・`rhythm-ws/take.ps1`）。較正も、このリポジトリの実機の録音も使う
   - カートリッジを 1 命令ずつ叩く探査（5 本）、汎用の解析の小道具（6 本）、回路の計算（1 本）
   - `rhythm-ws/` のリズムの測定（35 本）。実チップの測定で、`mkhw.py` が作業用のディレクトリに書いたパッチを書き換える
   - GPL のコードを含む `rhymodel.py` と、それを直接（8 本）か間接（`anacyws.py`）に import する 9 本（10 本）。そのうち 5 本が
     import する `anaws.py` を、リズムの測定の 9 本も import する
   理由：較正は openMSX_Y8960 自身の確かめで、録音の道具はその較正も使う。リズムの測定は GPL に絡むものと `anaws.py` を
   共有していて、分けると片方に写しが要る。openMSX_Y8960 の文書は `level/` を 128 か所指す。前提：`level/` の道具が、
   このリポジトリの `dev/hwtest` を隣のリポジトリとして使う形のままでよいこと。録音の道具は、`mkhw.py` が openMSX_Y8960 の
   `doc/fork/y8960/level/tones-mga.ps1` を隣のリポジトリとして指す（素性だけを書き、写さない）

### 見送った案

- **過去の決めたことを、この文書に全部写す案。** FitomHwIF の記録はプラグインの確かめとチップの測定が混ざっていて、読み分ける
  手間が大きい（同じ記録の決めたことの 18 でも見送った）。公開の範囲に入れる前に読み直す量も大きい。出所を示すだけにした
- **置き場を `tools/hwtest/` か `scripts/hwtest/` にする案。** 過去の記録のパスが通らなくなる（利用者が `dev/hwtest/` を選んだ）
- **測定の記録を `docs/CHANGELOG.md` に書く案。** FmEngineApi の経緯と測定の記録が混ざる（利用者が新しい文書を選んだ）
- **openMSX_Y8960 の `level/` を、記録どおり一緒に移す案。** 上の 6
- **`adpcmrb.ps1`・`sccprobe.ps1` の `-Port` の既定値（`COM3`）を外し、必須の引数にする案。** 利用者が今のままでよいとした
  （2026-11-30）

## 未決事項

### チップの測定と道具

- **OPZ の次の試験の候補**（まだ作っていない）：00h〜07h、波形（40h〜5Fh の裏）、EG のシフト・リバーブ（C0h〜DFh の裏）、第 2 の
  LFO、ノイズ、30h の bit1-0 の音程の量、EG の割り込み。固定周波数・FINE・DT2 は `OPZFREQ` で、FINE の項の回り込みは `OPZFINE` で測る
- **OPL2EX の打楽器が対照より低い理由。** Y8960 の OPL2EX と YM3812 を同じ対照（OPL2EX）で測ると、BD は両方とも同じだけ低い
  （Y8960 の問題ではない）。SD・CY・HH は Y8960 が YM3812 より 1.2・2.8・4.5dB 低く、低さが音の高さの順に並ぶ。Y8960 の出口の
  ローパスという利用者の見立てと形が合う（推測：録音の経路が違う。Y8960 は自分の出力、YM3812 は台の出力）。決め手は、2 つの
  録音の高域を `bands.py` で並べること
- **`control.py --out` は、エンジンの DLL がそのリポジトリの HEAD より古くても止まらない。** `binaries.txt` には HEAD が書かれる
  （`mkhw.py` の古さの検査に当たるものが無い）。対照を `control/` に足すときは、組み直してから描く
- **`control.py` に、`control/` に在る対照だけを描き直す指定が無い。** `--only` を外すと、対照を置いていない試験（`OPZKEY` など）の
  ものも `control/` に書き、`Y8950ADPCM` の像も要る。`--only` だけでは、実行物が替わっていると止まる（コードの読み）。2026-12-14 は、
  `--only` に試験を並べて `--out` で描き、写した
- **雑音の床を取る区間を、`SPON` の後の空白に限るか（`notes.py`）。** 今は最初の音の直前 3 秒で、電源の待ちが 0 だと床が `SPON`
  の前の値になって楽観的になる。直しても `control/` の CSV には影響しない（対照は録音ではない）が、`checkjudge.py` の模型
  （`SPON` の前後の違いを持たない）と README の説明に及ぶ
- **録音の道具の置き場。** 録音は openMSX_Y8960 の `doc/fork/y8960/level/tones-mga.ps1` の `-RecordOnly` で録ってきた。
  → 決めた（2026-11-30）：openMSX_Y8960 に置いたまま、隣のリポジトリとして使う（決めたことの 6）

- **`OPNASSGEG` の描画での確かめ直しに、どの版の ymfm を使うか。** README の手順は、隣に置いた ymfm-fix で組んだ `ssgeg_eg_cmp` の
  描画を、ymfm の側（H は全部鳴る、W は向きが変わらない）の見本にする。ymfm-fix は `81740aa` で SSG-EG を Nuked-OPN2 の振る舞いに
  合わせたので、今の版で組むと 2 つの描画が同じ側になるはず（ymfm-fix の README と差分を読んだ。組んで描いてはいない）。README に
  書いてある判別力は `3d4cca6`（直す前）のもの。決めるには、今の版と `3d4cca6` で描いて `ssgeg.py` に通す
- **OPL2EX と OPLLEX の BD の区間に、前の旋律の余韻が混じる。** リズムに切り替わると、CH7〜CH9 のスロットの余韻が打楽器として
  鳴る。OPL2EX は、注記の CH8（587Hz。0 から数える）のキャリアの余韻が CY として出る。OPLLEX は、注記の CH8（Organ。1 から
  数える）のモジュレータが HH として出る（どちらも DSAemuEngine での確かめ。経緯の 2026-12-14「対照を全部描き直した」）。実機でも
  同じように鳴るかは確かめていない。BD だけを比べるなら、OPL2EX は前の休みを延ばし、OPLLEX は CH8 の音色を SL = 0 のスロットの
  無いものに替える（OPLLEX は、休みを延ばしても余韻が消えない）

### 元のパッチ（`src/patches/`）について見つけたこと

試験用のパッチは、どれも `mkpatches.py` か専用の道具で避けてある。元のパッチは直していない。

- `opna.json` のクロック（7987200 Hz）が、MSXGCA の Makoto の定義（8000000 Hz）と違う。試験用は 8000000 Hz にしてある
- `opl4.json` の初期化の 104h = 07h は、bank0 の 3 組だけを 4OP にする。注記では bank1 の CH9〜11 も 4OP だが、2OP で鳴る。
  YMFM では、初期化と同じ時刻に書いた CH0 がほぼ無音になる（試験用は頭に 200ms 空ける）
- `y8950.json` のリズムで、BD の init が SD・HH の音程を決める ch7（A7h/B7h）と、TT・CY の音程を決める ch8（A8h/B8h）を 0 にして
  いる。実機（`MSE+FS-CA1`）でも SD・TT・CY が鳴らなかった。このためという見立ては推測（レジスタの読み。値を変えて鳴らしていない）
- OPNA の FM、OPL4、Y8950 は、`rest_ms`（200ms）の間に 20dB 下がらず、余韻が次の区間に残る
- OPN 系（`opn.json`・`opn2.json`・`opna.json`・`opnb.json`）の FM の音色は SL/RR が 11h（RR = 1）で、キーオフの後も音がほとんど
  下がらない。試験用の `OPN_8M`・`OPN_4M`・`OPN2_8M` は RR を 15 にしてある
- `opn.json` の SSG の注記の周波数は、「クロック / (32 × TP)」の半分。試験用の `OPN_8M`・`OPN_4M` は書き直してある

### プラグインの側で開いていて、ここの道具で調べるもの

直すのはプラグイン（FitomHwIF）の側。記録は「過去の記録」の出所にある。

- **Y8950 の ADPCM の像が再生で化ける**（`MSE+AudioWave`）。音程が注記の 1.15〜1.45 倍になる。読み戻しで、抜けは RAM に書く側で
  起きる。保留中。再開は、`MSE+FS-CA1` で `adpcmrb.ps1` の読み戻しから
- **SPFM Light の `RE1-Y8950` の ADPCM が鳴らない。** 保留中。2026-12-20 に、RE1-MB00 のマザーの `RE1-Y8950` では同じ試験
  （`Y8950ADPCM`）が鳴って対照と合った（経緯）。11-14 と同じモジュール（利用者の情報）なので、モジュールとプラグインの転送の
  手順は動いていて、台の側（台のファームか、プラグインの SPFM Light の経路）に絞れる
- **実チップの Y8950 で、プラグインの ADPCM の転送の手順が通るか** → RE1-MB00 のマザーで通った（2026-12-20。8192 バイトの像。
  経緯）。MGA の `MSE+AudioWave` で音程が化ける件（上）は別に残る
- **`MSE+SCC` の SCC に、電源を入れた後の待ちが要るか。** 接触を `sccprobe.ps1` で確かめてから、プリセットの定義のまま 1 回鳴らす
- **Y8960 のミキサーの 1〜127 の曲線。** 記録の中では測っていない。作者の回答に無く、openMSX_Y8960 は「値 / 128」と仮定して
  いる。測るなら、この道具の新しい試験になる
- **OPNA と OPN3L の分周を揃える方向**（利用者の方向）。`RE1-YM2608` と `RE1-YMF288M+` を同じ試験 `OPNA` で録って比べる

## 経緯

- 2026-11-30：FitomHwIF から移した（利用者の依頼。FitomHwIF のセッションと分担し、こちらが置いて直し、向こうが消す）。
  確認済み：
  - 写し：`40a85ed` の `dev/hwtest/` の 131 本の blob が、FitomHwIF `7afb26c` のものと同じ（`git ls-files -s` を diff で。両方の
    セッションで別々に見た）
  - 試験用のパッチ 28 本を生成側（`mkpatches.py`・`mkawm.py`・`mkchvol.py`・`mkopz.py`・`mksccmirror.py`・`mkadpcm.py`）で作り直し、
    JSON の本体と `_comment` の 2 行目以降が同じで、生の行の違いが 1 行目の 1 行だけであることを見た。`mkawm.py` には、
    `opl4awm.json` の出所と同じ FITOM_X `a12e1b3` を一時の場所に取り出して渡した
  - `mkhw.py`：元の場所（FitomHwIF `7afb26c`）と新しい場所で、同じ引数の 6 通り（`MSE+FM-PAC`、その `--no-slot-detect`、`Y8960` の
    `SCCEXMIRROR`、塔の `OPNA`、Light の `RE1-YM2151` の `OPZKEY`、`RE1-YM2203`）を走らせた（ポートには何も送らない）。作業用の
    ディレクトリは、パッチの `_comment` の 1 行目のほかはバイトで同じ（プロファイル、スイート、`binaries.txt`、写した DLL と
    カタログ）。画面の出力の違いは作業用のディレクトリの名前だけ。`--plugin-repo` に FitomHwIF でない場所を渡すと、カタログが
    無いと言って止まる
  - `control.py --only OPLL --out`：元と新しい場所で、出力（CSV・包絡・`binaries.txt`）が同じ。同じ描画に回した `checkalign.py`・
    `checkjudge.py`（`--only OPLL`）の出力も同じ。`checkjudge.py` は NG 0。`checkalign.py` は外れ 2（YMFMEngine と NukedEngineApi の
    各 1 区間）で、元の場所でも同じなので、移したことによるものではない。このマシンの実行物は `control/binaries.txt` のものと
    違う（下）ので、`control/` の値とは比べていない
  - `opzref/timeline.py`：`opzkey.json` の時刻表が、元と新しい場所で同じ
  - 実行物：`FMEngineTest.exe` sha256 `26c2aa429123ec09`、`fitom_hw.dll` `896c546db4f908ab`、`FitomEmuIF.dll` `3f3fcf0ecff31e1b`、
    `YMFMEngine.dll` `af2acba966f484b8`、`NukedEngineApi.dll` `9412dfcd3fc0a6cb`、`DSAemuEngine.dll` `340cebec94d6945e`
  - 走らせていないもの：実機、録音を通す道具（`notes.py`・`compare.py`・`listen.py`・`bands.py`・`recorder.py`・`sccmirror.py`・
    `chvol.py`・`opzkey.py`・`opzfreq.py`）、`opzref/` の C と C++ の道具、PowerShell の道具（`adpcmrb.ps1`・`sccprobe.ps1`）。
    走らせていない道具は、コメントのほかは変えていない（変えたコードは `mkhw.py`・`mkpatches.py` と、生成の道具の出所の文）
- 2026-12-06：試験 `OPZFINE`（`patches/opzfine.json`）を足した。ymfm-fix の計画（`doc/fork/plan.md` の §1.2 の A4）の、FINE の項の
  20 ビットの回り込みを実チップで決めるため（利用者が置き場所と名前を選んだ）。`OPZFREQ` は KC 4Ah だけで、回り込む高さを鳴らさない。
  `OPZFREQ` のパッチと過去の録音の判定を変えないよう、試験を分けた。`opzfreq.py` は、2 つ目の見込みの名前をパッチから決める
  （`page_hz` があれば `page`、無ければ `nowrap`）ようにした。確認済み：
  - `mkopz.py` で作り直した `opzkey.json`・`opmkey.json`・`opzfreq.json` が、前とバイトで同じ（`git status` に出ない）
  - `opzfreq.json` を ymfm（ymfm-fix `99e68a6`）で描いた WAV を、前の `opzfreq.py`（`953d66b`）と今のもので判定し、出力が空白のほかは同じ
    （26 行。LLE 16、both 5）
  - `opzfine.json` の判別力：README の「OPZ の FINE の項の回り込みの試験」の「確かめたこと」
- 2026-12-06：`OPZFINE` を SPFM Light の `RE1-YM2151` に載せた YM2414 で 3 回鳴らした（利用者の了承の後）。確認済み（`opzfreq.py`）：
  回り込む 4 区間（W04〜W07）は 3 回とも LLE の見込みに合い（比 1.0000、S/N 74〜81dB）、回り込まない見込みとは 0.38〜0.55 倍離れた。
  対照の 3 区間（W01〜W03、4185〜7586Hz）は 3 回とも `both`。チップと録音機のクロックの比は 1.00001〜1.00002。
  実チップも FINE の項を 20 ビットで回り込ませる。録音は 48kHz・16bit、録音機のライン入力。実行物（`binaries.txt`）：
  `fitom_hw.dll` FitomHwIF `986582a` sha256 `896c546db4f908ab`、`FMEngineTest.exe` FMEngineTest `19734c3` `26c2aa429123ec09`、
  `chip_waits.json` `620d861bcaf400a0`、`rebirth_modules.json` `a3e94cf89993dc33`、`tones-mga.ps1` openMSX_Y8960 `70081f2a4` `4be6b328920a1b36`
- 2026-12-06：試験 `OPNASSGEG`（`patches/opnassgeg.json`、`mkssgeg.py`、判定は `ssgeg.py`）を足した。ymfm-fix の計画の L（上流の
  issue 49、SSG-EG の反転して保持するモード）を実チップで決めるため。同じ YM2608 で issue 50（鳴っている途中の書き換え）も測る
  （利用者が両方を選び、機材は SPFM FM の塔の OPNA とした）。区間の作りは ymfm-fix の `doc/fork/upstream-review.md` の issue 49・50 の
  「実チップ」の設計に沿う（W の DR は、書き換えの後にのこぎりが 8 周ほど入るよう 18 にした）。`opzkey.locate()` に、音程で追い直す
  区間を選ぶ引数 `retrack` を足した（H は 50ms ごとに同じ音程が続き、追い直すと隣の音符に取り違える）。確認済み：
  - 判別力：README の「OPNA の SSG-EG の試験」の「確かめたこと」
  - `opzkey.py` の判定が、`retrack` を足す前と同じ（ymfm の 2 版で描いた `opzkey.json` の WAV で、出力がバイトで同じ）。`opzfreq.py` の
    OPZFINE の実機の録音の判定も前と同じ
  - 最初は、ymfm と Nuked-OPN2 の描画で W の上りの割合が 0.33 と 0.67 にしか分かれなかった。標本ごとの差に包絡の細かい揺れが混ざり、
    のこぎりの下の方では包絡が平らに揺れていた。1ms ごとに平均し、最大から 15dB 以内だけを数える形にして、0.07〜0.11 と 0.91〜0.93 に
    分かれた
- 2026-12-06：`OPNASSGEG` を SPFM FM の塔の YM2608 で鳴らした（利用者の了承の後。塔は COM4）。最初の版のまま 1 回録ると、`ssgeg.py` の
  位置決めが外れ、直しながら次を変えた：
  - 音程：W を 385Hz → 565Hz、目印を 435Hz → 190Hz にした。`ssgeg.py` が包絡を取る帯域（音程の 1/1.6〜1.6 倍）に、ほかの群の音が
    入らないように（W の頭が H の最後の音符として拾われ、目印の尻も H の帯域に入った）。W を 190Hz にした版は、帯域が狭く
    のこぎりの傾きがにじみ、向きを数えられなかった
  - H の範囲：H の時刻表から取ると、塔では音符ごとに約 5ms 遅れが積もり（時刻表 80ms に対して約 85ms）、最後の 9 音符が外に出た。
    MARK1 と W の最初の組の頭で挟む形にした
  - W の位置：音程で追い直すと、遅れが探す幅（後ろ 600ms）を越えて見込みの位置のまま残り、1 組ずつずれた。FFT で帯域を切る包絡は
    急な立ち上がりの前にも揺れが出て、頭が早く出た。20ms のハン窓で 1ms ごとに測る大きさを 50ms でならし、300ms 以上続く高まりを
    組として拾う形にした（組の中の 180ms より短い切れ目はつなぐ。SSG-EG を使わない A は SL 15 まで沈む）
  - 最後の H の後の休みを 20ms → 300ms にした。描画（書き込みに時間がかからない）で、ymfm の H100 のキーオフの切れ目が W1 の頭を
    探す窓に入った
  確認済み（`ssgeg.py`）：最終の版の 3 回で、H は 100 音符とも拾い、消える音符が 32・22・23。W は 3 回とも W1〜W3 が `nuked`、W4 が
  `both`。途中の版（休み 20ms）で録った 3 回も、そのときのパッチで判定すると、消える音符が 23・23・29、W は同じ判定だった。
  描画での判別力は README の「確かめたこと」で、最終の版でも同じ。実行物（`binaries.txt`）：`fitom_hw.dll` FitomHwIF `986582a`
  `896c546db4f908ab`、`FMEngineTest.exe` `26c2aa429123ec09`、`tones-mga.ps1` openMSX_Y8960 `70081f2a4` `4be6b328920a1b36`
- 2026-12-06：未決事項だった「OPZ の 20h の bit7 の左右」が片付いた。`RE1-YM2151` に YM2414 を載せたモジュールでは 20h の bit7 の音が
  録音の L に出て、同じ台の YM2151 では R に出ていた。YM2414-LLE の描画と Nuked-OPM では bit7 の語は同じ SH に出るので、モジュールの
  配線で反対の側に出る、と読んでいた。利用者の情報：ハードウェアの方を直した（モジュールの側の事情だった）。TX81Z は、OPZ の出力と
  YM3012 の入力の対応を入れ替えたうえで、YM3012 の出力も左右逆にしているので、ソフトの制御としては OPM と同じになる。ymfm-fix は
  OPZ の bit7 = 1 を OPM と同じ出力 1（R）に出す形に直した（ymfm-fix の `doc/fork/plan.md` の §3）。直したモジュールでは `OPZKEY` を
  測り直していない
- 2026-12-07：Y8950 の `$08` の bit1（64Kbit DRAM、A8 を出さない）で、番地をどう数えるかを `adpcmrb.ps1` で測った（ymfm-fix の
  `doc/fork/plan.md` の §1.3 の G）。`MSE+AudioWave`、COM3、スロット 1（利用者の指定。`MSE+FS-CA1` は今メモリが不調）。`-Ramp` で
  00〜FF を `$08` = 00 で書き、`$08` = 00 で読み戻したもの（RAM の実際の中身。書き込みの抜けはいつもどおり 12〜15 か所）と、
  `$08` = 02 で読み戻したものを並べた。2 回：開始番地 0000（`-ReadReg08 2`）と 0010（`-ReadStart 0x10`、終了番地 EFF7）。
  確認済み：次の形で、256K の読み戻しが覆う 160 バイトがすべて合い、外れは 0（「256K と同じ番地」の形では 256 バイト中 192 が外れる）。
  開始番地のレジスタはマニュアル 3-1-8 の表のとおり RAS A5〜A8（`$09` の bit0〜3）と CAS A0〜A8（`$09` の bit4〜`$0A` の bit4）に
  入る。RAS は 9 ビットで数え続け、CAS は RAS A0〜A7 が一周するたびに 1 進む。A8 の端子には RAS A8 がそのまま出る。台の 256Kbit
  DRAM では、32 バイトごとに物理の番地の bit5（RAS A8）と bit6 以上（CAS）が一緒に動く。64Kbit DRAM（A8 を繋がない）から見ると、
  番地は隙間なく並ぶ。CAS A8 と BANK への繰り上がり（8KB より先）は測っていない。照合は作業用の `a8_model.py`（ymfm-fix の記録）
- 2026-12-14：YMEngine が `extern/ymfm` を上流の `81aec25` からフォークの ymfm-fix `e994e1e` に替えた（YMEngine `f365f74`。YMEngine の
  セッションから知らせを受けた）のに合わせ、`opzref/opzrender.cpp` の組み方を、上流の `81aec25` を取り出して組み込む形に直した
  （利用者の了承の後）。模型 `ymfm` と OPZ の README の「判別力」は `81aec25` の振る舞いなので、どの版の ymfm かを文に書いた。
  「YMFMEngine は OPZ の出力の片側しか出さない」は YMEngine `ed8423d`（2026-11-29）から当てはまらないので消した。
  前提：`81aec25` が ymfm-fix の main の履歴に残ること。確認済み（音は出さず、`opzrender.cpp` を 2 つの版で組んで描き、判定の道具に
  `--offline` で通した）：
  - `OPZKEY`（合った区間 / 違った区間）：`81aec25` は模型 `ymfm` と 35/0、`lle` と 3/32。`e994e1e` は `ymfm` と 3/32、`lle` と 35/0。
    2 つを一緒に渡すと、記号が違う区間は 33。打ち直しは `81aec25` が D1 で continuous、`e994e1e` が D1・D2 で DAMP
  - `OPMKEY`：2 つの版の WAV がバイトで同じで、模型 `opm` と 35/0
  - `OPZFREQ`：`81aec25` は LLE 14、both 5、neither 2。`e994e1e` は LLE 16、both 5
  - `OPZFINE`：回り込む 4 区間は、`81aec25` が nowrap 2（W04・W05）、neither 2（W06・W07）、`e994e1e` が LLE 4。対照の 3 区間は
    どちらも both
  - `opzrender.cpp` の頭に書いた組み方のとおりに組んだ exe で描いた `OPZKEY` の WAV が、上の `81aec25` のものとバイトで同じ
  YM2414-LLE は描いていない（このリポジトリの隣に置いていなかった。`lle` は `opzkey.py` の模型のこと）。
  見送った案：`opzrender` を ymfm-fix のまま組み、模型 `lle` と合うことだけを見る。理由：ymfm-fix の OPZ は YM2414-LLE に合わせて直した
  もので、独立した見本にならない。模型 `ymfm` の側の見本も無くなり、判定の道具が 2 つを分けることを確かめられない
- 2026-12-14：対照を全部描き直した（利用者の決定）。YMFMEngine と DSAemuEngine の DLL が、前の対照（YMEngine `3600db7`、DSAemuEngine
  `46c2fbe`）から替わったため。DSAemuEngine の DLL は、ソースより古かったので、DSAemuEngine のセッションが `f612489` から組み直した。
  実行物は `control/binaries.txt`。YMFMEngine.dll のソースは `f365f74`（`a064abb` は文書だけの変更）。`control.py` に、`control/` に
  在る 20 の試験だけを `--only` で渡して `--out` で描き、写した（対照を置いていない試験のものを増やさないため）。
  変わったもの（確認済み：前の対照と CSV・包絡を比べた。37 本）：
  - YMFMEngine は OPLL だけ（15 区間すべて。旋律の 9 音の rms は 0.2dB 以内、アタックは DSAemuEngine と全区間で同じになった。最大の差
    18.2dB は、TT の −82 → −100dB）。残りの 12 本は CSV も包絡も前と同じ。ymfm の差し替えによる：前の `3600db7` を今のコンパイラ
    （MSVC 19.52）で組んだ DLL では、13 本とも前と同じ
  - DSAemuEngine は、SCC・SCCP・SCCEX の音程（−0.07%。注記の周波数に近づいた）、OPL2EX の CY（−3.0dB）と BD、OPLLEX の音色 1・5・7・8
    と BD。OPL2・OPLL・SSGEX・Y8950 は前と同じ。DSAemuEngine のセッションが描く前に書いた見込みとの違いは、BD の 2 つと、OPL2EX の
    HH（余韻の差が出る見込みだったが、全標本が同じ）
  - BD の 2 つは、BD の音ではなく、前の旋律の余韻の変化：BD だけのパッチは、新旧の DLL で全標本が同じ。OPL2EX は CY の位相の修正
    （DSAemuEngine `047946d`）、OPLLEX は SL = 0 の修正（`bfa8da9`）で、DSAemuEngine のセッションも別の方法で同じ結論を得た
  - FmGenEngine の OPNA・OPNB・`OPN_4M`・`OPN_8M` は、同じ DLL でも描くたびに少し変わる（3 回描いて比べた。最大 0.8dB）
  確認済み（対照を置いている 20 の試験を `--only` で一度に渡した。前の対照も、道具の写しに置いて同じ形で回した）：
  - `checkjudge.py`：202 項目で NG 2（OPL2EX と OPL2 の「1 回だけ」）。前の対照でも同じ 2 つ
  - `checkalign.py`：外れの合計 27。前の対照では 28
- 2026-12-19：RE1-MB00 のマザー（RE1-EXT400 の CN3 に `RE1-YM3812_3526`、CN4 に `RE1-Y8950`。クロックはマザーの 3.579545MHz）を
  初めて鳴らそうとした（利用者の依頼）。`mkhw.py` に `--interface RE1` を、録音の前にチップをリセットする `plugreset.py` を足した
  （FMEngineTest `87bcc39`）。プラグインは Windows の FTDI の口を D2XX に移した版（FitomHwIF `32bd4ea`）。結果：
  - `plugreset.py` と `opl2.json` のスイートは通り、プラグインの書き込みはすべて HW_OK（確認済み）
  - 音程は出なかった。`opl2.json` は注記の音程が見えた区間が 9 区間中 0（`notes.py`）。正弦波を直接書いても、スロット 0〜15 の
    どれでも出ない（録音のスペクトル）。利用者の耳でも鳴らない。`HWPlugin_Reset` のたびにポップは出る
  - マザーを別のものに替えても同じ。利用者の情報：従来の SCCI で鳴っていたはずの設定でも鳴らない。機材の問題の見込みとして、
    切り分けを利用者に返した。切り分けの順と、回路図の読み直しは FitomHwIF の `dev/plan.md` の「RE1・RE4 の FTDI の口」
  - 録音の床：マザーとの取り合わせで -63〜-71dBFS（RMS）。別のマザーにしたときは -54dBFS で、1kHz とその倍音（USB の雑音とみて
    いる）と 19〜20kHz の成分があった。試験の音程に 1kHz の倍数を使わない（塔と同じ）
- 2026-12-19（続き）：RE1-MB00 のマザーで鳴った。上の「機材の問題の見込み」は誤りだった。鳴らないように見えた理由は重なりで、
  (1) マザーの電源のスイッチが入っていなかった（最初の録音）、(2) 切り分けに使った即席の正弦波の音色が、オペレータの EG-TYP を 0、
  SL を 0 にしていて、キーオンの直後に RR で消えるクリックにしかならなかった（試験の作りの誤り。プラグインを通したものも、D2XX で
  直接書いたものも、SCCI の列の再生も、どれもこの音色だった）、(3) 録音の経路のつなぎ替えと、録音機器のドライバ。
  切り分けの途中で確かめたこと：
  - 旧 FITOM の `scci.dll` が送る `FT_Write` を、身代わりの `ftd2xx.dll` で記録した（SCCI は `ftd2xx.dll` を `LoadLibraryA` で
    読み込む）。回路図の読みの模型で解くと、アドレスとデータのラッチへの送り方と、書き込みの間の制御のラッチ（IC2）の値（/WR を
    下げて 0110、上げて 0111）は、プラグインと同じだった。違いは、SCCI が /BSEL を書き込みの間 Low のままにすること、ボーレートが
    921600 であること、リセットの位置で IC2 の bit1（6Q）を約 100 バイト Low にすること
  - 持続する音色を鳴らしたまま IC2 の 1 ビットずつを 2ms Low にした：bit2（7Q。回路図の /IC。プラグインのリセット）で音が止まり
    ポップが出る。bit1・bit3 では止まらない（1 回）。実物の /IC は回路図どおり bit2 で、SCCI の bit1 のパルスはチップをリセット
    しない（推測：bit1 は回路図で /RD）
  録った（プラグインは手を入れないまま。録音の前に `plugreset.py`。素性：`fitom_hw.dll` FitomHwIF `32bd4ea` sha256 `0f9804bdd3672557`、
  `FMEngineTest.exe` sha256 `26c2aa429123ec09`）：
  - `OPL2`（スロット 0 の `RE1-YM3812_3526`）3 回：`notes.py` で 9/9、`compare.py` の印は定位だけ（全 14 区間、R が L より 3.5〜3.8dB
    大きい）。全体の音程の比 1.00000。ピーク -13〜-17dBFS、床 -68.5dBFS
  - `Y8950`（スロット 1 の `RE1-Y8950`）3 回：9/9、印 0。全体の音程の比 1.00001。ピーク約 -6dBFS
- 2026-12-20：RE1-MB00 のマザーのスロット 1 の `RE1-Y8950` で `Y8950ADPCM` を録った（利用者の依頼）。像は `mkadpcm.py --image` の
  8192 バイト（sha256 `313352c457a56e8f`）。対照は `control.py --only Y8950ADPCM --out` で描いた（YMFMEngine `a064abb`、DSAemuEngine
  `16906c1`、FitomEmuIF `3d16a0f`（作業ツリーに変更あり））。素性：`fitom_hw.dll` FitomHwIF `d7885ba` sha256 `fa95e015079827d3`。
  - 3 回とも `notes.py` で 5/5、`compare.py` の印は 0。全体の音程の比 1.00001（15 点、幅 0.002%）。各音の f0 は対照と 0.01Hz まで
    同じ。A4 の `rel` は -6.0dB（パッチで 12h を半分にした分。対照 -6.1〜-6.0）。ピーク -17.6dBFS、床 -63.5〜-63.7dBFS
  - 像の書き込みを含む `HWPlugin_Init` と `HWPlugin_Reset` で 3.66 秒（`plugreset.py` を 1 回測った。Python の起動を含む）
  - プラグインの ADPCM の転送の手順（`loadAdpcmDelta`）は、RE1 の経路で実チップに通った。SPFM Light の台では同じ試験が鳴らな
    かった（2026-11-14）。同じモジュール（利用者の情報）なので、台の側に絞れる（未決事項）
- 2026-12-20（続き）：RE1-MB00 のマザーのスロット 2（RE1-EXT400 の CN5）の `RE1-YM2413` に YM2423（FITOM の `OPLLX`）を載せて
  鳴らした（利用者の依頼）。制御は YM2413 と同じ（利用者の情報）なので、`targets.py` の `HW_PATCH_CHIP` で `opll.json` に読み替えた。
  - 書き込みは届く：`opll.json` のリズムの 5 区間はピーク -20〜-24dBFS。旋律の CH0 にユーザー音色の正弦波と ROM の音色 1 で
    440Hz を書くと、キーオンの間だけ 440Hz が出る
  - ただし旋律が小さい：旋律の 9 区間はピーク -55〜-64dBFS（床 -67dBFS）、正弦波の 440Hz は -68dBFS。リズムより 40dB 以上低い。
    `notes.py` の「9 区間中 6 区間」は、床すれすれの成分を拾ったもので、当てにならない
  - モジュールの回路図（キットの RE1-YM2413_B Rev.0.5。注記「USE ONLY YM2413"B"」）では、MO（14 番）を IC2A の + 入力に、
    RO（15 番）を − 入力に入れて差を取っている（図の読み）。YM2423 の旋律が MO と RO の両方に同じ形で出ていれば、差で打ち消されて
    リズムだけが残る（推測。YM2423 の出力の仕様は見ていない）
- 2026-12-20（続き 2）：旋律が小さいのは、最初に使った `RE1-YM2413` のモジュールの側と確かめた（利用者の依頼「モジュールの問題かどうかを
  確定させたい」）。録音を 1 回ずつ並べた：
  | モジュール | チップ | スロット | 旋律のピーク | リズムのピーク |
  |---|---|---|---|---|
  | 最初のモジュール | YM2423 | 2 | -55〜-65dBFS | -20〜-25dBFS |
  | 最初のモジュール | YMF281（`OPLLP`） | 3 | -60〜-65dBFS | -22〜-25dBFS |
  | 別のモジュール | YM2423 | 2 | -22〜-34dBFS | -20〜-25dBFS |
  チップを替えてもスロットを替えても、最初のモジュールでは旋律だけが小さく、別のモジュールでは同じ YM2423 の旋律が鳴る。
  利用者の耳でも、最初のモジュールでは旋律が聞こえなかった。チップの挿し直しでは変わらなかった。
- 2026-12-20（続き 3）：`OPLLX` の試験を作った（利用者の依頼。利用者の情報：Nuked と DSA は YM2423 の内蔵音色を持つ）。`targets.py` に
  `OPLLX`（パッチ `opllx.json` は `opll.json` のチップ名を替えたもの）を足し、続き 1 で足した `HW_PATCH_CHIP` の読み替えの 1 行を外した。
  - 物差しを先に確かめた：DSAemuEngine（`16906c1`。origin も同じ）で描いた `OPLLX` の対照は、`OPLL` の対照と全区間で同じだった。
    ソースでは `OPLLX` を emu2413 の YM2413 の ROM で鳴らす（YM2423 の ROM は Y8960 の OPLLEX のバンク 1 にだけある）。対照から外した。
    NukedEngineApi（`09fe0bc`）は `OPLLX` を Nuked-OPLL の `opll_type_ym2423` に結び、描いた対照は `OPLL` と違う（音色 6 と 9 の基音が
    1 オクターブ下）
  - `control/` の対照はもう一方のマシンの実行物なので、`--only OPLLX` は止まる。`--out` でリポジトリの外に描いた（FitomEmuIF `3d16a0f`
    （作業ツリーに変更あり））。`checkjudge.py --only OPLLX` は NG 0（確かめる間だけ対照を `control/` に写し、終わって消した）
  - スロット 2 の別のモジュールの YM2423 で 3 回録った：`compare.py` の印 0。全体の音程の比 1.00002（24 点、幅 0.018%）。
    `notes.py` の注記の音程は 6/9（音色 6・9 の基音が注記と違うのは対照も同じ）。素性：`fitom_hw.dll` FitomHwIF `179f61b`（ソースは `6fd90c5` と同じ）
    sha256 `fa95e015079827d3`
  - 音色（倍音の形）は比べていない。Nuked の YM2423 の表が実チップと合っているかは、この試験では決まらない
