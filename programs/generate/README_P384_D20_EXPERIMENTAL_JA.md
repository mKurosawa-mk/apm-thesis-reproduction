# generate2 P<=384 / W18拡張 — 実験版 (2026-11-18)

## 適用条件と検証済み範囲

- 固定: Kasai/APM CSS、J=3、L=12、4|P、12<=P<=384、半周期 +P/2 係数変更族。
- 入力 `-D`: 10、12、14、16、18、20。
- `-D 14` まで: 従来のW12完全基底カタログによる**条件付き構成保証**経路を維持。
- `-D 16/18/20`: **実験的な拡張**。必要な基底重み上限はそれぞれW14/W16/W18。
- **P=384でd>=20の符号構成を成功したとは主張しない**。W18の全rootと障害条件・B/Cの完走は未実証。

## 実施した改修

1. C++ root回路探索器と別ソース検証器のGF(2)行ビット表現を320行→576行(9×64 bit)に拡張。P=384の基底行数3P/2=576を格納できる。
2. 岡田型A、対称性閉包、独立軌道監査、rootカタログ、C監査の重みをW12/W14/W16/W18で動的に指定。
3. 低重み**回路**の完全列挙だけでなく、**互いに素な回路の和としての基底核語**を重み上限まで復元し、全核語が揃った場合だけA→Bに渡す。
4. 既存のアフィン障害・行空間商ソルバの閾値をtarget-2に引き上げて接続。新しい高重み領域の正当性はまだ小規模検証に限る。
5. `P>384`、不完全root、組合せ数・メモリ制限、証明木不整合は成功扱いにしない。d=20を指定しただけで距離20を保証することはない。
6. 出力 `main_algs/codes` は最初のC監査PASS結果1件のみ。失敗seedや未完了結果は保存しない（再開用runs内には残る）。

## パッチの適用

現在の `generate2` 実行を終了させ、バックアップを取る。既存の `Pxxx_Dyy` の証明木はC++ソースのハッシュが変わるので、新しい保存先で実行する（過去のフォルダを上書きしない）。

```powershell
$root = "$HOME\Research\main_algs"
Copy-Item "$root\generate2" "$root\generate2_backup_before_W18" -Recurse
Expand-Archive "$HOME\Downloads\APM_GENERATE2_P384_D20_PATCH.zip" -DestinationPath "$HOME\Downloads" -Force
Copy-Item "$HOME\Downloads\APM_GENERATE2_P384_D20_PATCH\*" -Destination "$root\generate2" -Force
Set-Location "$root\generate2"
py -3.12 .\test_p384_w18_extension.py
py -3.12 .\test_target_distance.py
```

## 実行例

```powershell
# 従来のd>=14。新しいRun出力先を明示する。
.\run.ps1 -P 192 -D 14 -Workers 8 -MaxSeeds 1 `
  -Out "$HOME\Downloads\APM_NEW_W18_ENGINE\P192_D14"

# d>=20の実験的構成。大きな計算資源を要する可能性が高い。
.\run.ps1 -P 384 -D 20 -Workers 4 -MaxSeeds 1 `
  -RootBatch 4 -NodeLimit 1000000000 -SecondsLimit 600 `
  -Out "$HOME\Downloads\APM_NEW_W18_ENGINE\P384_D20"
```

現在の `run.ps1` は既定でMaxSeeds=0（最初にC監査に通る1符号を得るまでseedを探索）だが、A段階の未完了時は**同じseedで安全に停止**し、NO_GO確定のときだけ次のseedへ進む。`-MaxSeeds 1` は初期動作検証向け。

## 現在の重大な計算量ボトルネック

P=384の基底はn=12(P/2)=2304変数、m=576検査。W18完全回路の全代表rootの証明探索はseed依存で極めて重い。rootの対称性周期もseedに依存する。回路列挙完了後、全核語への合成、そこから得る記号的障害の数が膨大になる。

補正位置Rの列挙では `|R| <= (18-wt(p))/2` が必要。例えば基底重み6で|R|<=6となり、外側変数が約2298個の場合、単純な6個選択は C(2298,6)=203203210372814862 通り。現行の障害ソルバの4個以上のR候補探索は原理的には網羅だが、この規模では現実的ではない。ここがd=20の本格達成のための**未解決の研究・実装課題**。

暴走予防: 
- W>=14の全核語合成は既定で最大200000語。超過→`UNDECIDED_RESOURCE_LIMIT`（`MaxComposedWords`を正の値で変更可能）。
- 4個以上のRの単純組合せ候補総数が20000000を超えたら→`UNDECIDED`・`EXACT_R_ENUMERATION_RESOURCE_LIMIT`（`MaxRCombinations`で変更可能、0は無制限で通常非推奨）。
- `MaxKernelDim=12` 超過時は現在の指数コスト制約で失敗閉路。これも肯定的保証ではない。
- 完全な高重み障害生成を現実的にするためには、Rの部分和探索/商空間での短重みシンドローム探索、全核語の非列挙型圧縮、根探索のメモリ・チェックポイント改善が次に必要。

## 検証

- C++の576行ビット境界（ビット575を含む）で60件のroot/W=4/8/12/16/18を小規模GF(2)全探索と比較し、探索器・別実装検証器が一致。
- 14件の小規模線形符号で回路→全核語合成を全2^n核語と照合し一致。
- P=384実APM係数から576行/2304変数の基底グラフを生成。ランダムseedの生成もP384で成功し、CSS・4cycle・階数を確認。
- P384・D20指定でW18のroot探索が始まり、未完了をUNDECIDEDとする処理を確認。ただしA独立軌道監査を含む全結合テストは大規模で未完了。
- D<=14の元の小規模回帰テストを実行。**大規模P384/W18での完全A・B・C・独立フルP距離検証は未実行**。

## 完了判定

`CONSTRUCTED_AND_C_AUDITED` は全root、全障害解析、選択方向のC再検証がPASSした場合のみ。新しいD>=16の場合は `experimental_high_target=true` の研究拡張として扱う。完全物理行列での独立距離探索ではないため、厳密な距離d=20とは記録しない。必要なら独立監査で下界・上界を別に確認する。
