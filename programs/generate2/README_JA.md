# Pと目標距離dを指定するseed生成→DABC構成器

## 対象と限界

- 固定 `J=3, L=12`。`P>=12` かつ **4の倍数**のみ。目標距離 `d=10,12,14` のみ。
- 必ず新しく初期seedを擬似乱数生成する。生成条件は A30, 非可換B, Ψ3非零, X/Z双方4-cycle無し, 物理CSS, 正のk。既存成功係数は生成に使用しない。
- seedごとに独立して D→A(W12完全基底列挙)→B(指定dまでの障害回避)→C(条件付き監査)を実施。複数seed間でrootカタログは共有しない。
- CSS保存の変更候補は **24係数の独立な+P/2変更 `full_half`** のみ。「この族で解なし」から「そのPで不可能」を主張しない。
- seed生成は偏りのある制約付き擬似ランダム。一様ランダムではない。P=136とP=140は旧版のmultiplier armを維持。他のPにはPの因数を使うpoolを動的生成する。
- **距離保証はDABC列挙器・アフィン障害条件導出器の正しさと完全性を前提とする**。完成した物理行列の独立完全距離探索はこのツールでは実施しない。d=14という厳密な等号を主張しない。
- あるseedが `PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY` と判定された場合にのみ次のseedを新規生成。未完了時は同じseedを再開し、勝手に次へ飛ばさない。最初の条件付き構成成功で終了。

## 最も簡単な実行方法（run.ps1）

`run.ps1` 冒頭の `[int]$P = 132` と `[int]$D = 14` を編集し、`.\run.ps1` で実行できます。
また `.\run.ps1 -P 136 -D 14` とコマンドライン指定も可能です。詳細は `README_RUN_PS1_JA.md` を参照。

## 実行方法（Windows PowerShell）

```powershell
Set-Location "$HOME\Downloads"
Expand-Archive .\APM_SEED_TO_DABC_GENERAL_V1.zip -DestinationPath . -Force
Set-Location .\APM_SEED_TO_DABC_GENERAL_V1
py -3.12 .\test_general_pipeline.py
py -3.12 .\test_target_distance.py
```

### 例：P=132,d>=14

```powershell
$out="$HOME\Downloads\APM_GENERAL_RUNS\P132_D14"
py -3.12 -u .\run_apm_seed_to_dabc.py `
 --P 132 --d 14 --out $out --rng-seed 20261107 --strategy balanced `
 --max-seeds 20 --workers 12 --root-batch 12 `
 --node-limit 3000000 --seconds-limit 120 --max-rounds 0
```

### 軽量な試験実行

`--max-seeds 1 --workers 2 --root-batch 2 --node-limit 10000 --seconds-limit 5 --max-rounds 1`。
短い試験実行の `PARTIAL_SAFE_TO_RESUME` は失敗でも成功でもない。続けて同じ `--out` に本実行コマンドを用いる。

### 他の目標距離

`--d 10` なら重み8以下、`--d 12` なら重み10以下、`--d 14` なら重み12以下の障害を回避。基底カタログは初版ではどれもW12まで完全列挙する。

**`d>=16` は未実装**。**Pが4の倍数でない場合も未対応**。入力時に拒否し、距離保証を返さない。

### 結果確認

```powershell
Import-Csv "$out\P132_D14_RESULTS.csv" |
  Select-Object seed_id,status,certified_lower_bound,result_dir |
  Format-Table -AutoSize
Get-Content "$out\runs\P132_SEED_0001\GENERAL_STATUS.json" -Raw
```

成功時のみ `out\COEFFICIENTS` にユーザー指定のJSON形式で係数を保存する。

**JSONのフィールド**: `P`, `J`, `L`, `a`, `b`, `c`, `d`, `original_claims`（内部 `n`, `k`, `d`）。`a,b,c,d` は完成した6要素の係数配列。存在しない値のサンプルJSONは同梱しない。

実出力にはC監査を通過した24係数と物理検査行列のrankから得られたn,kが入る。同じPでもseed IDと係数ハッシュを含む別ファイル名になる。

### 再開 / SSH切断

再開は**全く同じ `--out`,`--P`,`--d`,`--rng-seed`,`--strategy`,`--draws-per-slope`** で実行する。異なるP/dは必ず別フォルダ。

SSH切断耐性が必要なら、管理者PowerShellで以下を使用する（同一outで通常実行中なら登録しない）。

```powershell
.\register_apm_task.ps1 -P 132 -D 14 -Workers 12 -MaxSeeds 20
Get-ScheduledTask -TaskName 'APM_P132_D14' | Select-Object TaskName,State
```

停止は `Stop-ScheduledTask`。子Pythonが残る場合は**ABC1000など別の研究実行と混同せずコマンドライン・親PID確認後に終了**する。既存 `APM_DABC_ABC1000` とP136/P140のタスクは変更しない。

### 推奨の試験

1. `py -3.12 .\test_general_pipeline.py`
2. `py -3.12 .\test_target_distance.py`
3. `py -3.12 .\test_DABC_integration.py`
4. 初回P/dで短い試験実行、次に本実行。

## ステータス

- `CONSTRUCTED_AND_C_AUDITED`: 完全カタログと条件付きC監査PASS。独立物理最小距離の証明ではない。
- `PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY`: そのseedの`full_half`変更族での証明付き解なし。
- `PARTIAL_SAFE_TO_RESUME`: 段階A未完了。再開対象。
- `UNDECIDED_OR_FAILED_NO_CERTIFICATE`: 数学的には未確定。ログを調査。

## 保存先

`out\generated`: 初期seed JSON。`out\runs\Pxxx_SEED_0001`: 個別DABC実行チェックポイント・監査書類。`out\COEFFICIENTS`: 成功時だけ最終係数JSON。`out\Pxxx_Dyy_RESULTS.csv`: 実行一覧。
