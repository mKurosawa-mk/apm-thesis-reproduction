# D→A→B→C：既知の d≥14 係数を使った統合テスト

2026-11-03。**通常の初期seed選別・構成アルゴリズムと、既知の成功例を使った回帰テストを分けています。**

## 入力

- `known_d14_identity.json`：以前に d≥14 の達成例として報告された係数を**入力seed**にする。元の `phase67_11bit` 変更族を維持。成功できるならマスク0も候補。ただし、既知係数を入力に使うのは**テストのためだけ**で、過去の核語カタログ・安全方向・証明書は一切取り込みません。
- `known_d14_reachable_family.json`：元の `example_good_192.json` を初期seedとして、変更族を `custom_half` の `[d1],[d2],[d5]` に変更した**専用の非自明成功経路テスト**。8方向のうちマスク7で上記既知係数に一致することを確認済み。この変更族は以前の `phase67_11bit` と**別の数学的対象**なので結果を混同しないこと。
- `example_good_192.json`：元の11-bit変更族の検査。上記既知の成功係数はこの変更族から到達できないため、これだけでBが成功するとは断言できません。

## 統合テストの振る舞い

1. **D**：入力から法48/96の低重み論理類を再計算し、3つの十分条件を適用。`NO_GO_CERTIFIED` はそこで終了。`UNDECIDED` のときAへ進む。
2. **A**：法96のW12以下をX/Z各1152 rootから完全列挙し、全root完了までは `UNDECIDED`。チェックポイントから再開可能。過去の計算結果を再利用しません（同じ実行の中断・再開データは利用）。
3. **B**：Aが完了したときのみ、すべての低重み障害のアフィン条件を処理してABC-validな変更方向を決定。
4. **C**：`verify_C_independent.py` が入力とB候補を照合、全rootのSHA・零シンドローム・極小性を再監査、全ての基底支持の零シンドロームを再照合、Bで選んだ方向が生成済み**すべて**の二重／射影非行空間／行商障害条件を満たすことを再演算し、別実装で物理行列CSS・C4・階数をチェック。全確認通過で `PASS_CONDITIONAL_C_CERTIFICATE_AUDIT`。

Cの評価は「完全根列挙とアフィン障害生成アルゴリズムの正しさを前提とする計算機補助証明」です。これらの数学的正しさ自体を独立に証明・再導出する監査や、完成物理符号の全距離探索ではありません。

**Aが不完全ならB・Cは成功として出力されません。**

## Windows PowerShell

```powershell
Set-Location "$HOME\Downloads"
Expand-Archive -Path ".\apm_e2e.zip" -DestinationPath "." -Force
Set-Location ".\APM_DABC_E2E"

py -3.12 .\test_DABC_integration.py

# 非自明成功経路のための専用3-bit変更族。1 rootから開始、同じ出力先で再開
py -3.12 .\run_DABC_e2e.py `
  --input .\known_d14_reachable_family.json `
  --out .\runs\known_d14_e2e `
  --root-count 1 `
  --node-limit 2000000 `
  --seconds-limit 60 `
  --workers 2 `
  --progress-every 20
```

同じコマンドで同じ出力先を指定すれば同じ計算のチェックポイントから継続します。root 0が未完了なら繰り返しroot 0を再開するので、必要なら探索範囲を `--start-root N --root-count K` と明示してください。

```powershell
# root1148~1151 のような軽い範囲で全root証拠の書き出しを確認
py -3.12 .\run_DABC_e2e.py `
  --input .\known_d14_reachable_family.json `
  --out .\runs\known_d14_e2e `
  --start-root 1148 --root-count 4 `
  --node-limit 1000000 --seconds-limit 30 --workers 4

# 結果を確認。Aが未完了の場合はCは発行されない
Get-Content .\runs\known_d14_e2e\DABC_pipeline_status.json

# A/Bが本当に完了した後でのみCがPASSしうる
py -3.12 .\verify_C_independent.py `
  --input .\known_d14_reachable_family.json `
  --out .\runs\known_d14_e2e
```

全rootを一度に処理する場合は `--root-count 0` としますが、W12のroot0だけでも大きな探索になるため、計算資源に合わせて途中再開してください。rootが未完了のままなら何度実行しても安全認定は行いません。

## この配布版で実際に確認した結果

- `known_d14_identity` と `known_d14_reachable_family` はともにD=`UNDECIDED`（正しい非排除）。
- `known_d14_reachable_family` のマスク7は既知の達成係数と完全一致。変更後係数でABC-valid、CSS直交、4-cycleなし、rankX=rankZ=574、k=1156。
- `construct` のA：root0を途中まで探索。X/Z各4 rootを別途完全に処理。残りがあるため `UNDECIDED`。
- 生成された障害条件のC再評価を独立テストでPASS。違反条件や未完成Aを拒否。
- **この応答では新規の d≥14 証明書は未発行。** A全rootの未完了が現在の遮断点。

## フォローアップ検証

A全rootが完了しても、Bが条件処理上のメモリ・計算量制限で停止した場合は `UNDECIDED` のまま。Bの成功が得られたらC監査が自動実行され、物理行列と全アフィン障害条件を独立に評価します。得られた証明は**指定された変更族内**の対象に限られます。
