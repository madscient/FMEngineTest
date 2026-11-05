# パッチ / テストスイート JSON フォーマット仕様

`FMEngineTest` が読み込む JSON ファイルには **パッチファイル** と **テストスイートファイル** の 2 種類があります。  
`test_suite` キーを持つ JSON がテストスイートとして扱われ、それ以外はパッチファイルです。

---

## パッチファイル

チップへのレジスタ操作列を記述します。

### 最小構成の例

```json
{
  "global": { "note_ms": 800, "rest_ms": 200 },
  "chips": {
    "OPL2": {
      "clock": 3579545,
      "gain": 1.0,
      "init": [ {"reg": "0x01", "val": "0x20"} ],
      "channels": [
        {
          "ch": 0,
          "_comment": "261Hz block=3 fnum=0x2B0",
          "init":    [ {"reg": "0xA0", "val": "0xB0"} ],
          "key_on":  [ {"reg": "0xB0", "val": "0x2E"} ],
          "key_off": [ {"reg": "0xB0", "val": "0x0E"} ]
        }
      ]
    }
  }
}
```

### トップレベルフィールド

| フィールド | 型 | 説明 |
|---|---|---|
| `sample_rate` | number | 読まない。サンプルレートは CLI `-r` かテストスイートの `sample_rate` で決まる |
| `global.note_ms` | number | デフォルト発音時間 (ms)。省略時 800 |
| `global.rest_ms` | number | デフォルト休符時間 (ms)。省略時 200 |
| `chips` | object | チップ定義マップ。キーはチップ名 |

### chips フィールド

