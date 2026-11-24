# audit2 距離16対応差分パッチ（2026-11-20）

## 対象

添付された `audit2.zip` に対して作成。既存の `codes/`、`results/`、`vendor/` は変更しません。

変更する既存ファイル：

- `audit2/run.ps1`：`-D 16` を受け入れる
- `audit2/scripts/run_cli.py`：`--target 16` を受け入れる
- `audit2/audit.py`：重み16の探索時だけ追加カタログを選択し、再検証にも反映する

追加するファイル：

- `audit2/scripts/d16_patterns.py`：重み16カタログのSHA-256、数、元カタログとの一致を検査
- `audit2/patterns_extended/patterns_girth6_w16.txt`：元の `patterns_girth6.cpp 16` による生成結果
- `audit2/tests/test_d16.py`：制限・異常系・探索カタログ選択のテスト

**注意**：配布されたオリジナルC++探索器、オリジナル14以下のパターンカタログ、固定SHA-256の検証ロジックは改変していません。既存の監査履歴を削除・上書きしません。

## 監査の意味

- `-D 16 -LowerBoundOnly`: 重み14以下の物理非自明論理演算子を完全探索し、両側全rootが完了した場合のみ `d>=16` を証明します。元のW<=14カタログのみ使用します。
- `-D 16`（既定でexact試行）: 上記に加え、下界探索が終わった側で重み16の証人を探索します。追加した重み16カタログが必須です。
- 未完了、時間切れ、証拠の不足、カタログ破損はPASSになりません。
- 重み16の完全探索は計算量が大きく、`-Budget 600`で完了するとは限りません。
- 試行ごとに新しい不変の結果ディレクトリを作ります。途中から再開するCLIは追加していません。

## Windows PowerShell 5.1 での適用（コマンド貼付）

ZIPを `Downloads/audit2_D16_patch.zip` に保存した場合：

```powershell
$zip = "$HOME\Downloads\audit2_D16_patch.zip"
$unpack = "$HOME\Downloads\audit2_D16_patch_unpack"
$dst = "$HOME\Research\main_algs\audit2"
Expand-Archive -LiteralPath $zip -DestinationPath $unpack -Force
$src = Join-Path $unpack 'audit2'
$backup = Join-Path $dst ('_backup_before_D16_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Force -Path $backup | Out-Null
foreach ($rel in @('run.ps1','audit.py','scripts\run_cli.py')) {
  $oldPath = Join-Path $dst $rel
  $backupPath = Join-Path $backup $rel
  New-Item -ItemType Directory -Force -Path (Split-Path $backupPath -Parent) | Out-Null
  Copy-Item -LiteralPath $oldPath -Destination $backupPath -Force
}
foreach ($rel in @('run.ps1','audit.py','scripts\run_cli.py',
                  'scripts\d16_patterns.py','patterns_extended\patterns_girth6_w16.txt',
                  'tests\test_d16.py','PATCH_D16_README_JA.md')) {
  $dstPath = Join-Path $dst $rel
  New-Item -ItemType Directory -Force -Path (Split-Path $dstPath -Parent) | Out-Null
  Copy-Item -LiteralPath (Join-Path $src $rel) -Destination $dstPath -Force
}
# ダウンロードファイルの実行ブロックでrun.ps1が起動できない場合、内容を確認してから実行
Unblock-File -LiteralPath (Join-Path $dst 'run.ps1')
Set-Location $dst
py -3.12 .\audit.py check-original
py -3.12 -m unittest discover -s tests -v
```

## 実行例

まず重み14以下の完全探索（d>=16）。成功後に必要なら16の証人探索を別途実行します。

```powershell
Set-Location "$HOME\Research\main_algs\audit2"
.\run.ps1 -Seed 'P180_D16_P180_SEED_0001_66f998ed5829.json' -D 16 -Workers 8 -LowerBoundOnly -Budget 600
.\run.ps1 -Seed 'P180_D16_P180_SEED_0001_abe6aac19fd7.json' -D 16 -Workers 8 -LowerBoundOnly -Budget 600
```

厳密距離16の検査（重み16のパターン数81,678、非常に高コスト）：

```powershell
.\run.ps1 -Seed 'P180_D16_P180_SEED_0001_66f998ed5829.json' -D 16 -Workers 8 -Exact -Budget 1800
```

## カタログの来歴

元の `vendor/kurosawa_p192_distance_20260918/patterns_girth6.cpp`（SHA-256: `bffe5d5329654a6e5e5ac19ee17a1ee8e54f3308beca47e083297a88cb3a6a1c`）を **変更せず** `g++ -O3 -std=c++17` でコンパイルし、引数 `16` で生成しました。

拡張カタログのSHA-256：

`b7a909d11b0827d8cd5fba670bb878f5ab4d6e805c1708c237abb3c2df386401`

パターン数：W4=1、W6=2、W8=17、W10=61、W12=618、W14=5914、W16=81678、合計88291。元のW<=14の6613個は先頭行（件数ヘッダー）を除きバイト一致。拡張カタログを使う場合、検証器はSHA-256、総数、重み別件数、元データとの一致を確認します。

**重要な限界**：この監査の完全性は、元のC++パターン生成・列挙アルゴリズムの数学的正しさに依存します。追加カタログの生成と検算はその前提を独立に証明するものではありません。

## 実施したテスト

- Python単体テスト37件PASS。
- 元の教師提供ソースとパターンのSHA-256検査PASS。
- 元のC++探索器による24個の小規模総当たり自己テストPASS。
- 元のP192例に対する `--target 16` の短時間スモークテスト：終了コード2、`INCOMPLETE`、下界未証明（正常な安全側判定）。
- `--exact` のスモークテスト：重み16カタログを認識し、lowerが未完了ならexactをスキップ（安全側）。
- 模擬テストで、exact重み16の実行には拡張カタログが渡ることを確認。

**距離16の実際の全root探索が完了すること・P180の独立下界証明が得られることまでは未検証です。** `INCOMPLETE` の場合は計算上限の再設計が必要です。
