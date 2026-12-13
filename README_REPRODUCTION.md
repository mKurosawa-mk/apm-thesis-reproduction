# 表5.2の再実行用資料

修士論文原稿 `0f603e5` の表5.2に対応する。`apm-reproduction-v1.0.4.zip` を展開して `thesis-reproduction-v1.0.4` に移動する。Python 3.12と、`PATH` 上のC11・C++17対応の `gcc`・`g++` を使う。Windowsでの確認環境はPython 3.12.10とMSYS2 UCRT64。

- `data/code_index.csv` は19符号のパラメータ、初期・完成係数、距離上界の証人、検査行列のハッシュを示す。行列は完成係数から再構成する。
- `data/trial_index.csv` と `data/trial_config.json` は23条件の集計、初期係数、生成設定、確認できた実行設定への索引。各 `data/trials/P*_D*.jsonl` の1行が1 seedで、当時の判定を併記した。全23条件の初期係数1,299件を収録した。
- `programs/apm-20261211/even/` は12月11日版の偶数P用構成コード。`programs/reproduction/` はここに収録した入力の再実行と、完成符号の距離監査の入口。`SHA256SUMS.txt` で同梱物を照合できる。

## 完成符号の距離を監査する

```powershell
python -B programs/reproduction/audit_code.py --P 170
python -B programs/reproduction/audit_code.py --P 170 --out reruns/audit-P170 --workers 2
```

初めのコマンドは検査行列を再構成し、行列ハッシュ、CSS直交性、4閉路の有無、階数、距離上界の証人を照合する。`--out` を指定すると、C探索器で両論理型の全根を探索し、重み `d-2` 以下の非自明論理演算子の有無を調べる。全区間が完了し、重み `d` の証人も通過した場合に `audit.json` の `d_exact` が確定する。探索が未完了の区間があれば `d_exact` は空値となる。

`distance_search.c` は既存の距離検証補足 `v1.0.2` のC実装で、19符号の保存監査で使用した受領C++探索器から独立した追試に用いる。受領C++探索器とパターンカタログの版・報告は `v1.0.3` の監査記録を参照する。

## 構成とNO_GO判定を再実行する

```powershell
python -B programs/reproduction/reproduce_seed.py --code 120 --out reruns/construct-P120 --workers 2
python -B programs/reproduction/reproduce_seed.py --trial P132_D16 --seed P132_SEED_0001 --out reruns/P132-D16-0001
python -B programs/reproduction/reproduce_seed.py --trial P176_D18 --seed P176_SEED_0020 --use-saved-obstruction --out reruns/P176-D18-0020
```

`GENERAL_STATUS.json` と段階Cの報告またはNO_GOの証明を、索引の当時の判定と照合する。構成で別の有効方向が選ばれることがある。論文掲載符号そのものを再現したと判断するには、採用方向と完成係数・行列ハッシュも照合する。NO_GOの範囲は、対象seedから定まる指定変更族と目標距離に限る。3番目の例は当時の保存障害を行列から独立に検証する手順。

P132・D16の構成コードは当時の実行版と同一。P176・D18には当時の正式V4の設定と版の照合値を記録した。各試行を再実行する入口は同梱した12月11日の統合版を使う。`trial_config.json` の `recorded_launch_settings` が空の条件では、初期係数・目標距離・変更族を固定し、`rerun_options` に記載した探索予算を使用する。過去の実行バイナリ・探索速度の再現は対象外。

P150・目標距離16の先行試行の変更族は `translation_half`。`v1.0.3` の試行索引の `full_half` 表記を、当時の生成設定と全82入力に合わせて訂正した。
