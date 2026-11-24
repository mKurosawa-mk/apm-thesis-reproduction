# APM統一構成プログラム V5 — 単一seedのW2–W12障害解析と改善不能性の負の証明

**2026-11-03 / Python 3.12 標準ライブラリのみ / Windows 10 + PowerShell 5.1 を想定。**

**現在のV5を実行する場合は、末尾の「V5追記」セクションにある `APM_V5_code.zip` のコマンドを使用してください。以下の旧V3/V4記述は履歴資料です。**

## 研究目的と適用範囲

- 入力は**1回につき単一の初期seed（係数a,b,c,d）と単一のリフティング次数P**。seed横断・P横断の処理は呼出側で独立実行する。
- 検査行列は Kasai型3×12 Active APM、`P%4=0`、`a_i,c_i` が法Pの単元、目標距離は14。
- `screen`：法P/2, P/4 の論理商・吸収容量による改善不能性の**十分条件**。否定判定は `NO_GO_CERTIFIED`、排除できなければ `UNDECIDED`。
- `lowweight`：法P/2の基底のW2/W4全零シンドローム支持、倍化型の必要条件。
- `lowweight6`：W2/W4/W6全支持とその倍化型物理重み<=12に対する必要条件。
- **`lowweight8`（V3新規）**：W6までに加え、3色のアフィン検査行座標から重み8の**全基底核支持**を根付き偶数パリティ列挙と分解合成で再構成する。根付きの全X/Zが完了した場合だけ `basis_catalog_complete_through_weight=8` とする。未完了では `UNDECIDED_W8_ROOTS_INCOMPLETE`。この段階では物理符号の最小距離を保証しない。
- `construct`：V2から継続する、法P/2基底の重み12以下の全根付きカタログが完成してから、商を含むアフィン障害ソルバーで安全な変更方向を求める経路。完成符号の最小距離探索は構成処理に含めない。**V3のW8経路は現状 `construct` の完全経路を置き換えない。**

**重要：法P/2のW8支持の倍化は物理重み16であり、d>=14に対する低重み障害ではありません。** `W8_quotient_rank` や吸収容量の大小だけから `NO_GO_CERTIFIED` を出してはならず、V3はこれを実装でも禁止しています。W8カタログは主に今後の非倍化型・重み10/12の物理障害条件の導出に使います。

## 旧V3用インストール（参考、V5用ではない）

```powershell
Set-Location "$HOME\Downloads"
Expand-Archive -Path '.\APM_UNIFIED_CONSTRUCTOR_V3_20261103.zip' -DestinationPath '.' -Force
Set-Location '.\APM_UNIFIED_V3'

py -3.12 .\test_unified.py
py -3.12 .\test_algebraic_w2w4.py
py -3.12 .\test_algebraic_w6.py
py -3.12 .\test_algebraic_w8.py
```

## V3 W8の実行（最初は一部rootでテスト）

```powershell
py -3.12 .\apm_construct.py `
  --input .\example_good_192.json `
  --out .\runs\v3_good192 `
  --stage lowweight8 `
  --w8-root-count 16 `
  --workers 8 `
  --w8-seconds-limit 60 `
  --progress-every 20

Get-Content .\runs\v3_good192\result.json
Get-Content .\runs\v3_good192\algebraic_w8_report.json
```

`--w8-root-count 16` は、XとZ各16rootを試す。初回の終了時にrootが全完了でないのは正常で、**証明書は出ません**。同一出力先で同じコマンドを繰り返すと、当該seedの検査行列ハッシュに一致する同じ計算の完了rootのみ検証して処理を再開する。**異なるseedや他研究の核語一覧・証明書は読み込まない**。外部のrootチェックポイントを取り込むV2の `--import-rooted-from` はV3では廃止しました。

全rootの処理を続けたいとき：

```powershell
py -3.12 .\apm_construct.py `
  --input .\example_good_192.json `
  --out .\runs\v3_good192 `
  --stage lowweight8 `
  --w8-root-count 0 `
  --workers 8 `
  --w8-seconds-limit 60 `
  --progress-every 100
```

`--w8-root-count 0` は未完了の全rootを対象にする。時間制限で途中のrootが残れば `UNDECIDED` とし、同一計算への次回実行で再開する。完全収集はP192ではX/Z各1152 root、P384ではX/Z各2304 rootを要する。環境によって時間とメモリを要し、**P192の `example_good_192.json` はX/Z各1152root全件完了を確認しました。P384の全rootは未実施です。**

