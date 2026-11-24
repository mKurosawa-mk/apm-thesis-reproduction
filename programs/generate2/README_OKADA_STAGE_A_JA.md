# GENERATE互換版：段階Aのみ岡田・笠井型探索へ置換

## 実装方針

元の `generate.zip` をそのまま基礎とした派生版です。**Dの改善不能判定、Bの係数変更方向決定、Cの距離下界証明・行列監査、初期seed生成のアルゴリズムは変更していません。** 変更したのは、各コマンドの引数受け渡し、段階Aのバックエンド選択、成功前の追加証明木検証と、単独配布時の係数保存先の扱いです。

新しい段階Aは、入力seedから従来と同一の法 `P/2` 基底行列を構築し、未充足検査からの連結回路DFS・競合検査下界・末端直接解法をC++で実行します。各canonical rootの**全探索木**を別実装のC++検証器が再生し、PASSの場合だけ従来の `base_kernel/rooted/X|Z/rNNNNN.json` へ変換します。各ブロックの他のrootは入力グラフの全辺を検証した平行移動自己同型で展開し、従来の `APM_COMPLETE_KERNEL_CATALOG.json` を生成します。その後の記号的障害条件生成（Bへの引き渡し）、係数選択とCは元の処理を呼びます。

**前回の岡田・笠井型DABC独立版全体への移行ではありません。** `generate.zip` のD/B/Cを維持し、Aの候補列挙器だけを差し替えます。

## Windowsでの実行：元のrun.ps1と同じ

準備：Python 3.12、g++ C++20（例：MSYS2 UCRT64。通常の配置なら `run.ps1` が `C:\msys64\ucrt64\bin` を検出）。このフォルダに含まれるPythonプログラムとC++ソースのほか、外部の過去結果ファイルは必要ありません。

`generate` フォルダで次を実行：

```powershell
Set-Location "$HOME\Downloads\APM_GENERATE_OKADA_A\generate"
.\run.ps1 -P 132 -D 14 -StageA okada -MaxSeeds 20 -Workers 8
```

元と同じく `run.ps1` のP、Dのデフォルト値を書き換えて、単に `.\run.ps1` でも動作します。新しいAのデフォルト出力先は `Downloads\APM_GENERAL_RUNS_OKADA\P{P}_D{D}` です（旧方式の出力と混ぜないため）。この派生版の `-StageA` のデフォルトは `okada` です。

証明木付き探索でrootが長時間未完了の場合は、例えば次のように計算制限を増やし、**同じ出力先**で再実行します。

```powershell
.\run.ps1 -P 132 -D 14 -StageA okada -Workers 8 `
  -NodeLimit 500000000 -SecondsLimit 600
```

一方、比較のために元の段階Aを使う場合：

```powershell
.\run.ps1 -P 132 -D 14 -StageA legacy -Out "$HOME\Downloads\APM_RUNS_LEGACY"
```

`-StageA` の異なる実行で**出力ディレクトリを共有しないでください**。途中成果の取り違えを防ぐため、プログラムも異なるエンジンのチェックポイントを拒否します。

### 既知の1 seedからの実行

```powershell
py -3.12 -u .\run_general_seed.py `
  --input .\example_good_192.json --P 192 --d 14 `
  --family phase67_11bit --a-engine okada `
  --out "$HOME\Downloads\APM_OKADA_SINGLE_P192" `
  --workers 8 --root-batch 12 --node-limit 500000000 `
  --seconds-limit 600 --max-rounds 0
```

元の `run_general_seed.py` と同じ入力JSON、出力フォルダ、再開方法です。`run_apm_seed_to_dabc.py` も `--a-engine okada` を受け付けます。

## 実装範囲・制約（重要）

- 目標は**元の `generate.zip` と同じ `d=10,12,14` のみ**。W14列挙器自体は別研究で実装済みですが、B/Cをそのまま残す条件では、この派生版のA→B引き渡しは**W12まで**です。`d>=16` を保証したとは主張しません。
- `J=3,L=12`、`P` は4の倍数。**新しいAは基底検査行数 `3P/2 <= 320` の範囲だけ**（4の倍数のPならP<=212）。P=384などでは `-StageA legacy` を明示してください。
- 変更族 `full_half` / `phase67_11bit` / `custom_half`、元のD/B/Cの意味と制限はそのまま。full_halfの大きな変更方向空間ではBの計算量が大きく、完走を保証しません。
- 一度計算を中断したrootの**内部DFS状態**を保存する方式ではありません。完了済みrootの証明木だけを再利用し、未完了rootは次回再実行します。各rootのノード・秒数制限が足りない場合は上限を増やしてください。
- 証明木を再生できない、入力seedやソースが変更された、証明木が破損した、全rootが揃わない、いずれも**成功証明を出しません**。
- 最終の保証は既存D/B/Cと記号的障害生成の正当性にも依存します。C++検証器自体の形式証明は未実施です。

## 出力と検証

従来の構造を維持：`GENERAL_STATUS.json`、`DABC_pipeline_status.json`、`result.json`、`C_independent_audit.json`、係数JSON。

段階Aの証明資料：

- `base_kernel/okada_proofs/graph_X.txt`, `graph_Z.txt`：入力seedの基底行列から再構築したグラフ。
- `base_kernel/okada_proofs/X|Z/rNNNNN.trace.gz`：canonical rootごとの**独立再生できる探索木**。
- `base_kernel/okada_proofs/bin`：ローカルでコンパイルした探索器・検証器。
- `base_kernel/APM_OKADA_PROOF_REPLAY_REPORT.json`：完了rootと証明木の再検証状況。
- `base_kernel/APM_COMPLETE_KERNEL_CATALOG.json`：元のB/Cと互換の完全核語台一覧（全root完了時のみ）。

途中停止：`GENERAL_STATUS.json` が `PARTIAL_SAFE_TO_RESUME` などになり、`positive_certificate=false`、`certified_lower_bound=null` です。

テスト：

```powershell
py -3.12 .\test_okada_adapter.py
py -3.12 .\test_DABC_integration.py
```

前者は20個の小規模3色グラフに対する全組合せ照合、W4〜W16の回路、証明木改ざん拒否、P192のroot部分試験を行います。

**監査の独立性**：段階AではC++探索器が作った枝刈り証明木を**別ソースのC++検証器**で再生します。旧来の証明書のSHA-256とカタログも検査します。一方、数学的な完全性と検証器自体の信頼性は必要です。
