# APM D→A→B→C — Aの対称性による厳密なroot削減

## 目的と位置づけ
この版では既存の段階D（3個の改善不能性の十分条件）、段階Aの完全root列挙、段階Bの係数決定、段階Cの独立監査を変更せず、**段階AのW12列挙にだけ**証明可能な並進対称性の削減を追加する。

過去の支持集合・障害条件・改善係数・証明書は入力に利用しない。各実行時に初期seedから法P/2の行列を構成し、**その全列と全行群の接続を検査して**対称性を認定する。

## 数学的根拠
法 h=P/2、n=Lh の基底行列の列を `(b,x)`（`b=0,...,L-1`, `x∈Z/hZ`）とする。ある正の約数 `q|h` と、各検査行群 r および各論理型における移動量 `s_r` が存在し、すべての列 `(b,x)` で

`B(b,x+q) = row_group_shift_s(B(b,x))`

が厳密に成立するなら、列をx→x+qへ並進すると検査行の置換だけが生じる。従ってカーネルに属する支持と極小性が保存される。このコードは上式を**全ての列で確認**する。位数 `h/q` も確認し、X/Zで共通の最小 q を使う。

任意の非空極小支持Sの最小ブロック番号をbとすると、Sに含まれる当該ブロック内の任意の列を、`+kq` の並進で `0,...,q-1` に移せる。移動後のSの最小列番号もブロックb内の `0,...,q-1` にある。従って全ての極小支持の並進軌道には、`b*h,...,b*h+q-1` をrootとする支持が必ず含まれる。これら**Lq個の正準root**を完全列挙して軌道に沿って戻せば、全n個のrootの極小支持を漏れなく得る。

重要：同じブロック内のq個の正準rootが**すべてCOMPLETE**でなければ、そのブロックの残りrootを完成扱いにしない。閉鎖前に、並進で回復した正準rootの集合が直接列挙した集合と一致するか検証する。生成する非正準rootは毎回、零シンドローム、極小性、ハッシュをチェックする。既存のrootファイルとの不一致は例外で停止する。

## 既知の P=192 例
`known_d14_reachable_family.json` で構成した法96のB行列は、X/Z両側とも `q=24`, `h/q=4` が全列で成立した。この入力に限り直接探索対象は各側1152から288rootに減る（4倍のroot数削減）。**計算時間が4分の1になるという意味ではない**。root 0などの難しいrootのDFSは依然重い。対称性がなければq=hとなり削減しない。

## 実行方法（PowerShell 5.1 / Python 3.12）

```powershell
Set-Location "$HOME\Downloads"
Expand-Archive -LiteralPath ".\apm_a_orbit.zip" -DestinationPath "." -Force
Set-Location ".\APM_DABC_ORBIT_A"
py -3.12 .\test_orbit_A.py
```

既存の `APM_DABC_E2E\runs\known_d14_e2e` に付け足して使用できる（入力seed・P・許容変更族が全く同じ場合のみ）。**新しい展開先のrunsフォルダは別物なので、既存の計算を引き継ぐには `--out ..\APM_DABC_E2E\runs\known_d14_e2e` と指定する。** はじめに最後のブロック `b=11` を検証する小規模パイロット：

```powershell
py -3.12 .\run_DABC_e2e.py `
  --input .\known_d14_reachable_family.json `
  --out ..\APM_DABC_E2E\runs\known_d14_e2e `
  --symmetry-a `
  --start-root 1056 `
  --root-count 24 `
  --node-limit 10000 `
  --seconds-limit 10 `
  --workers 4 `
  --progress-every 12
```

期待される数学的動作：正準root X/Z各24件がCOMPLETEなら、全並進像により X/Z各96件をCOMPLETEとできる。それ以外のrootは未完了のため `UNDECIDED` が正しい。最新の `result.json` と `DABC_pipeline_status.json` で確認する。`base_kernel\APM_TRANSLATION_SYMMETRY.json` に行列由来の対称性、`A_orbit_independent_audit.json` に並進復元の独立再照合結果が保存される。

正準rootをさらに進める例：

```powershell
py -3.12 .\run_DABC_e2e.py `
  --input .\known_d14_reachable_family.json `
  --out ..\APM_DABC_E2E\runs\known_d14_e2e `
  --symmetry-a `
  --root-count 8 `
  --node-limit 1000000 `
  --seconds-limit 60 `
  --workers 8 `
  --progress-every 8
```

`--start-root` 省略時、まだ完了していない正準rootを小さい順に選ぶ。同じフォルダで再実行すると正準rootの途中進捗を継続する。特定のrootに固執せず分散する場合は `--start-root` を指定する。

## 完全性と停止基準
* `SYMMETRY_VERIFIED=YES` は行列上の対称性を検証した意味であり、距離保証ではない。
* `SYMMETRY_CLOSED_BLOCKS` はそのブロックの正準rootが全完了し、全像の照合が完了したときだけ増える。
* Cは全rootの完全カタログ、完全なアフィン障害条件と商判定、Bの係数決定が揃うまで成功にしてはならない。
* 既知の達成係数の存在を検証に流用せず、今回の入力からA/B/Cを新規計算する。
* この変更だけではW12 root0の高い計算量や、Aの完全解析・B/Cの完走という未解決課題は解決しない。

## 実行テスト済み
`test_orbit_A.py` : 40個の小規模（ランダムなブロック係数）で全root DFSの極小支持と並進で復元した支持を完全比較。改ざんファイルを拒否。P=192実入力の全列接続を検証して、最終ブロックの正準24 rootから96 rootを復元。

旧 `test_DABC_integration.py` と `test_base_w12.py` に変更なし。
