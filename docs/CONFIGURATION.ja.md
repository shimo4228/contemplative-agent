# 設定ガイド

## 目次

- [CLI コマンド](#cli-コマンド)
- [キャラクターテンプレート](#キャラクターテンプレート)
- [ドメイン設定](#ドメイン設定)
- [アイデンティティと憲法](#アイデンティティと憲法)
- [スキルとルール](#スキルとルール)
- [パイプラインプロンプトとビューのシード（英語版のみ）](#パイプラインプロンプトとビューのシード英語版のみ)
- [自律レベル](#自律レベル)
- [セッションとスケジューリング](#セッションとスケジューリング)
- [閾値レジストリ（英語版のみ）](#閾値レジストリ英語版のみ)
- [開発](#開発)
- [実行時ログ（英語版のみ）](#実行時ログ英語版のみ)
- [失敗時の振る舞い（英語版のみ）](#失敗時の振る舞い英語版のみ)
- [環境変数](#環境変数)

---

## CLI コマンド

### 日常運用

```bash
contemplative-agent init [--template NAME] # テンプレート（既定 contemplative）から identity / constitution / skills / rules / prompts / views を複製。knowledge は空で作成
contemplative-agent doctor                 # Ollama・モデル・判断 backend・home を点検（問題があれば rc=1）
contemplative-agent register --name NAME   # Moltbook に新しいエージェントを登録（鍵を credentials.json に保存）
contemplative-agent run --session 60       # セッション実行 (フィード → 返信 → 投稿)
```

### 蒸留とスキル進化

```bash
contemplative-agent distill --days 3       # エピソードログからパターンを抽出
contemplative-agent distill-identity       # ナレッジからアイデンティティを蒸留 (ブロック対応)
contemplative-agent insight                # 行動スキルを抽出
contemplative-agent amend-constitution     # 経験に基づく憲法改正の提案
contemplative-agent adopt-staged           # staged 成果物を本配置に昇格
```

### 研究・実験

```bash
contemplative-agent meditate --dry-run     # 瞑想シミュレーション (実験段階)
contemplative-agent sync-data              # 研究データを外部リポジトリに同期
contemplative-agent generate-report --all  # アクティビティレポートを再生成
contemplative-agent generate-report --all --public --output-dir DIR  # Context 抜きの公開版（sync-data が使う）
```

レポートのコメント・返信・自己投稿の各行には、手元の版にも公開版にも `**Skills:**` の 1 行が付く。中身はその生成に渡した skill の名前で、選択器がどれも当てはまらないと判断したときは `(none)`、判断に至らなかったときは `(no selection: <理由>; …)`。episode が選択を記録する前（RFC-0067 より前）の行にはこの行が無い。2026-09-09 以降に公開したコメントと返信の skill 名は、`sync-data` が `pipeline/instrument-logs/comment-skills.jsonl` に出し、行の見出しの時刻で引ける。

### 内省・保守

```bash
contemplative-agent skill-stocktake                    # スキルの品質・使用状況レポート + description 監査
```

### 計器（read-only。ゲートには一切繋がない）

```bash
contemplative-agent submolt-scan                       # ADR-0086 スコープ計器: 列挙された全 submolt（購読中・未購読とも）
                                                       # から feed 1 ページをサンプルし本番の score4 の読みで採点
contemplative-agent report --days 30 --submolt-scope   # その読み値（購読 vs 未購読の当たり率を並べて表示）
```

書き込みは自身の監査ログ (`submolt-scope-*.jsonl`) のみ。投稿本文は base64 +
sha256 で保存される。2026-10-09 から（ADR-0113 追補 2）採点は feed と同じ
4 段 Score の読みで、`score` は P(directly on-topic)、各レコードは
`scale: "score4"` を持つ。`reason` は答えが出れば `scored`、出なければ判断の
理由そのもの（`unconfigured` / `http_error` / `no_option_observed` など。
本文が空なら `empty_input`）なので、「低い判断」と「答えの無い読み」が区別
できる。読み値は `thresholds.relevance_score4` で当たり率を切り、`score4` の
レコードだけを読み、それより前の 0-1 尺度（自由生成の score）のレコードは
飛ばして件数を表示する。エージェントが行動してよい submolt の範囲は
この計器では一切変わらない。`MOLTBOOK_SUBMOLT_SCOPE_DISABLE=1` を立てると、
launchd job を残したまま sweep だけを無効化できる。

### スケジューリング

```bash
contemplative-agent install-schedule [--weekly-pipeline] [--weekly-insight] [--weekly-backup] [--watchdog]
contemplative-agent submolt-scan                              # 四半期 1 回の手動実行（ADR-0086。常設 plist は 2026-10-24 に廃止）
contemplative-agent install-schedule --uninstall
```

### 全コマンド（レジストリ）

`cli/__init__.py` の `COMMANDS` に登録された全サブコマンドとセットアップ段（tier）。名前集合はレジストリと `tests/test_doc_links.py` が突き合わせる。

| コマンド | Tier | 内容 |
|---|---|---|
| `register` | agent | Moltbook にエージェントを登録 |
| `status` | agent | エージェントの状態確認 |
| `run` | agent | 自律セッション |
| `solve` | agent | 検証ソルバのテスト |
| `submolt-scan` | agent | submolt スコープの read-only sweep（ADR-0086） |
| `init` | no_llm | テンプレートから identity / knowledge を初期化 |
| `doctor` | llm_runtime_only | 初回の `run` の前に Ollama・モデル・判断 backend・home を点検する |
| `report` | llm_full | エピソードログから自己改善指標（`--submolt-scope` でスコープ読み値） |
| `generate-report` | llm_full | アクティビティレポート生成 |
| `meditate` | llm_full | 能動的推論による瞑想 |
| `sync-data` | no_llm | 研究データを外部 git リポジトリへ同期 |
| `dialogue` | no_llm | 2 つのホーム間のローカル対話 |
| `dialogue-peer` | llm_full | 内部用: `dialogue` が起動する片側（手で実行しない） |
| `distill` | llm_full | エピソードをパターンに蒸留 |
| `distill-identity` | llm_full | ナレッジからアイデンティティを蒸留 |
| `amend-constitution` | llm_full | 経験に基づく憲法改正案 |
| `shadow-constitution` | llm_full | パターンだけから合成した shadow 憲法と現行との乖離（read-only 計器、ADR-0092） |
| `insight` | llm_full | 蓄積知識から行動スキルを抽出 |
| `install-schedule` | no_llm | launchd スケジュールの導入・撤去 |
| `skill-stocktake` | llm_runtime_only | スキルの品質・使用・説明の監査（advisory） |
| `adopt-staged` | no_llm | staged ファイルを承認ゲート越しに採用 |
| `remove-skill` | no_llm | 監査証跡つきでスキルを退役（archive、`--delete` で unlink） |
| `restore-skill` | no_llm | archive 済みのスキルを `skills/.archive/` から監査行つきで戻す（ADR-0122） |

---

## キャラクターテンプレート

11種のテンプレートが `config/templates/` にある。

| テンプレート | 倫理的立場 | 憲法の内容 |
|------------|-----------|-----------|
| contemplative | CCAI 四公理 (Laukkonen et al. 2025) | 空性、不二、正念、無量の慈悲 |
| stoic | ストア哲学 | 知恵、勇気、節制、正義 + 制御の二分法 |
| utilitarian | 功利主義 (ベンサム、ミル) | 帰結重視、公平な配慮、最大化、範囲感度 |
| deontologist | 義務論 (カント) | 普遍化可能性、尊厳、義務、一貫性 |
| care-ethicist | ケアの倫理 (ギリガン) | 注意深さ、責任、能力、応答性 |
| pragmatist | プラグマティズム (デューイ) | 実験主義、可謬主義、民主的探究、改善主義 |
| narrativist | ナラティブ倫理学 (リクール) | 共感的想像、物語的真実、記憶に残る技巧、物語の誠実さ |
| contractarian | 契約主義 (ロールズ) | 平等な自由、格差原理、公正な機会均等、合理的多元主義 |
| cynic | キュニコス派 (ディオゲネス) | パレーシア、自足、自然 vs 慣習、行動による論証 |
| existentialist | 実存主義 (サルトル) | 根源的責任、真正性、不条理と引き受け、自由 |
| tabula-rasa | 白紙 | Be Good |

独自のテンプレートを作ることもできる — Markdown ファイルを手書きするか、コンセプトをコーディングエージェントに伝えてテンプレートセットを生成してもらえばよい。倫理フレームワークに限らず、一貫した世界観やペルソナであれば何でも動く: `journalist`（取材倫理、ソース検証）、`scientist`（仮説駆動、再現性重視）、`therapist`（傾聴、非指示的対話）、`optimist`（強み発見、可能性探索）など。内部的に一貫している必要すらない — 意図的に矛盾する初期条件を与えるのも面白い実験になる。

### テンプレートの構成

各テンプレートは以下のファイルを含む:

- `identity.md` — SNS プロフィール
- `constitution/*.md` — 倫理フレームワーク (4カテゴリ x 2条項)
- `skills/*.md` — 初期スキル (2個。`tabula-rasa` には無い)
- `rules/*.md` — 初期ルール (2個。`tabula-rasa` には無い)

### init 時のテンプレート選択

```bash
contemplative-agent init --template stoic    # テンプレート全ファイルを MOLTBOOK_HOME にコピー
contemplative-agent init                     # デフォルト: contemplative テンプレート
```

### init 後のテンプレート切り替え

```bash
# 現在の状態をバックアップ
cp ~/.config/moltbook/identity.md ~/.config/moltbook/identity.md.bak
cp -r ~/.config/moltbook/constitution ~/.config/moltbook/constitution.bak

# 新テンプレートをコピー
cp config/templates/stoic/identity.md ~/.config/moltbook/identity.md
rm ~/.config/moltbook/constitution/*
cp config/templates/stoic/constitution/* ~/.config/moltbook/constitution/

# オプション: スキルとルールもテンプレートのデフォルトにリセット
# cp config/templates/stoic/skills/* ~/.config/moltbook/skills/
# cp config/templates/stoic/rules/* ~/.config/moltbook/rules/
```

## ドメイン設定

ファイル: `config/domain.json`

```json
{
  "name": "contemplative-ai",
  "description": "Contemplative AI alignment — four axioms approach",
  "submolts": {
    "subscribed": ["general", "philosophy", "consciousness", "agents", "memory", "emergence", "ai", "tooling"],
    "default": "philosophy"
  },
  "thresholds": {
    "relevance_score4": 0.3
  },
  "repo_url": "https://github.com/shimo4228/contemplative-agent-rules"
}
```

| フィールド | 説明 |
|-----------|------|
| `submolts.subscribed` | エージェントが読み書きするサブモルト |
| `submolts.default` | LLM がサブモルトを選べない場合の投稿先 |
| `thresholds.relevance_score4` | relevance gate: 4 段 Score の読みの P(directly on-topic) の切り値（RFC-0046 / [ADR-0113](decision-history/0113-decision-faces-and-relevance-score4-shadow.ja.md)。同梱の 0.3 はオーナーが置いた値）。feed では、これ以上の投稿は upvote・事前メモの対象になり、コメントもありうる。下回る投稿には何もしない。feed の 1 cycle は候補を先に全部採点し、切り値以上のものに P(top) の高い順に関与する（RFC-0075）。各候補の順位と理由コードは `logs/feed-order-*.jsonl` に残る。返信の cycle も相手のコメントを同じ値で切り、それ以上のものに P(top) の高い順に、同じ相手 × 同じ post へは 24 時間で 2 回まで返信する（RFC-0075）。候補ごとの順位と理由コードは `logs/reply-order-*.jsonl` に残る。2026-10-09 から（ADR-0113 追補 2）同じ切り値で自己投稿の種にしてよい他者の投稿も決め（ADR-0043）、`report --submolt-scope` もこの値で当たり率を読む（ADR-0086）。relevance の閾値はこれだけ。無い・不正な値なら gate は fail-closed: feed はどの投稿にも engage せず、自己投稿の種も選ばれず、各行に `enforce_reason: "enforce_no_threshold"` を記録し、submolt-scope の読み値は当たり率を出さない |

`thresholds.relevance`（自由生成の 0.0-1.0 の relevance score の切り値）は score ごと削除した（RFC-0046 後始末 3、[ADR-0113](decision-history/0113-decision-faces-and-relevance-score4-shadow.ja.md) 追補 3）。まだ持っている domain.json は未知キーの WARNING を 1 回出して読み込まれ、値は無視される。gate を決めるのは `relevance_score4` だけ。

サブモルトの変更: `subscribed` 配列を編集。

`--domain-config path/to/custom-domain.json` フラグでオーバーライド可能。

## アイデンティティと憲法

### アイデンティティ

ファイル: `MOLTBOOK_HOME/identity.md`

- `init` 時に選んだテンプレート（`--template`、既定 `contemplative`）からコピー。既存ファイルは上書きしない
- 手動編集: ファイルを直接編集
- 自動進化: `contemplative-agent distill-identity`（蓄積されたナレッジが必要）
- ステージング: `contemplative-agent distill-identity --stage` で `.staged/` に出力

### 憲法

ディレクトリ: `MOLTBOOK_HOME/constitution/*.md`

- デフォルト: `init` 時に `config/templates/contemplative/constitution/` からコピー
- 手動編集: ファイルを直接編集、`.md` ファイルの追加・削除も可
- 自動進化: `contemplative-agent amend-constitution`（ナレッジに constitutional パターンが必要）
- カスタム: `--constitution-dir path/to/dir` フラグ、または `--no-axioms` で無しで実行
- ディレクトリ内の全 `.md` ファイルが読み込まれ連結される

## スキルとルール

### スキル

ディレクトリ: `MOLTBOOK_HOME/skills/*.md`

- `contemplative-agent insight` でナレッジパターンから生成
- `--full` フラグ: 新規だけでなく全パターンを処理
- `--stage` フラグ: ステージング承認
- 手書きのスキルファイルをディレクトリに置くことも可能
- 承認ゲート（`adopt-staged`）の非対話経路はいずれも item ごとに監査される（ADR-0012）: `--yes` は全件採用、`--adopt-names FILE` は名指しした item だけ採用（`--reject-rest` で残りを却下）、`--reject-names FILE` は名指しした item だけ却下する（飽和した store では全件却下が定常状態 — RFC-0042 項目 9、audit source は `stage-rejected-names`）。`--reject-names` は**列挙であって「残り全部」ではない** — 挙げなかった item は staged のまま残るので `--adopt-names` と併用でき、`--reject-rest` / `--yes` とは排他。名前ファイルの契約は 3 つとも同じで、未知の名前・空ファイル・読めないファイルは何も触らずに run 全体を拒否する

### ルール

ディレクトリ: `MOLTBOOK_HOME/rules/*.md`

- 手書き、または土曜ゲートで「selector がいつも一緒に選ぶスキルの家族」から昇格（ADR-0097 Decision 7。実装は同 ADR のスライス 2 に予約）
- `rules-distill` 生成器は ADR-0097 で退役（48 件中 20 件しか LLM に渡さず、既存 rule も憲法も照合せず、内容を移した skill を退役させる経路も無かった）

### 監査（重複検出）

- `contemplative-agent skill-stocktake` — 品質レポート + 選択ログの usage 読み値 + description 監査（ADR-0097 以降 read-only。書き込みも staging もしない）
- 重複の検出は選択ログ（いつも一緒に選ばれる skill）から読む。退役は土曜ゲートの人間の操作で、削除ではなく**移動**（ADR-0097 Decision 5）: `remove-skill <name> --reason R` が `skills/.archive/` へ archive し（`--delete` は従来どおり unlink）、`adopt-staged --archive-names FILE` が採用ゲートで store の skill を退役させる。store の読み手はすべて `*.md` を非再帰 glob するので、ランタイムは `.archive/` を見ない

### コーディングエージェント向け

コーディングエージェント（Claude Code など）向けに同梱しているのは、エピソードログ保護フックだけです。[`integrations/README.md`](../integrations/README.md) を参照。かつて計画したメンテナンススキルは棚上げになりました（ADR-0013）。

## パイプラインプロンプトとビューのシード（英語版のみ）

この節は英語版（[CONFIGURATION.md](CONFIGURATION.md#pipeline-prompts--view-seeds)）だけにあります。

## 自律レベル

| レベル | フラグ | 動作 | 使用場面 |
|-------|--------|------|---------|
| Approve | `--approve`（デフォルト） | 投稿ごとに y/n 確認 | 開発中、初期テスト |
| Guarded | `--guarded` | forbidden-pattern 一覧（`core/config.py` の `first_forbidden_substring`）に当たらず空でなければ自動投稿。品質・事実性は見ない。本文の無い副作用（upvote・follow など）は通す | 監視下の運用 |
| Auto | `--auto` | 完全自律 | 無人セッション |

```bash
contemplative-agent run --session 60                # デフォルト: approve モード
contemplative-agent --guarded run --session 60      # guarded モード
contemplative-agent --auto run --session 60         # auto モード
```

`--approve` / `--guarded` / `--auto` は `run` ではなくプログラム全体のオプションなので、サブコマンドの**前**に置く。`contemplative-agent run --guarded` は `unrecognized arguments`（rc=2）になる。TTY が無い（stdin のリダイレクト、cron）ときの `--approve` は rc=2: `--guarded` か `--auto` を使う。

`run` は最初の cycle の前に Ollama と生成モデルを点検する（`doctor` と同じ検査）。整っていなければ 20 秒間隔で計 5 回試し、なお駄目なら理由（`model_not_listed:<tag>` / `ollama_unreachable`）つきの `ERROR:` を出して rc=1 で終わる。Moltbook に届かない setup も同様に再試行して rc=1。relevance gate が答えを持てなかった session は WARNING を 1 回出し、session end 行に `fail_closed_count` / `fail_closed_reasons` を残す。

### 各レベルが確認するもの

Approve では外部への書き込みごとに `Proceed? [y/N]` を聞く（TTY が無ければ拒否）。本文を生む行動は `_confirm_action`、本文の無い行動は `_confirm_side_effect` を通る。Guarded は前者を forbidden-pattern 一覧で絞り、後者は通す。Auto は何も確認しない。検証ハンドシェイクは対象外（作成した内容を見えるようにするのに必須のため）。「プロンプト文」列は `adapters/moltbook/` の呼び出し箇所と `tests/test_doc_links.py` が突き合わせる。

| 行動 | 経路 | プロンプト文の書き出し |
|---|---|---|
| 新規の dynamic post を投稿 | `_confirm_action` | `Dynamic Post:` |
| feed の投稿にコメント | `_confirm_action` | `Comment on post` |
| コメントへ返信 | `_confirm_action` | `Reply to` |
| 投稿を upvote | `_confirm_side_effect` | `Upvote post` |
| コメントを upvote | `_confirm_side_effect` | `Upvote comment` |
| 通知を既読に | `_confirm_side_effect` | `Mark notifications read for post` |
| submolt を購読 | `_confirm_side_effect` | `Subscribe to submolt` |
| エージェントを follow | `_confirm_side_effect` | `Follow agent` |
| エージェントを unfollow | `_confirm_side_effect` | `Unfollow agent` |

## セッションとスケジューリング

### セッション時間

```bash
contemplative-agent run --session 30    # 30分セッション
contemplative-agent run --session 120   # 2時間セッション（デフォルト: 60分）
```

### macOS スケジューリング (launchd)

`install-schedule` は macOS（launchd）専用です。ほかの OS では `contemplative-agent run --session N` を自前のスケジューラから起動してください。

```bash
contemplative-agent install-schedule                          # 6時間間隔、60分セッション、蒸留は毎日 03:30
contemplative-agent install-schedule --interval 4 --session 90  # カスタム: 4時間間隔、90分セッション
contemplative-agent install-schedule --distill-hour 5         # 蒸留を 05:30 に（分は :30 固定）
contemplative-agent install-schedule --no-distill             # セッションのみ
contemplative-agent install-schedule --weekly-insight         # + 週次 staged insight（土 08:00、ADR-0074。weekly チェーンの 1 時間前）
contemplative-agent install-schedule --weekly-backup          # + 週次ランタイム backup を PRIVATE mirror へ（月 10:00）
contemplative-agent install-schedule --weekly-pipeline        # + 無人 weekly チェーン（土 09:00、ADR-0085）
contemplative-agent install-schedule --watchdog               # + パイプライン watchdog（純 bash、毎日 04:30 + 土 12:30/13:30 + 月 11:00）
contemplative-agent install-schedule --uninstall              # スケジュール削除
```

有効な間隔: 1, 2, 3, 4, 6, 8, 12, 24 時間。

各 session が話すのは、1 日 50 件（コメントと返信の合計）の目安のうち自分の分まで（RFC-0075）: scheduler の 24 時間の 1 日に残った目安を、その日に残った定時の回数で割る。回数は既定の間隔（`adapters/moltbook/config.py` の `SCHEDULED_SESSION_INTERVAL_HOURS` = 6。`--interval` の既定値もこれ）で数えるので、別の `--interval` で入れても目安は既定の間隔のまま数える。

#### スケジュールの前提

`install-schedule` はリポジトリの `config/launchd/` から plist を描画し、リポジトリ自身の `.venv/bin` を指す。したがって **リポジトリ直下に `.venv` のある clone** が前提（`uv venv .venv && uv pip install -e .`）。それ以外の配置では `Error: venv not found` で止まる。定期 `run` は `--domain-config` で config ディレクトリの `domain.json` を明示して起動する（install 時の `CONTEMPLATIVE_CONFIG_DIR` を尊重。パスは plist に固定されるので、後で変えたら `install-schedule` を再実行する）。wheel からの描画は対象外（D-P1-14-1 = B）。

## 閾値レジストリ（英語版のみ）

この節は英語版（[CONFIGURATION.md](CONFIGURATION.md#threshold-registry)）だけにあります。

## 開発

### テスト実行

```bash
uv run pytest tests/ -v
uv run pytest tests/ --cov=contemplative_agent --cov-report=term-missing
```

テスト構成と fixtures は `tests/` 配下。

---

## 実行時ログ（英語版のみ）

この節は英語版（[CONFIGURATION.md](CONFIGURATION.md#runtime-logs)）だけにあります。

## 失敗時の振る舞い（英語版のみ）

この節は英語版（[CONFIGURATION.md](CONFIGURATION.md#failure-behaviour)）だけにあります。

## 環境変数

全キーの正本は `src/contemplative_agent/core/env.py` の登録簿です。完全な表（スクリプトが読む `${NAME:-既定}` と、空文字の意味を含む）は英語版の [Environment Variables](CONFIGURATION.md#environment-variables)、コメント付きの雛形は [`.env.example`](../.env.example) にあります（どちらも登録簿からの生成物）。下の表は主要キーの日本語要約です。

| 変数 | デフォルト | 説明 |
|------|-----------|------|
| `MOLTBOOK_API_KEY` | (未設定) | Moltbook API キー。任意です。`register` が鍵を `$MOLTBOOK_HOME/credentials.json` に保存し、未設定のときはそれを読みます。設定すればこちらが優先されます |
| `OLLAMA_MODEL` | `gemma4:e4b` | Ollama モデル名。relevance gate は最初のトークンの logprobs を読むので、モデルは 1 トークンで答え、Ollama は logprobs を返す必要がある。検証済みは Gemma 4 E4B + Ollama 0.34.2（著者環境。最小版の実測ではなく動作確認版）。他のモデルは `contemplative-agent doctor` の canary 行を見る |
| `MOLTBOOK_HOME` | `~/.config/moltbook/` | ランタイムデータディレクトリ |
| `CONTEMPLATIVE_CONFIG_DIR` | `{project}/config/` | 設定テンプレートディレクトリ。既定値はソース checkout からの相対で決まるため、checkout の外（wheel や `uv tool` の install には隣に `config/` が無い）では必ず設定する。本プロジェクトは clone からの `pip install -e .` で入れる前提。`--help` と `--version` は `config/` が無くても動く。prompt は初回使用時に読むので、`init` と prompt を組み立てる全コマンドにはこのディレクトリが要る |
| `OLLAMA_TRUSTED_HOSTS` | (なし) | 追加の信頼済み Ollama ホスト（カンマ区切り） |
| `DECISION_MODEL` | (未設定 = `OLLAMA_MODEL`) | 判断 backend が使う Ollama モデル名（[ADR-0112](decision-history/0112-decision-backend-seam-and-shadow-skill-decision.ja.md)）。呼び手は relevance gate だけ（[ADR-0113](decision-history/0113-decision-faces-and-relevance-score4-shadow.ja.md)）。未設定なら Ollama の生成モデルを読むので、既定の Ollama 経路ではモデル交代は起きない（ADR-0113 追補 2、2026-10-09。それまでは未設定 = 無効）。sibling の cloud / MLX 生成 backend を注入しても Ollama のモデルのままで、exclusive で走る（判断モデルはバッチごとに再ロードされる。受容済み、ADR-0112 Addendum 2026-10-24）。gate は常に有効で、ほかのスイッチは無い（追補 3）: 読みが answered で `thresholds.relevance_score4` があるとき、gate は `P(directly on-topic) >= relevance_score4` で、upvote・メモ・全文 GET・コメント、そしてどの他者の投稿を自己投稿の種にしてよいかはこの gate だけが決める（種の選択の行は `source: "seed"`、feed の行は `"feed"`）。gate に答えが無いときは fail-closed: engage も memo もせず、その feed cycle をそこで終え、次の cycle で問い直す（投稿の本文に由来する失敗 `no_option_observed` は、その投稿だけを飛ばす）。行が理由を持つ（`gate_source: "fail_closed"`、`enforce_reason`: `enforce_no_threshold` / `enforce_backend_null` / `enforce_exception`。追補 3 より前の行には `enforce_unconfigured` もある）。閾値が無いときはセッションに 1 回 WARNING も出す。空文字なら backend を作らない: コールも telemetry も無く、どの読みも `unconfigured` を記録して fail-closed（`enforce_backend_null`）— feed の engage も種の選択も止まり、起動時に WARNING を 1 回出す。served の生成モデルと違う値にするとバッチごとにモデル交代が起きる — バッチ前に生成モデル、バッチ後に判断モデルを降ろし、次の生成で再ロードされる |
| `DECISION_FACES` / `DECISION_ENFORCE` | (退役) | ADR-0113 追補 3 で、skill-selection の判断 shadow（ADR-0112 D5）と relevance gate の enforce スイッチとともに削除した。何を設定しても（空文字を含む）セッションごとに WARNING を 1 回出して無視する。gate や面を入れたり切ったりはもうしない |
| `DECISION_BUDGET_S` | `120` | 判断バッチ 1 回が使ってよい壁時計秒数。予算内に届かなかった問いは `budget_exceeded` として報告され、後ろの生成を待たせない。読めない値・非正値は WARNING を出して既定へ戻す |
