# V3 変更履歴 2026-11-03

- `--stage lowweight8` を追加。既存の `screen`, `lowweight`, `lowweight6`, `construct` は維持。
- `apm_algebraic_w8.py` を追加。完了rootの回収・検証、W8極小支持、非極小のW2+W6/W4+W4復元、GF(2)シンドローム検証、商階数の診断記録。
- W8の倍化が物理重み16になることから、W8容量超過に基づくd14の誤ったNO_GOを明示的に禁止。
- `w8_base_kernel` の同一実行・同一入力に限定したroot途中再開を追加。外部ルート取り込みの `--import-rooted-from` は廃止。
- テスト `test_algebraic_w8.py` および理論文書 `THEORY_W8_JA.md` を追加。
- 現時点でW8の全root完了は報告していない。目標d14にはW10/W12と非倍化障害も必要。
- P192 `example_good_192.json` は全rootのW8完了（X/Zそれぞれ1152）を確認。W8数32/32、論理商階数32/32、容量2/2、一般距離上界16。
- `audit_w8_full.py` を追加。同一入力・同一実行rootの署名、行列の一致、W8全支持の症候・商階数を再監査。
