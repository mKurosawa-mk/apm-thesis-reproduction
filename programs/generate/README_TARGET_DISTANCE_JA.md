# 単一初期seed × 指定距離 d のDABC構成 (V1)

この版は入力が **1つの初期seed・1つのP・1つの距離下界d** です。

## 対応状況

- J=3、L=12。Pは4の倍数。対象係数変更族は選択した `+P/2` 方向のみ。
- **--target-distance 10,12,14** に対応。未指定なら従来どおり14。
- d=10 → 重み8以下の障害を除去。d=12 → 重み10以下。d=14 → 重み12以下。
- 基底核の完全列挙は保守的に **重み12まで** 実施する。したがって d=10,12 はまだ計算時間が最適化されていない。
- J=3の奇数列重みから零シンドロームベクトルは偶数重みのみ。奇数重みの検査を飛ばせる。
- **d>=16 の保証はこの版で未対応**。W14などと理論・列挙・商判定の追加検証が必要。黙ってd14の証明書をd16として出さない。
- 目標d=10,12では、d14用D1-D3とW6（物理重み12）によるNO-GOをスキップする。W2/W4の上界8などは **目標より厳密に小さい** 場合だけNO_GOとする。その後の完全なA/Bで判定する。
- 距離目標が異なれば別の出力フォルダに保存する。既存チェックポイントを異なる距離の証明に流用しない。
- 中断再開が可能だが、**同じ --out には同じ seed/P/d/変更族しか入れられない**。既存のABC1000稼働フォルダは触らない。
- 正結果は従来と同じ**条件付き**下界保証。独立Cは物理行列、完全ルート記録、A/B障害条件の再検査を実施。根列挙と障害導出アルゴリズム自体を独立再導出した証明ではない。

## Windows PowerShell

ZIPをDownloads直下へ展開した場合：

```powershell
Set-Location "$HOME\Downloads\APM_DABC_SINGLE_SEED_TARGET_V1"
py -3.12 .\test_target_distance.py

py -3.12 .\run_general_seed.py `
  --input .\known_d14_reachable_family.json `
  --P 192 `
  --target-distance 12 `
  --out "$HOME\Downloads\APM_TARGET_RUNS\sample_P192_d12" `
  --workers 12 --root-batch 0 --node-limit 0 --seconds-limit 0 --max-rounds 0
```

`--target-distance 14` にすると元の距離14の目標で走ります。
`--target-distance 16` は未対応として入力エラーで終了します。W14までの完全列挙と障害条件の独立検証が未完成のため、d>=16を保証したとは報告しません。

入力JSONは元の `{"seed":{"a":[],"b":[],"c":[],"d":[]}}` 形式に加え、 `target_distance` フィールドでも目標距離を指定できます。CLI引数で指定すればCLIが優先されます。

## 出力

`GENERAL_STATUS.json` の `target_distance`, `certified_lower_bound`, `status`、
`result.json` の `analysis_weight_threshold`, `target_distance`、
`C_independent_audit.json` の `target_distance` を照合してください。

`CONSTRUCTED_AND_C_AUDITED` のみ構成成功。
`PROVEN_NO_SOLUTION_IN_SPECIFIED_FAMILY` は入力した変更族の範囲でのみ解なし。
目標d10/12では適用できないd14専用D定理を省いているため、早期NO_GO件数はd14と異なります。

## 注記

元の `APM_DABC_ABC1000` フォルダ／スケジュールされたタスクを上書きしてはいけません。

## テストの範囲

`test_target_distance.py`：入力正規化、目標距離とハッシュの分離、記号的障害の重み制限、小規模核語テスト、および目標10/12で不適用なW6早期排除をスキップする実行テスト。

`test_DABC_integration.py`：従来の目標14の統合回帰。物理行列の独立再構成と、A不完了時の証明拒否まで検査。

**注意**：目標10/12について実際にAの全rootを完走させてC合格となる実データによる長時間E2Eテストはこの配布版では未実施です。実行後は `CONSTRUCTED_AND_C_AUDITED` を確認し、監査レポートの対象距離と一致することを確認してください。