## 出力の読み方

- `result.json`: V3の最終ステータス。W8が完成しても `status=UNDECIDED`、`stage=A_LOW_W8` とする（これが正しい）。
- `algebraic_w8_report.json`: `root_counts`, `roots_expected_per_side`, `basis_catalog_complete_through_weight`。全X/Z完了時は `W8_count`, `W8_quotient_rank`, `quotient_rank_le8`（診断専用）と `general_upper_bound_d_from_doubled_W8`（一般距離上界）を記録。
- `w8_base_kernel/rooted/{X,Z}/rNNNNN.json`: 根ごとの検査行列ハッシュ付き検証可能な結果。同一実行の再開専用。
- `w8_base_kernel/progress/{X,Z}/rNNNNN.json.gz`: 計算打切りrootの中間状態。内容の署名、対象行列ハッシュを検証。
- `algebraic_w8_supports.json.gz`: **全root完了、短い核支持からの合成完了、零シンドローム再検証完了時のみ**生成する重み8全支持。
- `algebraic_w2w4_report.json`, `algebraic_w6_report.json`: 従来の完全なW2/W4/W6・必要条件判定。

**目標d14に対する`NO_GO_CERTIFIED` はW8ではなく、W2/W4/W6やDの十分条件が成立した場合に限る**。ただしW8の商階数が吸収容量を上回れば、同じ基底のCSS二重被覆に対する一般の上界 `d<=16` は導出できる。計算上限、時間制限、未完了root、アフィン条件未決定を改善不能と混同しない。

### リソース上限

- `--w8-seconds-limit`: root当たり秒数（0は無制限）
- `--w8-node-limit`: root当たり節点数（0は無制限）
- `--w8-max-words`: 完全なW8支持の最大蓄積数（既定250000）
- `--w8-max-joins`: W2+W6、W4+W4合成の組合せ試行上限（既定4000000）
- `--w8-start-root`: 手動start指定。通常は省略し、最初の未完了rootから自動開始。

どの上限でも未完了なら `UNDECIDED` あるいは `UNDECIDED_RESOURCE_LIMIT`。`--out` はV2と分離した新規ディレクトリを使用すること。

## 理論と検証

- `THEORY_W2W4_JA.md`：ペア・パリティの合同条件と吸収容量条件。
- `THEORY_W6_JA.md`：rootの3群相手選択によるW6の完全性。
- **`THEORY_W8_JA.md`**：W8支持の完全性、W8ランクだけではd14不可能と言えない理由、構成研究との関係。
- `test_algebraic_w8.py`：無作為105例のW8独立全組合せ照合（うち104例はC4あり）、W8非極小支持の復元、実係数のP192両向き核行列整合、root中断・再開、改ざん検出。

本プログラムの一般理論と生成方法は過去の数学的知見から採用するが、入力seedの障害データ・安全変更方向・改善係数等はコピーしない。W8が完了しても**W10/W12の完全な代数的閉形式条件と、非倍化物理論理障害の早期代数判定は未完成**である。

## 実際のP192全root検証の結果（2026-11-03）

`example_good_192.json` の法Q=96基底から、W8全rootをプログラムで新たに求め、各側1152/1152完了。W2/W4/W6は両側0、W8はX/Zで各32、W8論理商階数は各32、吸収容量は各2。W8はすべて極小支持で、非極小合成追加数は0。全W8カタログは32+32支持について零シンドロームチェックを通過した。

`32>2` の容量条件により、**同じ法Q基底をもつ任意のCSS二重被覆には重み16以下の論理演算子が存在し、`d>=18` は不可能**。一方、`d>=14` の改善不能を結論する根拠にはならない。`result.json` は `UNDECIDED` であり、これが正しい。

実測例のroot結果やW8障害表を**別seedの計算の入力として流用してはならない**。入力seedから必ず新たに生成する。

## 全rootの証拠の再監査

同じ入力seedと同じ実行ディレクトリに対して、保存された2304個のroot署名・検査行列ハッシュ・完全性フラグ・W8アーカイブSHA256・全W8支持の零シンドローム・商階数を再照合できる：

```powershell
py -3.12 .\audit_w8_full.py `
  --input .\example_good_192.json `
  --out .\runs\v3_good192
```

完全なW8カタログが生成済みのディレクトリで `PASS_SCOPE_W8_AUDIT_ONLY` を返す。**再監査は保存証拠の整合性確認であり、独立した全root再生成や物理距離14の証明ではない。**

