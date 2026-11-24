# V4追加内容（2026-11-03）

- `--stage physical8`：W2/W4/W6/W8の**入力から新たに生成した**基底核支持集合から、物理重み12以下の非倍化障害をアフィン条件で排除する必要条件スクリーン。
- W8全root未完了の場合は `UNDECIDED` のみ。
- 代数的な障害条件で全方向が覆われた場合のみ `NO_GO_CERTIFIED`（指定変更族内）。
- 条件が残る場合は必ず `UNDECIDED`。安全方向の存在を d>=14 の十分条件と誤読しない。
- `physical_w8_conditions.jsonl` と `physical_w8_report.json` に条件・件数・整合性SHAを保存。
- `test_physical_w8.py`：独立の物理二重被覆行列全探索とアフィン条件の照合、アーカイブ改ざん防止テスト。
- 従来の `screen`, `lowweight`, `lowweight6`, `lowweight8`, `construct` は維持。

**注**：V4での追加は **W8からの物理障害の解析**。W10/W12の完全な代数的早期スクリーンを実装済みと主張しない。`construct` ステージに従来から存在する全基底W12列挙・完全ソルバは別系統。
