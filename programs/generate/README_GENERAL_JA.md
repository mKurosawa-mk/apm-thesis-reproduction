# APM_DABC_GENERAL_V1 — 単一seed入力からの自動 D→A→B→C

2026-11-04。Python 3.12 / Windows 10+ / 標準ライブラリのみ。

## できることと対象範囲

- **入力**：単一seedの配列 `a,b,c,d`、リフティング次数 `P`。基準対象は `(J,L,P)=(3,12,192)`、目標 `d>=14`。この実装の A/B/C は `J=3,L=12, d>=14` 専用。P は4の倍数を許すが、完走実例は主にP192。
- **変更方向**：指定がなければ全24係数に対する独立の `+P/2`（`full_half`）。指定入力に `modification_family` があれば保持（`phase67_11bit` または `custom_half` も可）。**任意の係数を自由に変更する構成法ではない**。
- **初期ABC**：初期seed自体のABCは必須ではない。A30を半周期変更で修復できなければ、変更族内に解がないと早期判定。Dの既知定理を使うのは初期ABCが適合する場合のみで、それ以外はDをスキップしてA/Bの完全判定を目指す。
- **D**：改善不能十分条件のみ。`UNDECIDED` ならAへ。任意seedの全ての改善不能をDだけで排除するとは主張しない。
- **A**：入力seedから法P/2の両基底行列を**再計算**。証明済みの並進対称性でcanonical rootを縮約し、構造的枝刈りでW<=12の極小核支持を完全列挙。全rootが完了してから全核語を復元し、二重被覆のアフィン持上げ・スタビライザ商の全障害を導出する。
- **B**：生成した安全アフィン空間の全マスクを必要に応じて列挙し、最終係数のA/B/C4条件を確認。`--max-candidate-attempts 0` で全方向を検査する。解が無ければ「**指定変更族内で不存在**」。
- **C**：証明書、生成障害条件、全root、CSS・C4・rankを独立の実装で検査。**正の距離下界は、完全性と列挙・導出エンジンの正当性を前提とした計算機補助証明**。独立のフル物理距離探索ではない。Active-Latent Breakingの独立検証は含まない。

## 使い方

ZIPを `$HOME\Downloads` に保存し、PowerShell 5.1で：

```powershell
Set-Location "$HOME\Downloads"
Expand-Archive -LiteralPath .\APM_DABC_GENERAL_V1.zip -DestinationPath . -Force
Set-Location .\APM_DABC_GENERAL_V1
py -3.12 .\test_general_seed.py
```

seedファイル（例 `my_random_seed.json`）：

```json
{
  "P": 192,
  "J": 3,
  "L": 12,
  "a": [5,157,145,1,73,169],
  "b": [9,159,116,96,2,10],
  "c": [145,97,169,1,85,121],
  "d": [84,24,90,112,141,174]
}
```

**この配列は入力形式の例であり、任意のランダムseedの成功を保証しません。** 各 `a,c` 成分は法Pで可逆である必要があります。既存形式 `{"seed": {"a": [...], ...}, "P": 192}` でも可。

```powershell
py -3.12 .\run_general_seed.py `
  --input "$HOME\Downloads\my_random_seed.json" `
  --out "$HOME\Downloads\APM_GENERAL_RUNS\seed001" `
  --workers 8 `
  --root-batch 24 `
  --node-limit 3000000 `
  --seconds-limit 120
```

上記は、Dで排除されないseedならAをチェックポイント付きで継続し、Aの完了後、B→Cへ自動進行します。進捗報告は `GENERAL_STATUS.json` と `run_general.log` に書き込みます。**rootごとの中断再開が可能です**。

実際のWindowsバッチ実行：

```powershell
.\run_general_from_windows.cmd "$HOME\Downloads\my_random_seed.json" "$HOME\Downloads\APM_GENERAL_RUNS\seed001"
```

SSHを閉じても継続したい場合は、このコマンドをSSH端末ではなくWindowsタスクスケジューラから起動すること。既存の `APM_D14_Continue` と同じ出力フォルダを**同時**に使用しないこと。

## 中断・再開と試験実行

**同じseed・同じP・同じ変更族・同じ出力先**で再実行すれば、同じrootの保存済み進捗を再開します。別seedや別変更族の結果は入力ハッシュで拒否されます。

最初は1ラウンドだけ試せます。

```powershell
py -3.12 .\run_general_seed.py `
  --input .\seed_example.json `
  --out .\runs\trial01 `
  --root-batch 1 --node-limit 10000 --seconds-limit 5 `
  --workers 2 --max-rounds 1
```

`--max-rounds 0`（デフォルト）は、Aが完了するまで自動反復します。0秒・0ノードの制限は各rootに対して無制限。安全性のため通常は制限付きラウンドを推奨します。`--max-kernel-dim 12` が商計算のデフォルトで、制限超過は**証明を発行せず停止**します。必要なら値を大きくしてください（核次元に対して指数計算・メモリが必要）。`--max-kernel-dim 0` はこの制限を外しますが、高次元ではメモリ枯渇の危険があります。

独立な24ビット変更族が重い場合は `--family phase67_11bit` とすることもできますが、**11ビット族で解が無いことは24ビット族で解が無いことを意味しません**。

## 出力ステータス

| `GENERAL_STATUS.json` | 意味 |
| --- | --- |
| `CONSTRUCTED_AND_C_AUDITED` | 係数を構成し、条件付きC証明書の再検証に成功 |
| `PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY` | 指定変更族内で解が存在しないことを証明（DまたはA/B） |
| `NO_VALID_A30_IN_SPECIFIED_FAMILY` | 半周期変更ではA30条件を満たせない（より広い変更族への主張なし） |
| `PARTIAL_SAFE_TO_RESUME` | Aの一部だけ完了。証明書なし。再開可能 |
| `UNDECIDED_OR_FAILED_NO_CERTIFICATE` | 計算資源やC監査などで未確定。正の距離証明なし |
| `INVALID_INPUT` | 入力形式・パラメータが不適合 |

`result.json` と `DABC_pipeline_status.json` は従来の出力。`C_independent_audit.json` がある場合も `result` が実際にPASSか確認すること。

## テストの範囲と限界

この配布版で確認したこと：

- 一般入力 `{a,b,c,d}`、入力由来の `custom_half`、`full_half` 24方向の生成。
- 同じ入力からのAのroot探索の部分実行・進捗保存・中断時の**距離保証拒否**。
- D2の既知反例への適用と `NO_GO_CERTIFIED`。
- A30を修復できない任意係数への変更族内非適合判定。
- 別seedによるチェックポイント流用の拒否。
- 既存のDの代数テスト、並進軌道検証、枝刈りDFSの小モデル総当たり比較、Cの条件改ざん拒否テスト。

**未確認：新しい独立ランダムseedからの完全なA→B→C完走**。今回の作業では全rootに数時間以上を要するため、過去の計算済み核語・障害条件・証明書を再利用して成功を装っていません。従って、ソースと制御フローは統合済みですが、新規seedに対する完全なエンドツーエンド検証は研究PC側で行ってください。計算・メモリの制約がある場合、アルゴリズムが有限であっても実用時間内に結論が出る保証はありません。

## 数学的射程

本プログラムの成功・不存在の判定はいずれも、**入力seedを固定し、指定した `+P/2` 変更族の中での結論**です。全APM係数空間における構成可能性の一般判定ではありません。距離下界保証は元の二重被覆の必要十分定理と、根付き回路列挙・持上げ・商判定の実装の完全性に依存します。これは新たな普遍的構成可能性定理の主張ではありません。
