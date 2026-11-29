# FMEngineTest

**FmEngineApi** に準拠した FM 音源エンジンの汎用テストツールです。  
エンジン DLL を実行時に動的ロードするため、YMEngine 以外の実装でも `-e` オプションで切り替えて動作します。  
[FITOM_X](https://github.com/madscient/FITOM_X) の IHWPlugin を実装したプラグイン（エミュレータや実チップのインターフェース）でも、同じパッチを鳴らせます。

FmEngineApi の仕様は [`docs/FmEngineApi.md`](docs/FmEngineApi.md)、C ヘッダは [`include/FmEngineApi.h`](include/FmEngineApi.h) にあります。  
互換エンジンやアプリケーションを作るときは、このヘッダを写して使ってください。

## ファイル構成

```
FMEngineTest/
├── CMakeLists.txt
├── vcpkg.json                ← 依存ライブラリの一覧 (vcpkg マニフェスト)
├── cmake/
│   └── CheckApiSymbols.cmake ← ヘッダと仕様書のシンボル一覧の突き合わせ
├── dev/
│   └── hwtest/               ← 実チップを鳴らしてエミュレータの対照と比べる道具と手順 (README.md)
├── docs/
│   ├── FmEngineApi.md       ← FmEngineApi C インターフェース仕様
│   └── patch-format.md      ← パッチ / テストスイート JSON フォーマット仕様
├── include/
│   └── FmEngineApi.h        ← FmEngineApi C ヘッダ (正本)
├── third_party/
│   └── fitom/IHWPlugin.h    ← FITOM_X の IHWPlugin C ヘッダの写し
├── scripts/
│   ├── collect_engines.bat   ← 互換エンジン DLL を収集するスクリプト (Windows)
│   └── collect_engines.sh    ← 互換エンジン DLL を収集するスクリプト (Linux/macOS)
├── src/
│   ├── main.cpp              ← テストアプリ本体
│   └── patches/              ← チップ別テスト用パッチ定義 (JSON)
│       ├── all.json          ← $ref で各チップ JSON を参照
│       ├── test_suite_example.json  ← テストスイートの記述例
│       ├── opna.json
│       └── ...
└── README.md
```

## セットアップ

```bash
git clone https://github.com/madscient/FMEngineTest
cd FMEngineTest
```

依存ライブラリ (RtAudio、nlohmann/json) は [vcpkg](https://github.com/microsoft/vcpkg) から取得します。  
vcpkg を用意し、その場所を環境変数 `VCPKG_ROOT` に設定してください。  
ライブラリは、下の `cmake -B build ...` を実行したときに自動で取得・ビルドされます。

## ビルド

FmEngineApi DLL はビルド時にリンクしません。実行時に動的ロードします。

### Windows (Visual Studio 2022)

```cmd
cmake -B build -G "Visual Studio 17 2022" -A x64 ^
  -DCMAKE_TOOLCHAIN_FILE=%VCPKG_ROOT%\scripts\buildsystems\vcpkg.cmake
cmake --build build --config Release
```

### Linux / macOS

```bash
cmake -B build -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_TOOLCHAIN_FILE=$VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake
cmake --build build
```

Linux では ALSA で出力します。

成果物: `build/bin/FMEngineTest` (または `FMEngineTest.exe`)

## エンジン DLL の準備

[FmEngineApi 互換エンジン](#fmengineapi-互換エンジン) をビルドまたはダウンロードし、  
実行ファイルと同じディレクトリに配置してください。

`scripts/collect_engines.bat` (Windows) または `scripts/collect_engines.sh` (Linux/macOS) を使うと、  
複数の互換エンジンを一括クローン・ビルドして配置できます。詳しくは [スクリプトの使い方](#スクリプトの使い方) を参照してください。

## 使い方

```
FMEngineTest [-e <dllpath>] [-r <rate>] [-d <device>] [file.json ...]
```

| オプション | 説明 |
|---|---|
| `-e <dllpath>` | エンジン DLL のパスを指定。省略時は `FmEngineApi.dll` / `libFmEngineApi.so` |
| `-r <rate>` | サンプルレート (Hz)。省略時 48000 |
| `-d <name>` | デバイス名を部分一致で指定。省略時はデフォルトデバイス |
| `file.json` | パッチファイルまたはテストスイートファイル。複数指定可。省略時は `patches/all.json` |

### 実行例

```cmd
# デフォルトエンジン、全チップテスト
FMEngineTest

# 別エンジンを指定
FMEngineTest -e NukedEngineApi.dll patches/opm.json

# サンプルレートとデバイスを指定
FMEngineTest -e FmEngineApi.dll -r 44100 -d "Realtek" patches/opna.json

# 複数パッチファイルを順番にテスト
FMEngineTest patches/opl2.json patches/opna.json

# テストスイートで複数エンジン・レートを横断テスト
FMEngineTest patches/test_suite_example.json

# WAV エクスポート (テストスイートで output_wav を指定)
FMEngineTest my_export_suite.json
```

テストスイートおよびパッチ JSON の書き方は [`docs/patch-format.md`](docs/patch-format.md) を参照してください。

### 起動時の出力例

```
FMEngineTest

----------------------------------------
Engine      : FmEngineApi.dll
Sample rate : 48000 Hz
Device      : (default)
Patches     :
  patches/all.json
----------------------------------------
Loading engine: FmEngineApi.dll
Engine loaded.

Sample rate: 48000 Hz

Supported chips (16): Y8950 OPL OPL2 OPL3 OPL4 OPN OPNA OPNB OPNBB OPN2 OPM OPLL OPLLP OPLLX OPZ VRC7

Audio devices:
  [1] Speakers (Realtek Audio) (default)
  [2] HDMI Output

Using device id=1

Opening stream (device=1, rate=48000, frames=512)...
Stream started (bufferFrames=512)

[OPL (YM3526)] chip_id=0
  CH0 CH0 261Hz block=3 fnum=0x2B0
```

チップの表示名（`OPL (YM3526)` の部分）は、エンジンが `FmEngine_GetChipName` で返す文字列です。

### IHWPlugin のプラグインで鳴らす

テストスイートのエントリに `plugin`、`profile`、`open` を書くと、エンジンの代わりにプラグインの DLL で鳴らします。
FITOM_X と同じ経路で、エミュレータのプラグインと実チップのプラグインを鳴らし分けて比べられます。
書き方は [`docs/patch-format.md`](docs/patch-format.md) の「プラグインで鳴らす」を参照してください。

### ROM ファイル (ADPCM)

ADPCM チップ (OPNA/OPNB/OPNBB) は ROM ファイルが必要です。  
実行ファイルと同じフォルダに配置してください。  
存在しない場合は ADPCM チャンネルが無音になるだけです。

| ファイル名 | 対象チップ | 渡す先の外部メモリ |
|---|---|---|
| `ym2608.rom` | OPNA | `RHYTHM` |
| `ym2610.rom` | OPNB, OPNBB | `ADPCM_A` |
| `ym2610b.rom` | OPNB, OPNBB | `ADPCM_B` |

ROM ファイルは、エンジンがその名前の外部メモリを持つと答えたチップにだけ渡します。  
エンジンが外部メモリの関数をエクスポートしていない場合は渡しません (起動時に `FmEngine_GetMemoryCount is not exported` と表示します)。  
外部メモリの名前は [`docs/FmEngineApi.md`](docs/FmEngineApi.md) を参照してください。

ROM ファイルの入手はエンドユーザーの責任で行ってください。

## スクリプトの使い方

`scripts/collect_engines.bat` (Windows) / `scripts/collect_engines.sh` (Linux/macOS) は、  
互換エンジンリポジトリを `engines/` にクローンしてビルドし、  
DLL/SO を `build/bin/` にコピーします。

```cmd
# Windows — ビルド先ディレクトリを指定して実行
scripts\collect_engines.bat build\bin\Release

# Linux / macOS
bash scripts/collect_engines.sh build/bin
```

スクリプト内の `ENGINES` リストを編集することで、ビルド対象を増減できます。

## FmEngineApi 互換エンジン

- [madscient/YMEngine](https://github.com/madscient/YMEngine)
- [madscient/NukedEngine](https://github.com/madscient/NukedEngine)
- [madscient/FMgenEngine](https://github.com/madscient/FMgenEngine)
- [madscient/DSAemuEngine](https://github.com/madscient/DSAemuEngine)
- [madscient/DBOPLEngine](https://github.com/madscient/DBOPLEngine)
- [madscient/SAASoundEngine](https://github.com/madscient/SAASoundEngine)
- [madscient/SCCIBridgeEngine](https://github.com/madscient/SCCIBridgeEngine)

## ライセンス

- **このツール**: MIT
- **RtAudio**: MIT (Gary P. Scavone)
- **nlohmann/json**: MIT (nlohmann)
