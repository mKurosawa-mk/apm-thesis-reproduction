# APM量子LDPC符号の構成実験の再現資料

修士論文第5章の構成符号と目標距離を引き上げた試行、および付録の
P=192 に対する距離下界の保証を扱う。

- [result_index.csv](result_index.csv) — P ごとの係数・独立監査・試行記録の索引。パスは Release 添付の `apm-results-v1.0.1.zip` の展開先を基準とする。
- [programs/generate/](programs/generate/) — 生成プログラム。
- [programs/audit/](programs/audit/) — 独立監査用の実行スクリプト。
- `apm-results-v1.0.1.zip` — Release 添付。展開後の `results/README.md` に各フォルダの説明がある。

## 実行例

Windows PowerShell、Python 3.12、C++17 コンパイラ（実験では MSYS2 UCRT64 の g++）を用いる。
以下はリポジトリ直下で `apm-results-v1.0.1.zip` を展開した場合の例。

```powershell
$env:PATH = "C:\msys64\ucrt64\bin;$env:PATH"
$seed = (Resolve-Path '.\results\trials\P176_D16\TRIAL_004\input_seed.json').Path
py -3.12 -u .\programs\generate\run_general_seed.py --input $seed --P 176 --d 16 --family full_half --out .\reruns\P176_D16 --workers 8 --a-engine okada --root-batch 0 --max-rounds 0 --node-limit 2000000000 --seconds-limit 7200 --max-composed-words 20000000 --max-r-combinations 100000000

$code = (Resolve-Path '.\results\codes\P176_D16\coefficients.json').Path
& '.\programs\audit\run.ps1' -Seed $code -D 16 -Workers 8 -Exact -Budget 1800
```

前者は保存済み初期係数からの構成、後者は保存済み完成符号からの独立監査を行う。
距離監査の結果は `PASS_EXACT_DISTANCE` と `d_exact=16` を確認する。
試行の不存在判定は各初期係数から定まる指定半周期変更族の範囲に限る。

## 独立監査の依存ファイル

固定行列向け探索器とパターンカタログの公開元・使用版を、公開前にここへ記載する。
監査スクリプトは、受領した一式を
`programs/audit/vendor/kurosawa_p192_distance_20260918/` に配置する構成である。
論文の距離16の監査には `programs/audit/patterns_extended/patterns_girth6_w16.txt` も用いる。
使用版の照合値は各 `audit/report.json` 等を参照。
