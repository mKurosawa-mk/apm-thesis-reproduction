# generate2：目標距離を満たす符号を1件だけ出力するモード

**仕様：** `run.ps1 -P 132 -D 12 -Workers 8` のように実行すると、seedを独立に生成し、D→A→B→Cを順番に実行します。指定変更族 `full_half` について**最初に条件付きC監査PASS（`CONSTRUCTED_AND_C_AUDITED`）になった符号1件のみ**を、`main_algs/codes` に係数JSONとして保存して終了します。

- `-MaxSeeds 0` が新しいデフォルト：**seed件数の上限なし**。成功を必ず保証するわけではなく、探索は長時間続く可能性があります。`Ctrl+C` で中断でき、同じ引数と出力先で再開できます。
- `-MaxSeeds 100` のようにすると100件で打ち切ります。ただし、100件目までに成功したらその時点で終了します。
- `NO_GO_CERTIFIED` と確定したseedだけ次へ進みます。`UNDECIDED`、時間制限などの部分結果は成功扱いせず、そのseedの再開のために終了します。重いrootには `-NodeLimit` や `-SecondsLimit` を増やし、**同じ出力先**で再実行してください。
- 完全に成功した場合だけ `COEFFICIENTS_EXPORTED ...json` と `FINAL ONE_CODE_SUCCESS ...` が出ます。`C_independent_audit.json` の `PASS_CONDITIONAL_C_CERTIFICATE_AUDIT` を再確認します。
- 係数JSONは `P,J,L,a,b,c,d,original_claims` だけを持ちます。`original_claims.d` は `>=12` などの**条件付き距離下界**で、独立物理監査による厳密距離 `d=12` の主張ではありません。
- `generated/`、`runs/`、`RESULTS.csv` は**失敗seedも含むチェックポイント・内部ログ**として残ります。「符号1件」とは正式にエクスポートする**改善後の係数JSONが1件**という意味であり、内部実験ファイルが1個だけになるわけではありません。過去の `main_algs/codes` や `main_algs/audit/codes` の既存ファイルは削除しません。
- 同じ `P,d,RngSeed,Strategy,DrawsPerSlope,StageA,Out` で再開します。実行中にファイルを上書きしないでください。新しい実験は別の `-Out` に分離してください。

## 実行例

```powershell
# generate2 ディレクトリで
.\run.ps1 -P 132 -D 12 -Workers 8

# 最大100 seed に制限する場合
.\run.ps1 -P 136 -D 14 -Workers 8 -MaxSeeds 100

# 監査入力用コードを個別のフォルダへ隔離したい場合
.\run.ps1 -P 132 -D 12 -Workers 8 -CoefficientsDir "$HOME\Downloads\P132_D12_ONE_CODE"
```

既に生成済みの `APM_GENERAL_RUNS_OKADA/P132_D12` にあるステータスとチェックポイントは再利用できます。既に成功済みなら新しいseedを作らず、同じ1件のJSONを再出力します。

## 対応範囲

`J=3,L=12`、`P` は4の倍数で `P>=12`、`d` は `10,12,14`。`StageA=okada` は `P<=212`（法 `P/2` の行数 `3P/2<=320`）です。目標距離以下の証人を独立探索する処理はこのプログラムでは実施しません。

## 保存先の仕様（2026-11-17修正版）

`main_algs/generate2/run.ps1` なら、デフォルト保存先は `main_algs/codes` です。
`-CoefficientsDir` を渡したときだけ指定先へ保存します。
Pythonを直接実行した場合も同じデフォルトです。監査プログラムは実行しません。
以前の版で `main_algs/audit/codes` に保存したJSONは自動的には移動・削除しません。
既存の成功結果とチェックポイントを保ったまま同じコマンドを再実行すると、
成功済みの1件の係数JSONを新しい保存先へエクスポートできます。
ただし、同時に二重実行しないでください。
