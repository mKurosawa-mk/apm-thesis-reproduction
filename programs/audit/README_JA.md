# APM量子LDPC符号・笠井先生C++無改変の並列距離監査 v2

**v2の追加点：X/Zおよびroot集合を独立したC++プロセスに分割して並列実行します。先生のC++探索器・元のPython・パターンカタログには一切変更を加えていません。**

このパッケージは、2026-09-18に笠井先生から受領した固定行列の距離探索一式を `vendor/kurosawa_p192_distance_20260918/` にそのまま保存し、外側のPython/PowerShellのみを実装したものです。元ファイルの `MANIFEST_SHA256.json` と受領ファイルのSHA-256を照合します。Python標準ライブラリとC++17コンパイラ以外の依存はありません。元の `prepare.py` と `verify.py` は先生の特定候補に固定されているため、外側の入力アダプタと独立検算器を利用します。

## 最短実行：`run.ps1 -P ... -workers ...`（追加）

構成済み符号の係数を、対象のPに応じて `inputs/P192.json` や `inputs/P140.json` に保存してから実行してください。**Pとworkersだけを指定しても監査できる**ようにしました。元の受領ZIPのC++とPythonコードは無改変で、実行入口 `run.ps1` と `scripts/run_cli.py` を外側に追加したものです。

```powershell
cd "$HOME\Downloads\APM_Kasai_Distance_Audit_v2"

# あなたが構成したP=192符号の係数が inputs/P192.json にある場合
.\run.ps1 -P 192 -workers 8

# P=140符号の係数が inputs/P140.json にある場合
.\run.ps1 -P 140 -workers 8
```

`inputs/P192.json` は既定で存在せず、**旧参照符号を勝手に入力しません**。Pが一致しないseedを指定すると測定せずエラーになります。初回の動作確認に旧参照符号を使う場合だけ、次のように明示してください。

```powershell
.\run.ps1 -P 192 -workers 8 -Seed .\examples\seed_teacher_20260918.json `
  -Witnesses .\examples\witnesses_teacher_20260918.json
```

`-Seed` に外部ファイルを直接指定することも可能です。完成行列を使う場合は `-Matrices .\path\matrices.json` を指定するか `inputs/P192_matrices.json` に置いてください。入力係数・行列と P/J/L の不整合は拒否します。

既定の `-Target 14` は**下界 d≥14 の完全探索**です。`d=14` を確定するには重み14の非自明論理演算子が必要です。既知証人があれば `-Witnesses file.json` を指定し、ない場合は `-Exact` で重み14の探索も実施できます（非常に重くなる場合があります）。

```powershell
.\run.ps1 -P 140 -workers 8 -Target 14 -Exact -Budget 600
.\run.ps1 -P 192 -workers 16 -Seed .\seeds\candidate.json -Out .\runs\my_run
```

出力先の指定を省略すると `runs/P{P}_日時_識別子/` に**毎回新しく作成**します。中に `REPORT_JA.md`, `report.json`, X/Zの全root分割ログが保存され、完了後には自動で `audit.py verify` まで実行します。未完了やタイムアウトをPASSとして扱いません。設定 `-workers 8` なら最大8個のC++プロセスが並列実行されます。

## 必要な環境

- Windows PowerShell + Python 3.10以降（コマンド例は `py -3.12`）
- C++17コンパイラ（Windowsなら `g++` / MinGW-w64、または `clang++`。`g++ --version` で確認）
- 8〜16プロセス並列にはCPUとメモリが必要です。`--workers` はプロセス数の上限であり、CPUスレッド数を超える設定が速いとは限りません。まず `--workers 4` または `8` を推奨します。

## 初回確認とP=192での再現

ZIPを展開して以下を実行します。`--out` は**新規または空のディレクトリ**にしてください。

```powershell
cd "$HOME\Downloads\APM_Kasai_Distance_Audit_v2"

py -3.12 .\audit.py check-original
py -3.12 .\audit.py selftest
py -3.12 -m unittest discover -s tests -v

# 全root完全探索 (各側2304 root) + 同梱の既知重み14証人を独立検算
py -3.12 .\audit.py all `
  --seed .\examples\seed_teacher_20260918.json `
  --witnesses .\examples\witnesses_teacher_20260918.json `
  --out .\runs\reference_p192_parallel8 `
  --target 14 --workers 8 --budget 300

