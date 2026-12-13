# APM量子LDPC符号の構成実験の再現資料

## 表5.2の再実行用パッケージ（v1.0.4 候補）

表5.2の19符号の係数と、構成・指定変更族内のNO_GO判定を再実行するための入力と設定を収録した。[実行手順](README_REPRODUCTION.md) は配布用ZIP `apm-reproduction-v1.0.4.zip` にも含まれる。保存結果・報告書の照合には引き続き `v1.0.3` を参照できる。

配布用ZIPのSHA-256は `61b7a2dee390a3e5525140232088506d611d136614ca1941edb5ff5ac7e42b26`。

## 第5章・表5.2の照合資料（v1.0.3）

2026年12月11日の原稿 `0f603e5` に対応する。表5.2の19符号は、構成時に保証した下界と固定行列の独立監査で確定した厳密距離が一致した。P=192の掲載符号は `P192_SEED_0013`（厳密距離16）で、下記の旧版に収録した方向258の符号とは別の構成例である。

- [construction_index.csv](construction_index.csv) に19符号の初期・完成係数、構成結果、段階C報告、固定行列、距離監査報告へのパスと、完成係数・検査行列のSHA-256を記載した。監査報告には両論理型の下界探索の根区間と、重みが厳密距離に等しい論理演算子の証人がある。
- [trial_index.csv](trial_index.csv) に正式半周期バッチ11条件、追加試行4条件、先行試行8条件の集計とseed別記録へのパスを記載した。正式バッチは852件を生成し、703件を段階Dで除外、145件を後段でNO_GOと判定し、4件の構成に成功した。P=176・目標距離18には正式V4の確定記録を用いた。NO_GOは各seedの指定半周期変更族についての判定である。P=140・目標距離16の先行試行は、段階Dを通過した20件目までの範囲を集計した。

配布用ZIP `apm-results-v1.0.3.zip` を展開したルートを、索引CSV内のパスの起点とする。同じ索引はZIPにも同梱している。`thesis-20261211/SHA256SUMS.txt` は展開した資料の照合用である。

ZIPのSHA-256は `d4277b782a51cc173dc9b1c49eb45daa80bb74d861001631d6b9508a37517d73`。記録中の `<workspace>/` と `<user-profile>` は実行当時のパスを置き換えた表記で、同梱ファイルへの参照は索引を用いる。収録対象は保存済みの係数・報告・集計・判定記録である。段階Cの探索中間ファイルと、19符号の距離監査に使用した探索器・パターンカタログは別途必要となる。

## 旧版の実験記録（v1.0.1）

旧版は以前の構成符号と目標距離を引き上げた試行、およびP=192の方向258に対する距離下界の記録を扱う。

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