---

## V4追加：基底W8からの物理障害（`physical8`）

`lowweight8` は基底W8を調べるだけでした。V4の `physical8` は、基底W2/W4/W6/W8から生成される物理重み12以下の非倍化・倍化障害を、スタビライザ商も含む既存の厳密アフィンソルバで解析します。

```powershell
Set-Location "$HOME\Downloads\APM_UNIFIED_V4"
py -3.12 .\test_physical_w8.py
py -3.12 .\apm_construct.py `
  --input .\example_good_192.json `
  --out .\runs\good192_physical8 `
  --stage physical8 `
  --w8-root-count 0 `
  --workers 8 `
  --w8-seconds-limit 60 `
  --progress-every 100
```

最初は `--w8-root-count 3` などに変更して試験できます（不完全時は UNDECIDED）。同じ `--out` に再実行すればroot計算を続きから行います。`0` は未完了rootを含む全範囲です。

- `NO_GO_CERTIFIED`：今回調べた物理低重み障害だけで、指定変更族に成功方向なしと厳密に判定。
- `UNDECIDED`：障害を排除できない方向が残る、あるいは計算・資源不足。**成功保証ではありません**。
- `physical_w8_report.json`：処理件数、条件件数、安全なアフィン方向集合の大きさ等。
- `physical_w8_conditions.jsonl`：生成した条件（完了時）。

全rootの新規完了とハッシュ整合性が必要です。`V3` の過去の支持・証明書・安全方向を流用しません。V4の新しい出力ディレクトリで実行してください。

数学的根拠・限界は `THEORY_PHYSICAL_W8_V4_JA.md` を参照してください。

### V4物理障害の監査（全root完了後）

```powershell
py -3.12 .\audit_physical_w8.py `
  --input .\example_good_192.json `
  --out .\runs\good192_physical8
```

これは構成アルゴリズムとは別の**独立検証**です。障害のアフィン方程式を満たす変更方向と対応する具体的な物理論理演算子を、実際のP行列で照合します。対象は非row型の障害条件です。row-quotient/倍化条件が含まれる場合は `unhandled_condition_types` に表示されるため、監査範囲の外にあるものを検証済みと解釈しないでください。

---

# V5追記：W10/W12と物理的な負の障害判定（2026-11-03）

V5では `lowweight12` と `physical12` を追加した。まず `python test_base_w12.py` を実行し、詳細は `CHANGELOG_V5_JA.md` / `THEORY_W10_W12_V5_JA.md` を参照すること。

Windows PowerShell 5.1 / Python 3.12：

```powershell
Set-Location "$HOME\Downloads"
Expand-Archive -Path ".\APM_V5_code.zip" -DestinationPath "." -Force
Set-Location ".\APM_UNIFIED_V5"
py -3.12 .\test_unified.py
py -3.12 .\test_algebraic_w2w4.py
py -3.12 .\test_algebraic_w6.py
py -3.12 .\test_algebraic_w8.py
py -3.12 .\test_physical_w8.py
py -3.12 .\test_base_w12.py
```

続いて単一seed・単一Pを入力し、有限のroot窓だけを新規計算する。**初回は `--root-count 1` でパイロット**とし、途中で停止しても同じ `--out` に再実行すればチェックポイントから再開する。`--root-count 0` は全rootをキューに入れ、大きな計算が必要になるため初回には推奨しない。

```powershell
py -3.12 .\apm_construct.py `
  --input .\example_good_192.json `
  --out .\runs\p192_v5 `
  --stage physical12 `
  --w8-root-count 0 `
  --w8-seconds-limit 60 `
  --root-count 1 `
  --node-limit 1000000 `
  --seconds-limit 60 `
  --workers 8 `
  --progress-every 100
```

すでに物理条件レポートが生成されている場合、射影非行空間型の個別障害を物理行列で独立再監査する。

```powershell
py -3.12 .\audit_physical_w12.py `
  --input .\example_good_192.json `
  --out .\runs\p192_v5
```

監査は `projected_nonrow` 限定。`W10_count=0` のような表示は途中探索ではW10の不在証明を意味しない。`ROOT_COUNTS={"X":0,"Z":0}` のときも署名付き進捗から得た核語の存在は利用できるが、全rootの完全性を主張してはならない。`UNDECIDED` は正常な未排除判定であり、改善可能の認定ではない。