py -3.12 .\audit.py verify --out .\runs\reference_p192_parallel8
```

成功した既知P=192符号では、行列ランクは X/Z各574、符号パラメータ `[[2304,1156,14]]`、結果は `PASS_EXACT_DISTANCE` です。この一致は参考例についてのみ成り立ち、新規seedの距離を事前に保証するものではありません。

## 新規の構成済みAPM符号を測定

`examples/seed_teacher_20260918.json` と同じ形式で新規候補を保存してください。

```json
{
  "P": 192, "J": 3, "L": 12,
  "a": [101,61,145,1,73,169],
  "b": [105,159,20,96,50,58],
  "c": [145,97,169,1,181,121],
  "d": [84,24,90,16,141,78]
}
```

上記は**旧参照候補の例**です。新規候補には自身の値を入力してください。上記は `L/2` 個の係数で、写像 `f_i(x)=a_i*x+b_i mod P` と `g_i(x)=c_i*x+d_i mod P` に対応します。

```powershell
py -3.12 .\audit.py all `
  --seed .\examples\my_candidate.json `
  --out .\runs\candidate_001 `
  --target 14 --workers 8 --budget 600
```

外部の重み14論理演算子をすでに持っている場合は `--witnesses .\examples\my_witnesses.json` を追加し、独立検算します。外部証人がない場合に重み14の探索もしたければ `--exact` を追加します。ただし、**W14のパターン数は多く、実行時間が大きくなる場合があります**。`--exact` を使わない場合でも、W4〜W12を完全探索して `d≥14` は認定できます。

`--matrices .\my_matrices.json --n 2304` で完成済み `H_X,H_Z` を直接入力することもできます。行列のJSONは `{"X":[[0, ...],...], "Z":[[0, ...],...]}` のような**0始まりの列支持リスト**です。`--seed` と `--matrices` を両方渡すと生成行列の完全一致を検証します。

`run_audit.ps1 -Seed .\examples\my_candidate.json -Out .\runs\mine -Workers 8 -Budget 600` も利用できます。

## 並列化の方式と完全性

1. `H_X,H_Z` のCSS直交性、ランク、列重み3、3検査行群、4サイクル不在を検査します。
2. X側は `ker H_Z \ Row H_X`、Z側は `ker H_X \ Row H_Z` を対象に、**各側の全物理列0,...,n−1をrootとして使用**します。対称性削減はしません。
3. 各側の全rootを**重複なし・欠落なし**の連続範囲に分割します。各チャンクのチェック行、列近傍、スタビライザ入力は元の内容と同一です。変わるのはroot一覧の部分だけです。
4. 1チャンクごとに同じオリジナル `colored_exact.cpp` から作ったC++実行ファイルを独立プロセスで呼び出し、最大 `--workers` 個を同時に走らせます。Pythonの処理スレッドはこのプロセスを待ち合わせるためのもので、C++を改変するものではありません。
5. 両側の**全チャンク**が全パターンを終えた場合に限って下界PASSを認定します。途中失敗・タイムアウト・部分ログ・パターン数不一致はPASSにしません。
6. 重み14の非自明な論理演算子がC++または外部証人から得られたときは、独立したGF(2)計算でシンドローム0、スタビライザ行空間非所属、奇数重なり証明書を検証します。X/Zの下界と組み合わせて厳密距離を確定します。

**`--workers` は最大並列実行プロセス数**、`--chunk-roots` は1プロセスが担当するroot数です。既定値は `chunk-roots = ceil(n/workers)` です。例えば `n=2304, workers=8` ならX/Zそれぞれ8分割の**計16ジョブ**を最大8プロセスで処理します。`--budget 600` は**各ジョブのC++内部制限時間（秒）**で、全ジョブの合計時間ではありません。ジョブを細かくしすぎると再起動のオーバーヘッドが増えます。

```powershell
# 16プロセス並列を指定
py -3.12 .\audit.py all --seed .\examples\my_candidate.json `
  --out .\runs\candidate_16 `
  --target 14 --workers 16 --chunk-roots 144 --budget 600

# 1プロセスでX/Zを逐次監査（対照実験に利用可能）
py -3.12 .\audit.py all --seed .\examples\my_candidate.json `
  --out .\runs\candidate_sequential `
  --target 14 --workers 1 --budget 600
```

`--workers 1` かつ `--chunk-roots` 未指定なら各側のrootが1チャンクになり、実質的にv1の全root単一プロセス方式です。

## 証明書・ログ・再検証

監査ディレクトリには次が保存されます。

