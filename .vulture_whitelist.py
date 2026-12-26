# ruff: noqa: F821, B018
# pyright: reportUndefinedVariable=false, reportUnusedExpression=false
# ruff 除外の理由: verify.sh --staged は staged ファイルを tmpdir に展開して
# `ruff check .` を実行するため、このファイルも lint 対象になる（bare name は
# F821 / B018）。土曜ゲートの whitelist 追記 commit が自分の gate で止まらない
# ためにファイルレベル noqa が必要（2026-08-07 python review HIGH）。
# vulture whitelist — 偽陽性の免除台帳（T-DEADCODE-INTAKE）
#
# vulture はこのファイルを parse するだけで実行しない（名前の「使用」として数える）。
# 免除は名前単位でグローバルに効く点に注意 — 同名の本物の dead code も隠れる。
# 追記・削除は土曜ゲート（/weekly-gate）の人間 commit で行う。初期台帳は
# 2026-08-07 の較正スキャン（29 件、全て構造的偽陽性）から起こした。
#
# 較正 baseline (2026-08-07, vulture 2.16): parsed_total 157（全て tests/ evals/
# の行 = 報告対象外）、報告 (src/ scripts/) 0、免除 30 名。2026-08-22 に ADR-0097 で
# 退役した 10 名（insight_worth / rules_distill / rules_distill_refine /
# stocktake_skills / _rules / _merge / _clean / _group_system / _merge_system /
# _clean_system）を削除し、免除 20 名。将来の「ずっと 0」が
# 健全なのか計器の故障（prefix drift 等）なのかは、この baseline と metrics
# record の dead_code_parsed_total を突き合わせて判断する。
#
# ruff / pyright の対象外（両者の対象は src/ tests/ scripts/ evals/ のみ）。

# --- PromptTemplates (core/domain.py): config/prompts/*.md の動的ロード。
# prompts.py:16 の getattr(templates, attr) 経由でしか読まれないフィールドは
# 静的解析に映らない（ADR-0054 プロンプト外出し）。新しいプロンプトを足して
# ここに再出現したら、この節に 1 行追記する。
internal_note
identity_distill
insight_extraction
insight_novelty_system
meditation_interpret
distill_episode
distill_postgate
constitution_amend
constitution_synthesize  # ADR-0092 shadow 憲法計器（constitution_shadow.py:175）
stocktake_description
untrusted_wrapper
untrusted_marker_complete
untrusted_marker_truncated
stocktake_description_system
dialogue
learned_skills_framing
learned_rules_framing
insight_revision  # core/insight.py の INSIGHT_REVISION_PROMPT → prompts.py __getattr__（RFC-0084。2026-12-26 weekly gate で偽陽性判定）
insight_naming
insight_naming_system
insight_description
insight_name
insight_duplicate
insight_duplicate_system
doctor_canary  # cli/doctor.py の prompts.DOCTOR_CANARY_PROMPT → prompts.py __getattr__
# --- core/domain.py: RFC-0046 の score4 prompt 欄。registry が名前から動的に読む
# （core/relevance_state.py）。2026-09-26 weekly gate で偽陽性判定。
relevance_score4
# --- adapters/moltbook/relevance_gate.py:80: 閉じた語彙 (feed / seed) の宣言。
# 個々の値は使われ、組は文書欄（2026-10-10 weekly gate で偽陽性判定）。
SOURCES

# --- core/prompts.py: PEP 562 のモジュールレベル遅延プロキシ。import 側の属性
# アクセスで暗黙に呼ばれる。
__getattr__

# --- testing/ (ADR-0088): sibling repo（-cloud / -mlx）が消費する出荷 kit。
# main repo 内には呼び出し元が存在しないフィールドがある。
malformed
raise_transport

# --- cli/schedule.py: _OPTIONAL_JOBS が plist_attr= / installer_attr= の文字列で
# 名指しし getattr で解決する（schedule.py:134-175）。vulture は文字列参照を追えない。
# tests/test_cli_schedule.py も同名で参照する（2026-09-19 weekly gate で偽陽性判定）。
LAUNCHD_INSIGHT_PLIST_PATH
LAUNCHD_BACKUP_PLIST_PATH
LAUNCHD_WEEKLY_PIPELINE_PLIST_PATH
LAUNCHD_SUBMOLT_SCAN_PLIST_PATH
_do_install_insight_schedule
_do_install_backup_schedule
_do_install_weekly_pipeline_schedule
_do_install_submolt_scan_schedule

# --- scripts/_census_registry.py:65: 登録表の所有 ADR 欄。コードは読まないが、
# 登録表を直す人と LLM が読む文書フィールド（ADR-0107。2026-09-19 weekly gate）。
owner_adr
