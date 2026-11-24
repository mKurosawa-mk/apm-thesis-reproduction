# 段階D：既知の3つの改善不能十分条件を実装（2026-11-03）

研究の正式な処理順は **D（低コスト早期排除）→ A（完全障害条件）→ B（係数選択）→ C（距離保証証明）** です。
この配布版は既存V5を基に、**Dだけを独立実行できる** `--stage seed-nogo` を追加しました。
`--stage construct` の入口にもDを組み込み、Dが改善不能と証明したときはA以降を実行しません。
既存V5の `--stage screen` は後方互換のため従来の簡易テストのままです。3定理すべてを見るときは必ず `seed-nogo` を指定してください。

## 数学的な判定

この実装が定理として適用する範囲は **J=3, L=12, P=192, 目標 d_min>=14、与えられた法96固定の+96変更族** です。法48・96上でのCSSと二重被覆の構造を入力係数から検証します。

- **D2（最初に判定）**：ある型Mで `dim Lambda_{M,2}^{(48)} > (144-rank B_M^(48))+(288-rank B_M^(96))` なら、全許容変更で `d_M <= 8`。
- **D1**：ある型Mで `dim Lambda_{M,6}^{(96)} > 288-rank B_M^(96)` なら、全許容変更で `d_M <= 12`。
- **D3**：法96の `ker B_{bar M}` にある重み6以下のpについて、`p not in Row B_M + T_M(0)^T ker(B_M^T) + sum_i Delta_i^T ker(B_M^T)` なら、全許容変更で `d_M <= 2 wt(p) <= 12`。

`Lambda_{M,t}` は**低重みの非自明論理類が張る空間**であり、基底核語そのものの張る空間ではありません。各型の商は反対側行列の核/自身の行空間です。

## 運用上の重要事項

- `NO_GO_CERTIFIED`: **指定変更族**における改善不能が証明された。任意APM係数についての不可能性ではありません。
- `UNDECIDED`: 3定理では排除不能。**改善可能性・d>=14を一切証明しません**。
- `UNDECIDED_RESOURCE_LIMIT`: W6までの完全低重み解析が制限に達した。**不存在とは扱いません**。
- `INVALID_INITIAL_ABC`: 入力seedのABC前提が不成立。
- `P=384`など未証明の一般化へのDは `UNDECIDED` とする。旧 `screen` の動作は互換用です。
- 過去のseedの支持集合、障害方向、安全方向、証明書は一切参照しません。係数から法48/96の行列、階数、W2/W4/W6支持、電圧行列を新規構築します。
- DはW8/W10/W12 root探索や2048方向を走査せず、入力依存の有限行列計算で判定します。ただしD1/D3はW6の完全列挙を内部使用するので、**常に定数時間の係数合同判定ではありません**。どれだけ高速かはseed別に測定してください。
- `apm_construct.py --stage construct` のA/B/Cは既存V5の実装範囲と未解決部分を引き継ぎます。今回の配布版で最終距離証明が完成したわけではありません。

## 実行（Windows PowerShell）

```powershell
Set-Location "$HOME\Downloads"
Expand-Archive -Path ".\APM_D_stage.zip" -DestinationPath "." -Force
Set-Location ".\APM_UNIFIED_D_STAGE"

py -3.12 .\test_seed_nogo_D.py
py -3.12 .\apm_construct.py `
  --input .\seed_bad_192.json `
  --out .\runs\bad_D `
  --stage seed-nogo

py -3.12 .\apm_construct.py `
  --input .\example_good_192.json `
  --out .\runs\good_D `
  --stage seed-nogo
```

詳細出力 `runs/*/seed_nogo_D_report.json` には判定に使った法48/96の階数、各低重み論理商階数、定理番号、低重み支持を検算するための証拠が記録されます。

既存seedの例：`seed_bad_192.json` はD2により `NO_GO_CERTIFIED`（法48の独立W2論理類240 > 容量4）。`example_good_192.json` はD1/D2/D3で `UNDECIDED`。この値は本配布コードが**その入力から再計算**した実行確認値であり、他seedの証明には流用しません。

## 検証

`test_seed_nogo_D.py`: 既知の3定理のD判定、法48の5個の独立支持から構成した物理重み8の論理演算子を複数の有効変更方向で行空間商判定、リソース制限/未対応Pによる未決定、A段階へ進まないことを検査。定理D1/D3を発火する独立した実APM seedの網羅的実証はまだ不足しています。

既存V5の `test_unified.py`, `test_algebraic_w2w4.py`, `test_algebraic_w6.py`, `test_algebraic_w8.py`, `test_physical_w8.py`, `test_base_w12.py` はそのまま保持。