チップ名は `FmEngine_GetSupportedChip` で列挙される文字列と一致させてください（大文字小文字を区別）。
プラグインで鳴らすときは、チップ名でテストスイートの `open` を引きます（[プラグインで鳴らす](#プラグインで鳴らす)）。

レジスタ値 (F-Number、トーン周期など) は `clock` のクロックを前提に書きます。エンジンは既定のクロックを持たないので、`clock` はチップごとに必ず指定します。

| フィールド | 型 | 説明 |
|---|---|---|
| `clock` | number | **必須**。マスタークロック (Hz)。省略したチップや 0 を指定したチップはスキップされる。プラグインで鳴らすときは、プラグインが答えたクロックと違うチップをスキップする |
| `gain` | number | L/R 共通ゲイン。省略時 1.0。プラグインで鳴らすときは掛からない |
| `gain_l` / `gain_r` | number | 左右独立ゲイン。指定時は `gain` より優先。プラグインで鳴らすときは掛からない |
| `init` | array | 初期化レジスタ列。チップ起動時に 1 回だけ書き込む |
| `channels` | array | チャンネル定義リスト |
| `"$ref"` | string | 同名チップの定義を参照先ファイルから読み込む |

### channels 要素フィールド

| フィールド | 型 | 説明 |
|---|---|---|
| `ch` | number | チャンネル番号 (表示用) |
| `port` | number | デフォルトポート番号。省略時 0 |
| `note_ms` | number | 発音時間 (ms)。省略時 `global.note_ms` |
| `rest_ms` | number | 休符時間 (ms)。省略時 `global.rest_ms` |
| `_comment` | string | コメント文字列 (表示用) |
| `init` | array | チャンネル初期化レジスタ列 |
| `key_on` | array | KEY ON レジスタ列 |
| `key_off` | array | KEY OFF レジスタ列 |

### レジスタ記述形式

```json
{ "reg": "0xA4", "val": "0x11", "port": 0 }
```

| フィールド | 型 | 説明 |
|---|---|---|
| `reg` | string | レジスタアドレス。10 進・16 進どちらも可 |
| `val` | string | 書き込む値。10 進・16 進どちらも可 |
| `port` | number | ポート番号。省略時はチャンネルの `port` 値。プラグインで鳴らすときは 0〜255 で、範囲外の書き込みは飛ばす |

### SCC と SCC+ のレジスタ番号

`reg` と `port` をどう解釈するかは、エンジンやプラグインが決めます。同梱の `scc.json` と `sccp.json` は、[DSAemuEngine](https://github.com/madscient/DSAemuEngine) の解釈に合わせ、実チップのレジスタ窓の中の位置を `reg` に書いています。

| チップ | `reg` が表すもの |
|---|---|
| `SCC` | レジスタ窓 0x9800〜0x98FF の中の位置。0x00〜0x7F 波形（4ch 目と 5ch 目は 0x60〜0x7F を共有）、0x80〜0x89 周波数、0x8A〜0x8E 音量、0x8F チャンネル有効、0xE0 変形 |
| `SCCP` | SCC+ モードのレジスタ窓 0xB800〜0xB8FF の中の位置。0x00〜0x9F 波形（5ch 独立）、0xA0〜0xA9 周波数、0xAA〜0xAE 音量、0xAF チャンネル有効、0xC0 変形 |

### $ref による外部参照

チップ定義に `"$ref": "other.json"` を指定すると、  
`other.json` 内の同名チップ定義を読み込んで置換します。`clock` も参照先の定義に書きます。  
`all.json` のように複数チップを束ねるファイルを作る際に使います。

```json
{
  "chips": {
    "OPNA": { "$ref": "opna.json" },
    "OPL2": { "$ref": "opl2.json" }
  }
}
```

循環参照は検出して無視されます（最大深さ 8）。

---

## テストスイートファイル

`test_suite` キーを持つ JSON です。  
複数のエンジン・サンプルレート・パッチの組み合わせを 1 ファイルで定義し、順番に自動実行できます。


### 構成例

```json
{
  "_comment": "テストスイートの例",
  "test_suite": [
    {
      "engine":      "YMFMEngine.dll",
      "sample_rate": 48000,
      "device":      "Realtek",
      "patches":     ["patches/opna.json", "patches/opm.json"]
    },
    {
      "engine":      "NukedEngineApi.dll",
      "sample_rate": 44100,
      "patches":     ["patches/opl2.json", "patches/opl3.json"]
    },
    {
      "engine":      "YMFMEngine.dll",
      "sample_rate": 48000,
      "output_wav":  "out/ymengine_opna.wav",
      "patches":     ["patches/opna.json"]
    },
    {
      "plugin":      "FitomEmuIF.dll",
      "profile":     "fmemuif_profile.json",
      "open":        { "OPM": { "type": "FMHWIF", "engine": "YMFMEngine", "chip": "OPM", "index": 0 } },
      "sample_rate": 48000,
      "output_wav":  "out/fitomemuif_opm.wav",
      "patches":     ["patches/opm.json"]
    },
    {
      "_comment": "engine/sample_rate/device を省略すると CLI オプションの値が使われる",
      "patches":  ["patches/all.json"]
    }
  ]
}
```

### test_suite エントリフィールド

| フィールド | 型 | 省略時の挙動 |
|---|---|---|
| `engine` | string | CLI `-e` の値、またはデフォルト DLL。`plugin` と一緒には書けない |
| `plugin` | string | 省略すると `engine` のエンジンで鳴らす。書くと IHWPlugin のプラグインで鳴らす |
| `profile` | string | プラグインのプロファイルのパス。省略するとプラグインが自分の既定の場所を探す。`plugin` が無いエントリには書けない |
| `open` | object | チップ名をキーに、`HWPlugin_Open` に渡す JSON を並べる。`plugin` が無いエントリには書けない |
| `sample_rate` | number | CLI `-r` の値、またはデフォルト 48000 |
| `device` | string | CLI `-d` の値、またはデフォルトデバイス。プラグインで鳴らすときは使わない |
| `patches` | string[] | **必須**。省略するとエントリがスキップされる |
| `output_wav` | string | WAV ファイルの出力パス。省略するとリアルタイム再生のみ |

書けない組み合わせのエントリと、`open` がオブジェクトでないエントリは、警告を出してスキップします。

パス（`engine`、`plugin`、`profile`、`patches`、`output_wav`）は、カレントディレクトリからの相対パスで解決します。スイートのファイルの場所は基準になりません。

### output_wav — WAV エクスポート動作

`output_wav` を指定したエントリはリアルタイム再生ではなく、オフラインレンダリングで WAV ファイルを生成します。

- フォーマット: 16-bit PCM、ステレオ、`sample_rate` で指定したレート
- 出力先ディレクトリが存在しない場合は自動作成されます
- レンダリング長は `patches` 内のすべてのチャンネルの `note_ms + rest_ms` 合計に基づきます
- `output_wav` がないエントリはリアルタイム再生します

### プラグインで鳴らす

`plugin` を書いたエントリは、[FITOM_X](https://github.com/madscient/FITOM_X) の IHWPlugin を実装したプラグインの DLL を読み、FITOM_X と同じ経路でパッチを鳴らします。エミュレータのプラグイン（[FitomEmuIF](https://github.com/madscient/FitomEmuIF) 等）も、実チップを鳴らすプラグインも使えます。

- チップごとに、`open` からチップ名で引いた JSON を `HWPlugin_Open` に渡します。`open` に無いチップはスキップします。JSON の欄はプラグインごとに違うので、各プラグインの文書を見てください
- チップの種類とクロックは、プラグインのプロファイルが決めます。プラグインが答えたクロックがパッチの `clock` と違うチップはスキップします
- パッチの `gain`、`gain_l`、`gain_r` は掛かりません
- 書き込みのアドレスは、上位 8bit が `port`、下位 8bit が `reg` です
- リアルタイム再生では、音はプラグインが出します。FMEngineTest は音声デバイスを開かず、`device` も使いません
- `output_wav` を書いたエントリは、プラグインが `HWPlugin_InitOffline` と `HWPlugin_Render` をエクスポートしているときだけ描画します。エクスポートしていないプラグイン（実チップを鳴らすもの等）では、そのエントリをスキップし、終わりの集計に数えます
- オフライン描画では、プラグインによって、書き込みの反映が次の 64 の倍数のフレームまで遅れることがあります（IHWPlugin の約束で許されている）。音の区切りは `note_ms` と `rest_ms` をサンプル数に直した位置で、64 の倍数には揃えていません

プラグインはエントリごとに読み込み、終わりに `HWPlugin_Shutdown`（あれば）を呼んでから外します。同じプラグインのリアルタイム再生とオフライン描画のエントリを、1 つのスイートに並べられます。

### CLI オプションとの優先順位

```
各フィールドの優先順位:  test_suite エントリ内の値  >  CLI オプション  >  デフォルト値
```

`plugin` を書いたエントリには、CLI `-e` は効きません。

コマンドラインには、パッチファイルとテストスイートファイルを混ぜて渡せます。
パッチファイルは先頭の 1 エントリにまとめて実行されます。
