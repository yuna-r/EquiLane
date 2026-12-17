# EquiLane

[日本語](README.md) | [English](README.en.md)

**Intel Intrinsicsが、他のCPU向けに正しくポートされているかを検証するツールです。**

Intel Intrinsics GuideとIntel側の実行結果を基準に、OpenPOWER・ARM64 NEON・RISC-V RVVの
移植実装が同じ振る舞いを再現できているか確認します。268操作の実装、入力生成、ビット単位の比較、
不一致の再実行、HTMLレポートを収録しています。

**268操作はIntel Intrinsics Guide全体ではありません。** 標準のSSE/SSE2スイートはGuide 3.6.9の7,126名称のうち268名称を登録しています。
SVMLを除くSSEには未登録78名称、SSE2には未登録46名称があります。別名・マクロも名称ごとに数えた
[収録範囲と未登録一覧](documentation/intrinsic-coverage.json)を公開しています。

[公開ガイド・レポート](https://yuna-r.github.io/EquiLane/)

## 追加1,895候補の実行結果

既存268操作とは別の **SIMDe pure-value拡張1,895候補** を、同じ60,392入力で4環境にかけました。
全候補のビルドと結果採取を完了しています。Intel列はCPU guardを通過した実intrinsicの結果です。

| 環境 | Cを実行できた候補 | `ok`入力 | CPU未対応 |
|---|---:|---:|---:|
| Intel | 552 / 1,895 | 17,540 | 1,343候補・42,852入力 |
| ARM64 | 1,895 / 1,895 | 60,392 | 0 |
| OpenPOWER | 1,895 / 1,895 | 60,392 | 0 |
| RISC-V64 | 1,895 / 1,895 | 60,392 | 0 |

Intelと両方で実行できた17,540入力の戻り値をbyte単位で比較し、ARM64で1,008件、
OpenPOWERで981件、RISC-V64で1,735件のraw差分を記録しました。
近似reciprocal/rsqrtの許容誤差や、castの未定義上位bitについては、各APIの仕様に沿った評価が残っています。
FP例外flagsは診断情報として別に記録しています。実行完了と仕様適合の判定は区別して確認してください。

[ブラウザで読む実行レポート](https://yuna-r.github.io/EquiLane/extended/) · [English](https://yuna-r.github.io/EquiLane/extended/index.en.html)

HTML上で関数を検索し、入力・Intel・移植先の戻り値を確認できます。
[保存版HTML](reports/extended-1895/index.html)と[実測集計JSON](reports/extended-1895/execution-summary.json)も収録しています。

Docker VMM切り替え後の同じUbuntu環境でもAVX-512は公開されず、直接実行するとSIGILLになりました。`QEMU_CPU=max`でも同じで、現在のx86エミュレーションの制限です。[診断記録](documentation/intel-cpu-diagnosis.json)に測定値を保存しています。

Guide全7,126名称の対応は未完了です。masked・FP16・AMXを含むその他の開発は一時停止を維持しています。
[チェックポイントの状態](documentation/pause-status.json)に完了範囲と残作業を記録しています。

## まず4環境で比較する

検証環境は **Ubuntu 26.04 LTS のDocker** に揃えています。
DockerとBuildxを用意し、このリポジトリのルートで実行してください。
異種CPUを動かすための設定は [Dockerガイド](docker/guide.json) にあります。

```sh
./docker/run.sh all
```

各イメージのビルド、C実装の実行、Intelとの比較を行います。
初回はコンパイラなどの準備に時間がかかります。完了後、次のファイルを開きます。

```text
artifacts/docker/pipeline-report.html
```

| 対象 | C実装の命令セット | Docker platform |
|---|---|---|
| Intel | SSE2 | `linux/amd64` |
| OpenPOWER | POWER8 / VSX | `linux/ppc64le` |
| ARM64 | NEON | `linux/arm64` |
| RISC-V64 | RVV 1.0 | `linux/riscv64` |

ホストと同じCPUは直接、異なるCPUはエミュレータで実行します。
エミュレータの結果は、その実行環境での観測として記録します。
全種類の物理CPUを揃えて測定した結果ではありません。

## Intel Intrinsics Guideから結果を読む

たとえば `_mm_add_pd` を調べる場合は、次の順に辿れます。

1. Guideのprototypeで引数と戻り値を、Operationで計算内容を確認する。
2. EquiLaneの [add-f64x2のcase](10_official_suite/cases/add-f64x2.py) で、入力型・比較方法・各対象のsymbolを確認する。
3. レポートでそのcaseを探し、Intelと比較対象の出力を見る。不一致なら入力値・期待ビット・実測ビットを辿る。

Guideのintrinsic名と、EquiLaneのcase ID・実装symbolを対応付けています。
GuideにあるISA情報と、各CPU向け実装の必要ISAはそれぞれ記録します。
NaNの符号・payload、signed zeroなどの差も、そのまま比較結果に残します。

**終了コード1は、検証した範囲でIntel側と一致しない結果が見つかったことを表します。**
ケース契約が要求する振る舞いを満たしているか、移植実装を確認する必要があります。
レポートの実行エラー・unsupported・入力不正は別に表示されるので、まずどの種類の結果か確認してください。

## アプリのIntrinsic呼び出しをそのまま検証する

既存のCコードは、次のようにIntelのヘッダー名と関数名を使ったままビルドできます。

```c
#include <xmmintrin.h>

void divide4(float *out, const float *a, const float *b)
{
    _mm_storeu_ps(out, _mm_div_ps(_mm_loadu_ps(a), _mm_loadu_ps(b)));
}
```

LinuxのClangで、アプリのCMake設定に次の2行を追加します。下の例ではアプリのターゲット名を `app` としています。

```cmake
add_subdirectory(path/to/EquiLane equilane-build EXCLUDE_FROM_ALL)
target_link_libraries(app PRIVATE EquiLane::compat)
```

IntelではClang標準のヘッダーを使います。ARM64・OpenPOWER・RISC-Vでは
[互換ヘッダー](include/equilane/compat) と、各CPU向けの6つのC実装をまとめた静的ライブラリを使います。
`xmmintrin.h`、`emmintrin.h`、`immintrin.h` から標準268操作を呼び出せます。
範囲は収録済みのSSE/SSE2操作です。AVXや、アプリ内のx86専用アセンブリ、CPU判定による分岐は対象外です。

```sh
./docker/run.sh compat
```

結果は `artifacts/docker-compat/compat/report.html` でIntrinsic名から検索できます。
同じ入力を使い、各CPUで直接呼んだ場合とヘッダー経由の差、さらに各経路でIntelと比較した差をそれぞれ集計します。
終了コードは一致が0、不一致が1、検証未完了が2です。
[共通のCサンプル](examples/compat/intrinsics.c) は `-O0` と `-O2`、2種類のヘッダー順で実行し、
非整列ロード・除算・ストアを組み合わせた結果や、2引数の `_mm_sqrt_sd` の上位レーンも検査します。

個別に実行する場合は `run-native --compat` を指定します。再現バンドルの `replay` は元の呼び出し経路を選びます。
ケース定義を更新したときは、リポジトリのルートで `PYTHONPATH=src python3 -m equilane.compat_headers` を実行して
ヘッダーを再生成します。`--check` を付けると差分の有無だけを検査できます。

### GCC付属のPowerPC向け除算も試す

GCC 15.2のPowerPC向け [`_mm_div_ps`](https://github.com/gcc-mirror/gcc/blob/releases/gcc-15.2.0/gcc/config/rs6000/xmmintrin.h#L367-L371) と
[`_mm_div_pd`](https://github.com/gcc-mirror/gcc/blob/releases/gcc-15.2.0/gcc/config/rs6000/emmintrin.h#L309-L313) は、いずれもベクトルの `/` を使っています。
`compat` の完了後、[同じ2つの関数を呼ぶCコード](examples/compat/packed_division.c) を
コンテナのGCC付属ヘッダーでビルドし、保存済みのIntel・EquiLaneの結果と照合できます。
次はOpenPOWERをエミュレートするホストでの例です。

```sh
docker run --rm --platform linux/ppc64le -e QEMU_CPU=power9 \
  -v "$PWD/artifacts/docker-compat:/results" equilane/ubuntu26.04:openpower \
  python3 tools/compare_gcc_division.py --directory /results
```

`artifacts/docker-compat/compat/gcc-division/report.html` に、生成命令、戻り値、例外の種類が表示されます。
Intelとの差があれば終了コードは1です。EquiLaneは除算後にNaNの符号やペイロードを補正しているため、
同じ除算命令を使っていてもGCCの結果と差が出ることがあります。

## 何件を、どの経路で調べるか

`all` は、標準268操作とIntel・OpenPOWER用の追加5操作を実行します。

| 経路 | 既定の入力数 | 主な成果物 |
|---|---:|---|
| raw C wrapperを直接呼ぶ | 268操作 × 3入力 = 804件 / 対象 | `<role>/outputs.jsonl`、`compare-<role>.json` |
| 共通C ABIへJSON入力を渡す | 265操作 × 8入力 + setzero 3入力 = 2,123件 / 対象 | `native/<role>/`、`canonical/compare-<role>/` |
| AVX / AVX2の共通C ABI | 5操作 × 8入力 = 40件 / Intel・OpenPOWER | `avx/native/`、`avx/canonical/compare-openpower/` |

共通C ABIでは、実行前にCPU機能と5種類の例外フラグの個別設定・消去を検査します。
隔離したworkerで演算直前にFP制御レジスタを読み戻し、フラグをクリアします。
ビルド証跡と、case・symbol・入力・結果を結ぶtraceabilityも保存します。
RISC-V以外のDockerホストでは、VLEN 128 / 256の両方を確認します。
件数と成否の機械可読な集計は `pipeline-summary.json` にあります。

### 浮動小数点例外の読み方

標準268操作のうち、浮動小数点の算術・比較・変換など **107操作** で例外の種類も比較します。
残りの161操作は整数演算やビット単位の移動などです。既定の8入力では、Intelの期待値を固定した
**176件の回帰入力** が含まれます。最近接偶数丸めで、無効演算、ゼロ除算、オーバーフロー、
アンダーフロー、不正確の各例外と、複数の例外が同時に発生する場合、例外なしの場合を検査します。
smokeを手動で1〜6入力に減らすと、回帰入力の一部だけが対象になります。変更前の入力と結果は再生成してください。

たとえば `1.0 / 0.0` の結果がともに正の無限大でも、片方だけに `divide-by-zero` があれば不一致です。
`canonical/compare-<role>/summary.json` の `fp_exceptions.flags_only_inputs` が例外だけの不一致件数です。
`missing` と `extra` はIntelを基準に例外の種類ごとに数えます。Intel側で回帰の期待値が崩れた場合は
`reference-error.json` を残し、対象CPUとの比較を中止します。raw wrapperは出力バイトのみを比較します。

ARM64 Dockerホストでは、Intelの共通C ABIに既定で `qemu-x86_64` を使います。
`EQUILANE_INTEL_QEMU=0` でDockerの既定の変換経路に戻せます。変換経路によってNaNの符号や例外に差が出ることがあります。
AVX / AVX2はIntelのCPUIDとXGETBVで使用可否を調べ、OpenPOWERでは256ビットを128ビットずつに分けます。
標準プロジェクトでは再実行時にAVX用の定義を自動選択します。明示する場合は `--cases 10_official_suite/avx` を使います。

### 大量入力と再現

移植の見落としを詳しく探す場合は、境界値を増やした `adversarial` を選べます。

```sh
EQUILANE_PROFILE=adversarial ./docker/run.sh all artifacts/adversarial
```

標準268操作では既定で **1対象あたり135,427入力**、通常の8入力設定の約63.8倍を実行します。264操作は512入力、3つのsetzero操作は各1入力、
入力が8bit値1個の `_mm_set1_epi8` は、存在する全256入力を調べます。
整数の桁あふれ境界・各bit・レーン順序、±0・subnormal・NaNの符号とpayload、
変換や丸めの境界、許可済みの全即値、非整列メモリと前後の保護領域を含めます。
同じ入力を全対象へ渡すため、Intelに対する移植の不一致を再現できます。

入力側の `adversarial-coverage.json` には、実際に含めた入力のhashと、
各検証軸の収録数・未収録の境界値を保存します。512入力で全組合せを網羅したという意味ではありません。
さらに増やす場合は `EQUILANE_COUNT_PER_CASE=2048` などを追加できます。
この収録率と、C実装を実行して一致した割合は別に確認してください。
大量の不一致も全件判定し、`differences.jsonl` へ保存します。
再実行用バンドルも既定で全不一致分を保存します。`compare-results --failure-limit N` で件数を絞れます。
adversarialのHTML詳細は既定で先頭128件を表示します。再実行前には、使用したISAとその依存先をローカル定義と照合します。

`run-native` は検証済みの入力を一時SQLiteに保存し、最大2,048件ずつ処理します。
実行全体を継続できない場合、出力先に `runner-attempt.json` を残します。
`validate-artifact --kind attempt --manifest <path> --input <vectors>` は有効な失敗記録で終了コード4を返します。
`EQUILANE_CI_URL` にCI実行URLを設定すると、標準スイートのIntelとOpenPOWERを結ぶ `traceability.json` も生成します。
GitHub ActionsのsmokeではJUnitと失敗時の再現用ファイルを回収します。

テスト工程までまとめて実行する場合：

```sh
./docker/run.sh verify
```

`verify` は、互換ヘッダーの検証、各CPU向けのCMake/CTest、Python回帰、ブラウザ動作、sanitizer、cross buildを追加します。
portable modelにはNaN・丸め処理の既知の不一致があります。これらも検証結果に残すため、
工程が動作していても結果全体が不一致になる場合があります。

## 開発用の画面を使う

```sh
docker compose up --build studio
```

[localhost:8765](http://localhost:8765) で入力生成やレポート表示を試せます。
Studioの `check` は、共通Pythonモデルを使う開発用fixtureです。
4種類のC実装を比較する場合は `docker/run.sh` を使います。

Python 3.11以上の環境へ直接インストールすることもできます。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
equilane check --target all --showcase-report
```

![Intel→ARM64移植適合性レポートの抜粋](assets/showcase-report-preview.svg)

## 詳しく調べる・ケースを追加する

- [Dockerの設定と実行方法](docker/guide.json)
- [開発・case追加・native replayの手順](documentation/development.json)
- [native機能と検証の記録](documentation/native-status.json)
- [全工程の完了条件と証跡](documentation/native-contract.json)
- [既知の不一致の詳細](MISMATCH_REPORT.md)

従来の `ioitf` コマンド、Python import、`ioitf.toml` も利用できます。
成果物の `ioitf.*` 識別子とC ABIは互換性のため維持しています。
READMEはパッケージの説明ファイルとして使い、詳細な仕様・検証記録はJSONにまとめています。

原案：[daisukeokaoss](https://github.com/daisukeokaoss) ·
[仕様書](https://github.com/daisukeokaoss/ToukaSpecification/blob/a4d888dfdca53d4335a6051bea9df8b9fda9bf35/README.md) · [Apache-2.0](LICENSE)

仕様書submoduleは元のMITライセンスです。著作権表示は [NOTICE](NOTICE) を参照してください。
