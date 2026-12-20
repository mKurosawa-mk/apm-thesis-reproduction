# APM量子LDPC符号の構成実験の再現資料

修士論文の2026年12月20日版（原稿コミット `2eebc8d`、表5.2）に対応する資料です。

**論文に対応する版は [v1.0.6](https://github.com/mKurosawa-mk/apm-thesis-reproduction/tree/v1.0.6) です。** 閲覧権限のあるGitHubアカウントで、次のコマンドから取得できます。タグのページの Code メニューから Download ZIP で取得する方法も利用できます。

~~~powershell
git clone --branch v1.0.6 https://github.com/mKurosawa-mk/apm-thesis-reproduction.git
cd apm-thesis-reproduction
~~~

リポジトリ直下を作業ディレクトリにしてください。Python 3.12と、PATH上のC11・C++17対応の `gcc`・`g++` を使用します。WindowsではMSYS2 UCRT64で確認しました。

## 収録内容

- `data/code_index.csv` — 19符号の初期・完成係数、掲載パラメータ、採用方向、行列ハッシュ、距離上界の証人と個別判定報告。
- `data/trial_index.csv` — 19条件各20件、計380件の独立監査済みNO_GOの集計。`data/trial_config.json` が各入力・証拠・監査報告への索引です。保存支持からの障害条件再計算334件、全方向共通の倍化障害の検証46件です。
- `programs/apm/even/` — 偶数Pの構成実装。`programs/reproduction/` — 構成・距離・後段NO_GOの再実行用プログラム。リポジトリ直下の `SHA256SUMS.txt` でプログラムとデータの内容を照合できます。

## 実行方法

### 完成符号の距離監査

~~~powershell
python -B programs/reproduction/audit_code.py --P 170
python -B programs/reproduction/audit_code.py --P 170 --out reruns/audit-P170 --workers 2
~~~

初めのコマンドは完成係数から検査行列を再構成し、行列ハッシュ、CSS直交性、4閉路の有無、階数、距離上界の証人を照合します。 `--out` を指定すると、C探索器で両論理型の全根を探索し、重み `d-2` 以下の非自明論理演算子を排除できた場合に `audit.json` の `d_exact` が確定します。未完了区間があれば厳密距離は空値です。

C探索器 `distance_search.c` は既存の独立C実装です。表5.2の距離報告は笠井氏から受領したC++探索器による監査で、ソースのSHA-256は `c1c01dffa1ffd1ce486de3a04f7c8c72c6763d31874f4aae0d99b58093041790` です。

### 構成の再実行

~~~powershell
python -B programs/reproduction/reproduce_seed.py --code 136 --out reruns/construct-P136 --workers 4
python -B programs/reproduction/reproduce_seed.py --code 120 --out reruns/construct-P120 --workers 4
~~~

`GENERAL_STATUS.json` の `CONSTRUCTED_AND_C_AUDITED` とC報告を参照します。選択した変更方向・完成係数・行列ハッシュが索引と一致した場合に掲載符号の再現と判断します。

### 後段NO_GOの独立監査

~~~powershell
python -B programs/reproduction/audit_negative.py --trial P136_D16 --out reruns/no-go-P136-D16 --workers 4
python -B programs/reproduction/audit_negative.py --out reruns/no-go-all --workers 4
~~~

`--trial` と `--seed` で対象を絞れます。保存した支持または倍化障害の証明書を入力に、物理検査行列を再構成し、全許容方向の排除を検証します。個別報告と `summary.json` に判定を記録します。範囲は固定seed・指定半周期変更族・A30とCSS直交性を満たす方向・目標距離です。

保存支持のない新規計算を行う場合は、初期係数から構成工程を実行します。

~~~powershell
python -B programs/reproduction/reproduce_seed.py --trial P132_D16 --seed P132_SEED_0002 --out reruns/P132-D16-0002
~~~

実行上限で未判定となる場合は証明が確定するまで再開または予算の追加が必要です。探索上限は `data/trial_config.json` に記載しています。

## 実行版と試験条件

表5.2の17行は12月11日凍結版の固定入力再現、P136・P140の2行は12月18日の共通balanced生成規則による新規試行です。同梱した偶数P構成コード46ファイルは12月18日の実行版と同一です。12月11日版との差分は初期係数生成・バッチ処理入口 `run_apm_seed_to_dabc.py` の1ファイルであり、固定入力を用いる構成・検証の実装は共通です。

- 12月11日版ZIPのSHA-256 `50c7e069651c1de8e5927aac73aba297c6e88f58021c2b5c1825f251e7946b4a`。
- 12月18日実行版のマニフェストのSHA-256 `2a5bf60cc9c48547b92f287c71f3a7f9ace96ea5aeb05f727203ac953f46414a`。
- 変更族はP126・150・170で `translation_half`、他の16設定で `full_half` です。
- P136・P140の生成規則は `balanced` で、乱数初期値は順にD14が20261201、202752054、D16が202748046、20261342です。

## 補助検証

### P176の計算記録（補助資料）

目標距離16、seed 0116では許容方向のアフィン空間の次元は14、各論理型の基底1056根を被覆し、回路と非零核語を各33,308個列挙しました。射影条件1,472件、非スタビライザの障害条件1,460件。外側支持4列の組合せ数の最大値は binom(1056,4) ≈ 5.15×10^10 です。

### 既報符号の比較対象

2026年12月14日に保存したカタログと既報値19件を照合しました。P=140は同じ (n,k) のS1（距離14）とS2（距離12）のうちS1を採用しました。P=192のS1〜S4はいずれも同じ (n,k) で距離16です。

### 小規模モデルの全列挙照合（補助検証）

- CSS二重被覆モデル30個（基底5列2行、変更ビット2個の全4方向、重み上限W=1,...,10）について、物理行列の非零ベクトルを全列挙しました。1,200件中68件が d>W、1,132件が d≤W であり、全件で障害判定と一致しました。
- P=8のAPM 8族では乗数を1に固定し、b₀,d₀の半周期変更で得る全4方向の厳密距離2または4を、重み2・4の核語の列挙によって決定しました。重み上限2・4で64件の判定と一致しました。
- 両試験の基底核語は全列挙で供給しました。APM試験で課した構成条件はA′です。
