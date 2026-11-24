# V5 監査資料の再検証

`APM_V5_code.zip` を展開してから `APM_V5_audit.zip` を同じ `Downloads` に展開すると、監査用の実行ディレクトリが `APM_UNIFIED_V5\runs\v5_p192_proof` に追加される。

```powershell
Set-Location "$HOME\Downloads"
Expand-Archive -Path ".\APM_V5_code.zip" -DestinationPath "." -Force
Expand-Archive -Path ".\APM_V5_audit.zip" -DestinationPath "." -Force
Set-Location ".\APM_UNIFIED_V5"
py -3.12 .\audit_physical_w12.py `
  --input .\example_good_192.json `
  --out .\runs\v5_p192_proof
```

期待される監査結果：`PASS_V5_PROJECTED_NONROW_PHYSICAL_WITNESS_AUDIT`。

- W12途中進捗中で見つかった支持 X=3/Z=4（W10=0）、未完了root各側1、完了root各側0。
- W2–W8 の全カタログ生成用のW8根付き証拠は X/Z各1152。
- 128から608へ不良方向が拡大し、独立に8,864件の物理行列証人を検証。
- 残る1,440方向は `UNDECIDED`（改善可能とは認定しない）。

さらにroot計算を進めたい場合は `--out .\runs\v5_p192_proof` を指定し、既存の進捗を再開できる。これらのアーカイブは2026-11-03の本実行で**ユーザー提供のseedを新規計算して得た資料**であり、別のseedに流用してはならない。

*重要：監査プログラムは投影非行空間型の物理証人の存在を確認するものであり、行商分岐や倍化分岐の独立完全監査・W12完全性・正の距離保証を主張しない。*
