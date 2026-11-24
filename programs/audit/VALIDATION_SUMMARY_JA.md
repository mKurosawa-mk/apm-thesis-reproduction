# 並列監査v2・パッケージ作成時の検証記録

| 検証内容 | 実測結果 |
|---|---|
| 受領オリジナルの `colored_exact.cpp` SHA-256 | `c1c01dffa1ffd1ce486de3a04f7c8c72c6763d31874f4aae0d99b58093041790`（変更なし） |
| 受領オリジナルのパターンファイルSHA-256 | `6d11c495348f8582450fc69b5d1c196bc1bd3c5e7d44ee16c19fb8fcbc49e297`（変更なし） |
| 元パッケージの自己テスト | 24小規模例と総当たり結果が一致 |
| Python単体テスト | 17件PASS |
| P192監査（4並列） | `PASS_EXACT_DISTANCE`、d=14、X/Z各全2304 root |
| P192監査（8並列） | `PASS_EXACT_DISTANCE`、d=14、X/Z各全2304 root |
| P192の逐次版と4並列・8並列の比較 | W4,6,8,10,12の各sideで `nodes`, `embeddings`, `filtered`, `stabilizers` 全項目一致 |
| 16並列スモークテスト | W4/W6でX/Z全rootが完了（対象 `target=6`, `--exact`） |
| W12埋め込みとスタビライザの数 | 両側6,912、逐次版と完全一致 |
| 意図的タイムアウト | `INCOMPLETE`、出口コード2、距離下界を認定しない |

上の時間計測は、逐次約49.5秒、4並列約16.5秒、8並列約13.8秒（初期 `execution.json` 時刻から最終チャンク終了まで）です。これは実行環境に依存します。

検証は**教員から受領したC++探索器のソースを無改変でコンパイルした結果**に基づきます。ただし保存ログの整合性確認だけでは、ログの過去の生成過程を暗号学的に保証するものではありません。

## 完全性についての要点

- 全物理root `0..n-1` を互いに素なチャンクに分割するため、各パターン・各rootの探索を欠かしません。
- 結果が全チャンク完了となるまで `PASS_DISTANCE_LOWER_BOUND` を認定しません。
- 重み14の証人は、C++の出力であっても入力済み証人であっても、別実装でシンドローム、行空間、奇数重なりを確認します。
- 探索器の数学的前提（列重み3、3検査行群、4サイクルなしなど）の確認と、全パターン網羅性は別の主張です。オリジナル実装自体の正当性は原研究に依存します。


## 追加ランチャー run.ps1 / scripts/run_cli.py の検証

- `-P 140 -workers 16` の引数受付、P/J/L不一致の拒否、入力ファイル不在の拒否、行列行数不一致の拒否、既存出力への上書き防止を確認。
- Pythonの既存単体テスト17件に新しい10件を追加し、合計27件がPASS。
- `scripts/run_cli.py -P 192 -workers 8 --seed examples/seed_teacher_20260918.json --witnesses examples/witnesses_teacher_20260918.json --out /mnt/data/run_cli_ref_p192 --budget 120` を実行し、X/Z全2304 rootのW4..W12探索と既知W14証人を再検算、結果 `PASS_EXACT_DISTANCE (d=14)`。その後に自動 `verify` がPASS。
- PowerShell自体はWindows実機での検証前。Windows環境で最初の起動を確認してください。

- `inputs/P192.json` に旧参照符号を一時配置し、**引数が `-P 192 -workers 8` のみ**の起動経路でも全root探索、事後 `verify`、`PASS_DISTANCE_LOWER_BOUND (d≥14)` が完了することを確認。試験後に `inputs/P192.json` は消去（配布時は自動で旧参照符号を使わない）。