- `audit_input.json`, `matrices.json`: 入力係数、完成行列、CSS/4-cycle検査、行列SHA-256、受領元ファイルのハッシュ
- `X/allroots.txt`, `Z/allroots.txt`, `X/filter.txt`, `Z/filter.txt`: 完全root入力とスタビライザ入力
- `X/lower/chunk_0000.txt` など: 各ジョブのroot入力。`chunk_0000.txt.filtered.results.jsonl` と `chunk_0000.log` がC++出力です。`--exact` 指定時は `X/exact/`, `Z/exact/` も生成します。
- `execution.json`: 全分割のroot範囲、コマンド、exit code、各ジョブの時間制限、ソース/バイナリSHA-256
- `report.json`, `REPORT_JA.md`: 総合判定・各チャンクの監査結果・全重みの集計探索ノード数など
- `MANIFEST_RUN_SHA256.json`: 実行時の成果物全ファイル（自身以外）のSHA-256

`py -3.12 .\audit.py verify --out .\runs\candidate_001` は、全チャンクのroot網羅性を再計算し、入力の不一致・元ソースの改変・結果ログの欠損・改変を調べます。**同じ実行フォルダを同じパスで保存した状態で検算してください**（実行コマンドにもパスを記録するため、フォルダ移動時はコマンド経路の照合に失敗する場合があります）。再実行で距離を測り直す場合は新しい `--out` を使用してください。

元の逐次版v1と並列版v2を同じ入力で走らせた後、探索ノード数などの**全重み完全一致**を確認するコマンド（両者が `PASS_FULL_SEARCH` である場合のみ比較します）：

```powershell
py -3.12 .\scripts\compare_counts.py `
  --left .\runs\candidate_sequential `
  --right .\runs\candidate_parallel `
  --save .\runs\comparison.json
```

比較出力の `--save` は監査フォルダ**外**に指定してください（監査フォルダのSHA-256マニフェストを変更しないため）。

## ステータスの意味

| ステータス | 説明 |
|---|---|
| `PASS_DISTANCE_LOWER_BOUND` | X/Z両側でW(target−2)まで全root・全パターン探索完了。`d≥target`。 |
| `PASS_EXACT_DISTANCE` | 下界に加え独立検算済みの重みtarget非自明論理演算子を発見。`d=target`。 |
| `FAIL_TARGET_DISTANCE` | 目標未満の非自明論理演算子が独立検算され、目標が成立しない。 |
| `INCOMPLETE` | 一部が未完了／タイムアウト／欠損。目標下界を認定しない。 |

コマンドの終了コードはPASSなら0、非PASSなら2、入力異常・改変の検出などは3です。`INCOMPLETE` や `FAIL_TARGET_DISTANCE` を成功として扱わないでください。

## 検証実績（本パッケージの作成時）

- 教員元ZIPのSHA-256一致。
- 同梱C++の24件の小規模例で総当たり検査との一致。
- Python単体テスト17件合格（うちroot分割関連8件）。
- 既知のP=192符号を `workers=4, chunk-roots=576` でX/Z各4分割してW4,6,8,10,12全探索。逐次版のX/Z各重みの `nodes, embeddings, filtered, stabilizers` **すべて完全一致**。
- 既知の重み14論理演算子X/Zの独立検算が成功し、`PASS_EXACT_DISTANCE`, `d=14`。
- 8並列（X/Z各8チャンク）でもP=192のW4〜W12が完全終了し、逐次版と全重み・全集計指標が一致。
- 16並列（X/Z各16チャンク）で軽量な `--target 6 --exact` の両側W4/W6の探索・検算が完了。**16並列によるW12のフル実測までは行っていません**。
- 極小時間制限でのタイムアウト試験では `INCOMPLETE` と終了コード2を確認。
- 同じ動作検証環境では逐次版約50秒、4並列約17秒、8並列約14秒（実行開始から最終チャンク終了までの概算）。速度はCPU・メモリ・候補・プロセス数で変わります。16並列が最速という意味ではありません。

## 注意・限界

- 監査は**完成した個別符号の厳密距離／下界**の検証であり、初期seedから距離下界を保証する構成法D→A→B→Cの数学的証明そのものではありません。
- 教員実装のパターン網羅性と列重み3・3行群・4サイクル不在などの前提に依存します。一般疎行列に無条件で対応するわけではありません。
- 数学的に正しい全探索と、**後から保存ログを検算すること**は同じではありません。ログだけで過去のプロセス実行を暗号学的に証明できるわけではなく、重要候補は別環境で再実行することが望ましいです。
- `--binary` による持込実行ファイルを利用すると、先生の元ソースから生成されたことを証明できなくなるため、原則使用しないでください。
- 受領ZIPに明示的ライセンスがありません。第三者への再配布・公開に際しては先生の許諾を確認してください。
