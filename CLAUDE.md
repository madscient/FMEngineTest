# CLAUDE.md

AI 向けの作業メモ。人間向けの文書は `README.md`、`docs/FmEngineApi.md`、
`docs/patch-format.md`。

## 文書の置き場所

- `docs/CHANGELOG.md` — 開発経緯。方針の前提、見送った案、確認結果を書く
- `dev/hwtest/README.md` — 実チップを鳴らしてエミュレータの対照と比べる手順（道具は同じディレクトリ）
- `dev/hwtest/plan.md` — その道具の決めたこと・未決事項・経緯。新しい測定の記録はここに書く。
  2026-11-30 より前の記録は FitomHwIF（非公開）の `dev/plan.md` にあり、出所はこの文書の「過去の記録」
- `docs/FmEngineApi.md` — FmEngineApi の仕様（互換エンジンすべてが従う側）
- `include/FmEngineApi.h` — FmEngineApi のヘッダの正本。互換エンジンと
  アプリケーションはこれを写して使う。特定のエンジンの挙動は書かない
- `third_party/fitom/IHWPlugin.h` — FITOM_X の `plugin_sdk/include/fitom/IHWPlugin.h`
  の写し（情報リソース。正本は FITOM_X）。ここでは直さない。写した版は
  `docs/CHANGELOG.md` の「IHWPlugin のプラグインで鳴らす」の節にある。更新する
  ときは `git -C ../FITOM_X show <rev>:plugin_sdk/include/fitom/IHWPlugin.h` を
  bash でリダイレクトして写し、`git hash-object` が FITOM_X の blob と一致することを
  見て、版を CHANGELOG に書く

## FmEngineApi の経路を変えたときの非回帰

変更前の exe を退避し、同じスイートで `output_wav` を書き出してバイト単位で
比べる。音を出さずに済む。`FmGenEngineApi.dll` の出力は同じ exe でも実行ごとに
違うので、比べる対象から外す。

## API を変えるとき

仕様書とヘッダは同じコミットで変える。

- 関数の増減と改名は `cmake/CheckApiSymbols.cmake` が突き合わせる。ヘッダの
  宣言と、仕様書の「エクスポートシンボル一覧」が食い違うと configure が止まる。
  比べるのは名前だけ
- 引数の型、型定義、仕様書の C# サンプルは、読んで突き合わせる
- `src/main.cpp` はヘッダを include して関数ポインタの型を取る。`main.cpp` が
  呼ぶ関数（必須シンボルと外部メモリの 3 関数）の引数が呼び出しと合わなく
  なれば、ビルドが止まる。部位ゲインと `FmEngine_SetMemoryEx` は `main.cpp` が
  使っていないので止まらない

各エンジンのリポジトリにあるヘッダは写しで、ここを変えても更新されない。
API を変えたら、追随が要るエンジンと変更点を `docs/CHANGELOG.md` に書く。

## 実装したエンジンがまだ無い API を確かめるとき

仕様書とヘッダを実装より先に変えると、手元の DLL では `src/main.cpp` の新しい
経路が一度も通らない。その API を実装した検証用の最小のエンジン（音は出さず、
呼び出しを記録する）を作り、`-e` で渡して確かめる。エクスポートを 1 つ欠いた
変種と、変更前のヘッダでビルドした変種も作り、落ちるべきものが落ちることを見る。

IHWPlugin の経路も同じ。呼び出しを記録する偽のプラグインを作り、テストスイートの
`plugin` で渡す。`HWPlugin_Render` で最後に書いた値を出すようにすると、書き込みが
どのフレームから反映されたかを WAV で読める。必須を 1 つ欠いた変種と、任意の組
（部位ゲイン、オフライン描画）の先頭だけを出す変種が、読み込みで落ちることを見る。

実チップのプラグインは、走らせる前に利用者に一声かける。プラグインの側の
約束（ポートを必ず書く等）は、そのプラグインのリポジトリの文書に従う。
