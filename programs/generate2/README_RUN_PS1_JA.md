# `run.ps1` からPとdを指定して実行する

Windows PowerShellから、このフォルダの `run.ps1` を使用する。元のPython構成・証明エンジンは変更していない。

## 1. 2つの設定だけ書き換えて実行

`run.ps1` 冒頭の `param` にある次の2行を編集する。

```powershell
[int]$P = 132,
[ValidateSet(10,12,14)][int]$D = 14,
```

たとえばP=128、d>=12ならそれぞれ128、12とし、次のコマンドを実行する。

```powershell
Set-Location "$HOME\Downloads\APM_SEED_TO_DABC_GENERAL_V1"
.\run.ps1
```

PowerShellの実行ポリシーが拒否した場合に限り、以下を使用する（ユーザー設定を変更しない）。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run.ps1
```

## 2. 編集せずに起動時の引数を指定する

```powershell
.\run.ps1 -P 136 -D 14
.\run.ps1 -P 132 -D 12 -Workers 8 -MaxSeeds 10
```

`-P`, `-D` など起動時の指定は、ファイル内デフォルト値より優先される。

## 3. 入力の範囲と判定上の注意

- `J=3, L=12` 固定。
- `P` は12以上の4の倍数だけ。
- `D` は `10`, `12`, `14` のみ。`16` 以上は未対応。
- DABCの距離保証は、root列挙・障害条件導出の完全性に依存する条件付き下界であり、厳密値 `d=14` の独立監査は含まない。
- 初期seedの生成は制約付き擬似乱数。成功時は改良後のAPM係数を保存。
- `full_half`（各係数に `+P/2`）変更族のみ。

## 4. 保存先

デフォルトは `%USERPROFILE%\Downloads\APM_GENERAL_RUNS\P{P}_D{D}`。

例：`P=132, D=14` は `Downloads\APM_GENERAL_RUNS\P132_D14`。

- `generated/`：初期seed。
- `runs/`：DABC実行結果、ログ、チェックポイント。
- `../codes/`（`main_algs/codes/`）：**デフォルトで**構成成功時の `P,J,L,a,b,c,d,original_claims` JSONを保存。異なるseedはファイル名で区別。`generated/` の初期seedは保存しない。
- `P132_D14_RESULTS.csv`：seedごとの結果。

任意の出力先を使う場合：

```powershell
.\run.ps1 -P 132 -D 14 -Out "$HOME\Downloads\MyAPM\P132_D14"
```

`main_algs/generate2` と `main_algs/codes` は兄弟フォルダです。`-CoefficientsDir` を省略すると `main_algs/codes/` に保存します。別の場所に保存したいときだけ次のように指定する：

```powershell
.\run.ps1 -P 132 -D 14 -CoefficientsDir "$HOME\Downloads\APM_D14_COEFFICIENTS"
```

**重要:** `generated/` は初期seedであり、監査対象はDABC構成が成功し、Cの検証がPASSした後の改良係数に限定される。監査は生成時に自動実行されない。保存されたファイル名を `audit/run.ps1 -File <name>.json -Workers 8` に渡して独立監査する。

## 5. 再開・注意点

同じ条件で `run.ps1` を再実行すると保存済みチェックポイントから再開する。ただし、再開時に `P`, `D`, `RngSeed`, `Strategy`, `DrawsPerSlope`, `Out` を変えないこと。Pまたはdを変えると、デフォルトで別の出力フォルダになる。

SSH切断後も継続する場合は、別途同梱の `register_apm_task.ps1` でWindowsタスクを登録する。`run.ps1` で同じ出力フォルダへ並列実行しないこと。

本コマンドはインタラクティブ実行。実行コード `0` は構成成功、`2` は設定したseed件数上限、`3` はseed生成試行数の上限、`4` は未決定・一時停止（後で再開）を意味する。
