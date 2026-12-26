# ADR-0062: 作成時コンテンツ検証ハンドシェイク（LLM/コード併用ソルバ）と、可視化を条件とする記録ゲート

## Status

accepted

2026-06-28 amendment: 検証ソルバは、bounded LLM 推論の前に、LLM が出した短い数式をコード側で検算する
guarded extraction を試す。作成時ハンドシェイクと検証成功後にのみ記録するゲートは不変。同日の第2 amendment
として、solver 評価用の base64 challenge/outcome corpus である
`logs/verification-audit.jsonl` を追加する。

2026-06-28 第3 amendment: guarded LLM extraction の前段に決定論コードパーサ
（`verification_parse.code_parse_challenge`）を追加する（solver 順序: `code_parse` → `llm_extract`
→ `llm_reason`）。guarded EXPR/FINAL 経路は「LLM の数式と最終答が算術的に一致する」ことしか証明せず、
数式が難読化チャレンジ文を忠実に表すかは検証しないため、自己無撞着だが誤った提案（例:「twenty five +
twelve」に対し `20 + 12 = 32`）が通過していた（監査 corpus に live 失敗 2 件）。新パーサは有限 CAPTCHA
文法の算術と数詞復元を whole-token フラグメント一致で所有し（部分一致しないため "antenna" 等の carrier 名詞が
"ten" を注入しない）、precision-first で曖昧時（operand ≠2 / 演算不明 / 演算衝突）は `None` に棄権して
不変の LLM チェーンへフォールスルーする。出力の信頼境界は不変（コードで検算可能な数値のみ送信）であり、
security boundary 変更ではない機構 amendment のため新 ADR は不要。

2026-07-01 第4 amendment: `logs/verification-audit.jsonl`（2026-06-28〜07-01 の実チャレンジ 252件）で、
guarded `llm_extract` 経路が依然 16.1% 誤答、算術検算を一切持たない `llm_reason` フォールバックは 66.7% 誤答
と判明した。自己整合性ガード（`_reasoning_answer_is_self_consistent`）を追加し、自由記述の reasoning trace
から行頭の箇条書き記号・行末の `= <結果>` 節を除去した上で二項式に厳密一致する行を探し、guarded 経路が既に
使う `_compute_expression_answer` で再計算する。計算結果が FINAL と食い違えば、誤答を送信せず `None` に
fail-closed する。`temperature=0.0` のため単純な再生成 retry は同じ誤答を再現するだけで無意味であり、この
チェックは生成済みテキストへの後付け検算（追加の LLM 呼び出しなし）なのでレイテンシに影響せず、下記の
チャレンジ窓リスクを悪化させない。このガードは算術的自己整合性のみを証明し、数式の演算子が難読化文の
意図と一致するかは証明しない — 第3 amendment が `llm_extract` について既に記す限界と同一 — ため、演算子
取り違え（例: "45 と 20 の total" の正解が 65 なのに、自己整合した `45 - 20 = 25` を FINAL に述べる）は
依然通過する。`VerificationSolveResult.abstain_reason`（デフォルト `None`、追加のみ）を新設し、この理由と
将来の棄権理由を、新しいログスキーマなしで既存の audit `error` 列に流し込む。

2026-07-01 第5 amendment: 同じ監査コーパスで、決定論パーサの演算動詞辞書に実在の非対称性
（`decreases` はあるが `increases` が無い、`slows` はあるが `accelerates` が無い）が見つかり、かつ裸の
接続詞 "and" を一切扱わないため、コーパスで支配的な `llm_extract` 失敗パターン ——「X newtons and
Y newtons, what is total force?」—— がそもそも `code_parse` に到達していなかった。`increases`/
`increased`/`accelerates`/`accelerate` を、既存の対語と同じリスクプロファイル（構造的曖昧さの無い単一
動詞トークン）で新規登録した。裸の "and" を暗黙の加算シグナルとして扱うのはより危険 — コーパスは "and" を
基準量と乗数カウントの接続（"...and has three claws..."）や積を問う質問（"...and applies X, what is the
product?"）にも使う — なので、以下 4 ガードを**すべて**課す: (1) 動詞・記号による演算が1つも見つかって
いないこと（"and" が既存キューと組み合わさって第2の矛盾する演算を捏造することは絶対に無い）、(2) "and"
トークンが2オペランドの間に位置すること（本モジュールの他の全キューと同じ between 不変条件）、(3) 第2
オペランド以降に "total" cue 語が出現すること（product/multiplied を問う質問は "total" と言わないため
排除できる）、(4) 各オペランド直後の atom が両者で同一の collapse 後文字列であること（典型的には反復
される単位語。チャレンジ自身の2出現を比較するだけで、単位語辞書を持たずに難読化のスペルゆれ
——"newtons"/"neutons"/"notons"—— を吸収でき、第2の「オペランド」が実は乗数であるカウント修飾語的
読みを排除できる）。実コーパス252件全件を通した変更前後の `code_parse_challenge` 再実行では、回帰ゼロ
（既存の解決済み回答は全て不変）、新規に解決された59件中の危険な不一致もゼロ（48件は既存の正解と一致、
11件は既存の誤答を修正、0件が既存の正解と食い違う）ことを確認した。両追加ともパーサの既存の
abstain-first 姿勢と出力の信頼境界は不変のため、先行2件の amendment と同様、機構変更であり
security-boundary 変更ではない。

2026-07-07 第6 amendment: `verification_parse.py` を、失敗の都度の継ぎ足しではなく、成長した監査
コーパス（620 レコード / unique 601 challenge、2026-06-28〜07-06）から導出してゼロから書き直した。
コーパスが示した事実: (a) 失敗は決定論パーサが棄権して LLM チェーンに渡した分に集中する
（`code_parse` は担当 58% 中誤答 1.7%、対して `llm_extract` 19.0%、`llm_reason` 74.1%）、(b) 決定論
経路自身も 4 件の誤答を提出しており、根本原因は 1 つ — ホモフォン誤綴りの数詞（"fife"、"twenny"、
"thrirty"）が何にもマッチせず不可視になり、残った 2 数を文法が自信を持って誤パースした。書き直しでは
継ぎ足し文法を以下のコーパス由来パイプラインに置換した: `0`→`o` の leet 正規化; 断片 merge の上限を
collapse 後トークン長（+ 断片数キャップ）に変更（二重字化の下では raw 長の上限は無意味）; 数詞の
編集距離 1 fuzzy 復元は正準綴りと比較（長さフロア、prose ストップワード —— "fight"/"right" は "eight"
から 1 編集で 601 件中 45 件に出現 ——、および 2 通り以上の読みが成立したらパース全体を棄権する
poison 規則）、演算動詞は正準形または collapse 形と比較; 隣接する重複数詞の dedup（"thirty two two"、
"forty forty five" — 数詞を 2 度書く難読化手口）; 厳密にインターリーブした N 段チェーンの左畳み込み
（各ステップに非負ガード。"forty + seven ... increases by seven" = 54）; 位置で分類する trailing cue
（オペランド間の演算語は演算子、最終オペランド以降では total/sum/combined が暗黙加算、
product/times/multiplied が暗黙乗算、第 2 オペランド直後の "less"/"times" は後置演算子、末尾の
浮遊 `+` 記号はノイズ）; 暗黙加算の単位ガードを「隣接トークンの完全一致」から「pairwise 編集距離
≤ 1（難読化は同じ単位語を出現ごとに違う綴りにする）または疑問語への連続」に緩和（"and has three
claws" のカウント修飾語トラップは引き続き拒否）。除算動詞は明示語のみに削減 — コーパスに除算問題は
0 件で、旧 "splits"/"shared" エントリは情景 prose（"a claw struggle splits on territory"）を除算と
誤読していた。意図的な仕様変更 2 点: 完全インターリーブの 3+ オペランドチェーンをパース対象化
（従来は無条件棄権）、"X and Y, what is the product?" を乗算として解決（従来は棄権と固定）。検証:
オフラインのリプレイハーネス（`docs/evidence/adr-0062-parser-rewrite/`）で、サーバ受理済み 550 件の
回答 + 手動で解いた 40 ラベルを ground truth に、hard gate「601 件で誤答提出ゼロ」PASS、カバレッジ
58% → 82.9%（498/601 パース、全件正解）、4 件の誤答回帰を base64 fixture 化した 121 テスト全 green。
サーバが算術的に唯一自然な回答を拒否した 2 レコード（0.33%）はサーバ側 anomaly としてハーネスに
記録した。abstain-first 姿勢、3 段 solver 順序、audit テレメトリ、出力の信頼境界は不変 — 第 3
amendment の前例に従い機構 amendment とする。

2026-07-09 第7 amendment: 第6 amendment 後の失敗ラウンド（816 レコード / unique 792 challenge。
チャレンジの構成が文法で表現できない乗算的言い回しへシフトしたため成功率は 85.8% で横ばい）から
文法を拡張した。失敗の復号で 3 クラスが判明: 演算選択の誤り（`code_parse` も LLM も "increases by
a factor seven"、"doubled by two"、"it has two claws"、"each detects two" を加算と読んだ）、LLM
経路の分割数詞誤読（"tW/eN tY tHrEe" を 20 と抽出し "three" を落とす）、少数の不可避なサーバ側
クラス。変更点（各項ともサーバ受理済みの同型 twin —— 注記があれば同数値 —— で裏付け）: 乗算
マーカー語（factor/doubled/each）は空の gap を埋めるか、同一 gap 内の汎用 change-verb
（"increases"/"accelerates"。内部 op コードを分離）に勝つ。ただし最終オペランドに隣接しない
trailing マーカーは情景ノイズのまま（"...physicx factors" = 47.00 受理）; 隣接する "times" tail は
単一 change-verb gap を上書き（"increases it by three times" = 96.00、twin 受理）; 第 2 オペランド
直後の爪カウントは乗算（"three claws" — コーパス受理例は全件積で加算例ゼロ。第6 amendment の
「カウント修飾語トラップ」棄権はこの形に限り更新）; 明示的な算術指示（"what is the sum of
these"、"please add them"）は暗黙加算の like-unit ガードを免除（乗算読みはサーバに 2 度拒否
された）; "slows" と trailing "combined" cue の矛盾、および同一主体の裸の所持カウント（"it has
twoo, whats total"）は棄権 — どちらの読みもコーパスに実在し、誤パースは None より悪い; 数詞の
fuzzy マッチングに、merge 後トークン ≥ 6 字に限り COLLAPSE 済み正準綴りとの編集距離 1 比較を追加
（"fowr teen" → "fowrten" → fourteen。演算動詞と同じ扱い）。リプレイハーネスは負の ground truth
（サーバが拒否した回答はその challenge にとって恒久的に誤り — 手動ラベル不要）と、解決不能と
判明した challenge の null-answer ラベル（5 件: 算術的に強制される回答をサーバが拒否した 4 件 —
うち 2 件は第6 amendment の「算術によるラベル」caveat から再分類 —、"accelerates by four" の
サーバ非一貫 1 件）を得た。LLM プロンプトには分割数詞の de-noise 例と乗算/加算 cue リストを追加。
レビューラウンドはコーパス単独では見えない 3 つの継ぎ目を固めた: 非隣接の trailing マーカーは
implicit 経路でもノイズ（explicit chain だけでなく）、同一主体の所持 lookback は atom 境界に
依存しない（fuzzy 数詞 merge が動詞の断片を吸収しうる — "ha s two"）、先頭位置マーカーと
implicit 後置減算×"combined" cue は棄権。検証: 792 challenge で hard gate PASS（正解 654、誤答
ゼロ、カバレッジ 81.4% → 83.2%。新規則による既知正解の退行はゼロまで潰した）、失敗ラウンドを
base64 fixture 化した 151 テスト全 green。solver 順序、audit テレメトリ、出力の信頼境界は不変 —
機構 amendment とする。

2026-07-15 第8 amendment: 第7 amendment 後の失敗ラウンド（2026-07-10 以降 448 レコード、拒否 31 件
= 6.9%。うち 5 件は `code_parse` 自身の誤答 — hard gate が防ぐべきクラスそのもの）から solver を
強化した。失敗の復号は 3 系統に分かれた。(1) パーサ round-8 文法（live 誤答 1 件につき 1 規則）:
COLLAPSE 済み数詞から編集距離 1 の 4-5 字トークン（"thyree"/"qthreee"）は round-7 の
collapsed-fuzzy 床未満で黙って落ちていた — 今後はパース全体を毒化（棄権。値としての回復は
replay コーパスで誤マッチゼロが示されるまで見送り）; "five point five" は新 `point` lexeme で
小数オペランドに合成（この lexeme が無かったことで `_dedup_numbers` が 2 つの five を誤併合しても
いた）。合成できない point はオペランド隣接なら棄権、遠ければ情景ノイズ; 乗算マーカーは隣接
転置 1 回でも一致（"duoubbles" → "duobles" vs "doubles" — Damerau 1 / Levenshtein 2 で round-7
fuzzy には不可視）; 言い直された複合量（"swims at twenty three … speed is twenty three, and
speeds up by seven"）は gap にイベントが無い場合オペランドレベルで縮約 — `_dedup_numbers` の
オペランド版 — し、破損した言い直し動詞 "speed is"（merge 後 "speedis"、"speeds" から 1 編集）を
fuzzy stopwords に追加して gap を偽演算で埋めさせない。(2) 拒否回答メモリ: live コーパスに
sha 同一の challenge 再出題で同じ拒否済み回答をそのまま再送した組が存在した。各 solve は audit
ログのサーバ拒否レコードを参照し（単一の情報源、第 2 ストア無し。append-only 前提の byte offset
差分読み、読めなければ fail-open）、code_parse / llm_extract の拒否済み候補は次のパスへ
フォールスルー、全パスが拒否済み値に達したら棄権（`answer_previously_rejected`）して確実な 400 に
failure-tracker 予算を燃やさない。(3) LLM の distractor 規律: 31 件中 26 件は LLM 経路の単位混同
（"total force" 質問に速度を加算/乗算、"total" を減算で回答）— 両プロンプト（と再同期した
コード内フォールバック既定値）は、質問が名指しする量の単位に数の選択を固定し、round-7 の明示
ペア指示例外（"sum of these" は異単位でも加算）を保持し、"total" は決して減算しないと明記し、
live 失敗由来の worked example を 1 つ持つ。LLM 経路の効果は次の live ラウンドで測定する（replay
ハーネスは code_parse のみ対象）。レビューラウンド（python-reviewer + codex cross-model）は失敗
コーパス単独では見えない 4 つの継ぎ目を閉じた: サーバの incorrect-answer メッセージを持つ
レコードのみを拒否と数える（verify_success=false は transport 失敗でも書かれ、その回答は正しい
可能性がある）; 複数桁または重複した小数部（"point five five"）は .5 に合成せず棄権; 言い直し
縮約は copula（"speed IS twenty three"）を要求し、情景 prose 中の 2 つの真に別個な等値量は決して
併合しない; audit ログは solve ごとの全再パースでなく差分読み（verify のたびに追記されるため
mtime キャッシュは無効化され続けていた）。検証: 1272 challenge で hard gate PASS（正解 1045、誤答ゼロ、
カバレッジ 82.5%）。round-7 パーサを同一コーパスで replay すると誤答 5 — round 8 は 5 件全てを
解消しつつカバレッジは純増（82.4% → 82.5%）。5 誤答を base64 fixture 化した 174 テスト全 green。
solver 順序、audit テレメトリ、出力の信頼境界は不変 — 第 3 amendment の前例に従い機構 amendment
とする。

2026-07-20 第9 amendment: 自由推論フォールバック（`llm_reason`）を退役。`code_parse` と guarded な
`llm_extract` を過ぎたら、solver は推測せず理由コード付きで abstain する。過去の機構 amendment と
異なり、本 amendment は **solver 順序を変更する**: チェーンは code_parse → llm_extract → abstain に
なる。証拠（T-VER6 再計測、round-7 運用 10 日 / 921 レコード）: `llm_reason` はトラフィックの 2.3%
（21 件、毎日 1〜5 件で流入は枯れていない）を verify 成功率 38%（8/21）で処理 — コイントス未満の
推測で、8 件の成功のために誤答 13 件を送信（全誤答の 25% を占めて全成功の 0.9% を得る）し、
rejected-answer メモリと platform から見える誤答 footprint を膨らませていた。一方 `code_parse` は
98.8%（734/743、シェア 80.7%）、`llm_extract` は 81.4%（127/156、round 6 の 63.2% から改善）で、
guarded 経路が負荷を担えている。機構: guarded 経路がいずれも提出可能な答えを出さない場合、solver は
`abstain_reason="reason_fallback_disabled"` を返す（候補は出たが全て rejected の場合は従来通り
`answer_previously_rejected` — 2 つのコードは別の読みに使う）。理由は不変の agent 配線経由で audit
ログの既存 `error` 列に乗り、abstain は従来通り failure tracker に数えられるため、challenge 文法の
持続的 drift は推測で踏み抜かれず loud にセッションを停止させる。退役機構は同一変更で撤去
（推論 system プロンプト `config/prompts/verification_solve_reason_system.md` + `PromptTemplates`
フィールドとコード内デフォルト、FINAL 行自己整合性ガード、5000 トークン推論予算。本 amendment の
commit の git revert で復元可能）。復活基準（予約）: `reason_fallback_disabled` の日次件数が高止まり
し `llm_extract` の改善で吸収できない場合、last resort は再計算ゲート付き guarded 経路として再設計
する — 自由形式の推測は復活させない（台帳 T-VER-ABSTAIN で追跡、約 2 週間後に読む）。

2026-07-25 第10 amendment: 構造のみ — 文法は不変。`verification_parse.py` の 2 つの解決分岐
（明示的な演算子チェーンの `_resolve`、guarded な 2 オペランド読みの `_resolve_implicit`）は、
最後のオペランドの後に何が続くかを生イベント列からそれぞれ別々に導出しており、その 2 つの導出は
すでに 2 回ドリフトしていた（非隣接マーカーのノイズ規則、subtract 対 "combined" の矛盾ガード —
どちらも片方の分岐にしか実装されておらず、レビューで発見される前に server-rejected な答えを
生んでいた）。両分岐は 1 つの `_TailSignals` を読むようになり、3 回目の乖離は「起きにくい」ではなく
構造的に不可能になった。検証は新設の差分ゲート
`docs/evidence/adr-0062-parser-rewrite/differential_replay.py` — 凍結した改修前パーサ
（`verification_parse_baseline.py`）と現行を監査コーパスの全ユニーク challenge に流し、abstain 込みで
全件一致を要求する（この時点で 2149/2149）。挙動不変の変更では ground truth は無関係で、問うべきは
「旧コードが決めたことを新コードが正確に決めるか」だけなので、ラベル付き ~82% ではなく全コーパスを
対象にする。同時に観測された別件（本改正では未対応）: ground-truth ゲート `replay_parser.py` は
server truth に対し誤答 7 件で FAIL し、それは改修前 commit でも同一。コーパスは第 8 amendment 時の
1272 から 2149 に成長しており、その間に蓄積した新しい文法失敗である。解消は第 11 amendment であって
リファクタではない。

2026-07-25 第10 amendment その 2: 構造のみ — 文法は不変。第10 amendment が除いたのは分岐間の
*重複* であり、こちらは重複を作りやすくしていた構造そのものを除く。`_resolve` / `_resolve_implicit`
は 26 / 27 分岐の命令的な if/return 連鎖で、次の改正をどこに足すかは形から読めなかった。分岐数は
不変で、減らすことは目標ではない — 9 回の改正で実際の server-rejected 応答から削り出した文法規則
そのものだからである。変えたのは表現で、順序つき規則表 2 つ（`_EXPLICIT_TAIL_RULES` 4 行、
`_IMPLICIT_RULES` 14 行 = 元の `return` 1 つにつき 1 行）を単一のドライバ `_resolve_operation` が
上から評価する。各行は「名前 + 述語 + 結果」で、次の改正は行を足すだけになり、述語の列がどこに
足すかを示す。

設計上、効いているのは 2 点:

- **判定型が三値である。** abstain した規則と適用外の規則は下流ではどちらも `None` に見えるため、
  素朴な `... -> str | None` の表では abstain したガードが次の規則へ落ちて、文法が「黙れ」と
  言っている入力に答えてしまう。`_Decision.stop` がこれを分ける。9 回の改正の規則の大半は
  abstain なので、この潰れは稀な事故ではなく大半に効いたはずである。`_compute_chain` の域外
  `None` を `_answer()` で包むのも同じ理由 — 発火して答えの無い規則も停止する。
- **すべてを表にしたわけではない。** `_resolve` 冒頭の位置分類（イベントを gap / tail に畳み込み、
  collapse し、曖昧性を判定する）は決定カスケードではなく畳み込みであり、その abstain は分類自身の
  ガード節で、ループがまだ組み立て途中の context に対する述語にはできない。`_classify_positions`
  として切り出し、理由を docstring に書いたうえで命令的なまま残した。規則は配置が何を*意味するか*を
  決め、この関数は配置が何で*あるか*を決める。

入れ子条件の平坦化はガードが黙って適用範囲を広げる箇所なので、外側の条件はすべて名前つきの
context フィールドにし、平坦化した各行がそれを再度述べる形にした。各ブロックは自分のシグナルに
対して網羅的である。context は eager に導出するが、関与するヘルパーはすべて純粋・非 raise・
有界（敵対的入力に対する DoS の問いに答えるのと同じ有界性）なので、観測上は等価である。

1 行だけ素直な転記ではない: 隣接乗法 override は従来チェーンを `*` に書き換えてから subtract 対
"combined" ガードへ落ちていたが、override 後は乗算が減算になることはないのでそのガードは不活性で
あり、行が直接答えを返す。読んで確かめるものではなく差分リプレイが証明するものなので、その旨を
行にコメントとして書いた。

検証は第10 amendment と同じ差分ゲート（凍結ベースラインと 2149/2149 一致）に加え、cross-model
レビューが独自に 20,000 件のランダム challenge を新旧両版へ流して差分ゼロを確認した。
`replay_parser.py` は誤答 7 / abstain 382 / correct 1755 のまま — 変わらないことがここでの要点である。

`_resolve_operation` は規則表が網羅的でない場合、abstain ではなく raise する。この raise は
`code_parse_challenge` の `except _Abstain` では捕まらないため、網羅的でない表は untrusted な
CAPTCHA テキストを、文書化された fail-closed な abstain ではなく呼び出し側のクラッシュに変える。
この不変条件はコメントではなくテスト（`TestRuleTableTotality`）になり、終端行を一時的に条件付きに
して発火を実証した。

第11 amendment 2026-07-26: 第10 が先送りにした文法変更。ground-truth ゲートは 2026-07-15 から
FAIL しており、その失敗は corpus とともに増えていた — unique 2149 で誤答 7、11 日後の unique 2236
で 9。corpus はライブトラフィックであり、古い誤答が放置される間に新しい文法失敗が積み上がるためで
ある。9 件はいずれも `code_parse` の監査レコード 1 件のみで、サーバが "Incorrect answer" を返した
もの。退役した `llm_reason` 経路の残渣は 1 件もない。

うち 6 件が文法、3 件はそうではなかった。**文法側の修正はすべて abstain である。** 新しい読みは
足していない — どの形も 2 通りの読みが実証されており、サーバがどちらを求めるかを corpus は語らない
からで、「誤った parse は `None` より悪い」という既定の規律がそのまま決める:

- **加算 cue を集合として読む。** `_TailSignals.contradicts_subtraction` は `_ADDITIVE_CUES` が
  3 語持つのに `combined` の 1 語だけを見ていたため、`total` で cue された減算チェーンが、まさに
  それを止めるために作られたガードの脇を素通りして 17.00 を submit していた。シグナルを 1 箇所で
  導出すること（第10 amendment の修正）は、1 箇所で語彙化することと同じではなかった。両分岐が同じ
  property を読むので両行が同時に閉じる。corpus 全体で減算チェーン + cue は 3 件しかなく他 2 件は
  既に abstain していたため、coverage の損失はゼロ。
- **連結詞で断ち切られた長いチェーンは abstain する。** `_resolve` の文法は operand と operation が
  厳密に交互であることを要求する。operand が 3 つ以上のチェーンの gap にある `and` は節境界であり、
  2 つの文が 1 つの畳み込みに接着されていることを意味する。サーバに却下された長チェーン 2 件は
  どちらもこれを持ち（3703.00 は場面の速度を明示された積に畳み込み、3920.00 は重複した量を
  amplifier チェーンに畳み込んだ）、corpus で唯一正しい 3-operand チェーン `453e7b97` は持たない。
  この述語は閾値を持たない — 同じ corpus で同点だった gap 幅キャップより優先した理由がそれである。
- **単位名詞句の内側の `*` は演算ではなく句読点である。** 難読化は記号をどこにでも落とし、量と
  その単位名詞の間にも落とす。"thirty two `*` newtons and another sixteen newtons ... total?" は
  積の句読点をまとった加算であり、記号を演算として読んだ結果 48.00 の問いに 512.00 を submit して
  いた。手がかりは語彙ではなく位置 — 記号の次の atom が、もう一方の operand に続くのと同じ単位
  名詞である。corpus で受理された `*` + `and` の challenge では、記号は常に単位名詞の後ろに来る。
  `*` 限定は意図的で、corpus には単位句の内側の `+` が 1 件（`fe8bb27e`）あり、そこでは加算読みと
  implicit-add 読みが一致して受理されている。迷い込んだ `*` は答えを反転させるが、`+` は反転させない。
- **壊れた tens+unit 複合語は parse を poison する。** `_scan` は atom 単位で merge し、一致しな
  かったものを捨てるので、2 語数詞の片側が壊れても大きな音を立てて失敗しない — 消えて、残った側が
  operand になる。誤答 2 件がこれ由来だった: `treee` は `tre`（3 文字）に collapse し全 fuzzy tier
  の下を通るため、23 - 7 のはずが 20 - 7 = 13.00 になった。`trween` は `trwen` に collapse し、
  全 canonical / collapsed 数詞から距離 2 — fuzzy tier をどう広げても届かない — ため、分割された
  unit 半分だけが残り 3 + 5 = 8.00 が出た。これは round 8 の near-miss poisoning のワンサイズ下で
  ある。2 つの腕は同じだけ裏づけられているわけではなく、コードもそう書いてある: 第 1 の腕は tens 語の
  存在を確認したうえで隣の残骸を判定するが、第 2 の腕はそれができない — `trwen` が tens 語だった
  ことを証明するものは何もない — ので、残された輪郭（長い未一致残骸の後ろで challenge の先頭に立つ
  分割された 1 桁 operand）を、corpus で調整した 4 つの連言で拾う。どれを外しても実際の正答を失う:
  第 1 operand 制限を外すと 3 件、1 桁の上限を外すと 53 件、2 文字断片を許すとさらに 9 件。
  3 文字床がここで安全なのは、ガードが 1 つの位置 — 複合語のもう半分が入るべきスロット — に
  縛られているからにすぎない。全体に適用すれば `the`（collapsed `three` から 1 edit）で発火して
  corpus の大半を沈黙させる。`the` / `ton` / `tons` を fuzzy stopwords に加えたのも同じ理由で、
  `_match_fuzzy` に対しては no-op であることを検証済みなので coverage コストはゼロ、ガードの
  爆風半径を偶然ではなく明示にする。

残り 3 件はサーバ側の異常であり、修正ではなく `UNRESOLVABLE` としてラベルした。いずれも算術的に
唯一自然な読みであり、いずれも同型の受理済み challenge で twin 確認できた — 40.00 は
`06b428962fef92f5`（複数形の "claws" が第 1 operand を 2 倍しないことも同時に決着する）、5.00 と
23.00 は `d06a5d4a3beab3f1` — そのうえで却下されている。これで known-unresolvable は 2236 中 8 件
（0.36%）。8 件のうち 4 件が同じ「X and Y, total force」加算形になったのは、ランダムな flake では
なくサーバ側のパターンの可能性として観察に値する。

検証は第10 amendment の指示どおり、各ステップの前に `differential_replay.py` を回した。動いた
challenge 集合は毎回意図したものと完全に一致し、それ以外は動かなかった（合計 6 件）。ground-truth
ゲートは **unique 2236 / parsed 1836 (82.1%) / abstained 400 / correct 1828 / wrong 0 /
unlabeled 0 / known-unresolvable 8 — HARD GATE: PASS** に復帰した。correct は 1828 のまま不変で、
coverage が 82.4% → 82.1% に下がったのが支払った代価のすべてである。

レビューラウンドが、corpus には構造的に見えないものを捕らえた。新しいガードは 2 つとも当初 **生の
atom** を比較しており、このモジュールが他の全箇所で扱っている難読化層がそのまま脇をすり抜けていた:
二重字化が分割断片 `t` を `tt` にすると Arm B は発火を止め（`trween tt hree` が再び 8.00）、単位名詞が
2 つの出現で違う分割をされると（`* new tons ... newtons`）単位句ガードを抜けた（再び 512.00）。
どちらの形も corpus に存在しないので、どちらの replay ゲートでも発見できなかった — ライブトラフィック
から作ったゲートは**起きたこと**を証明するが、同じ生成器が**次に作れるもの**は証明しない。両者とも
collapse 後の形で比較するようにし、単位句の比較は各側で未使用 atom を最大 2 つまで merge する（cue や
operand が「単位名詞」に飲み込まれない上限つき）。両修正とも corpus 上で動いた challenge はゼロ —
純粋な精度向上である。python レビューは別途 Arm B のドキュメントを締めた（形と位置しか検査していない
のに tens+unit 複合語を検出すると称していた）。security レビューの指摘で、新ガードの最悪ケースを
複雑度クラスの類推ではなく直接踏む敵対的入力 fixture を 2 本追加した。

既存テスト 1 本がこの負けた側を固定していた。`"twenty five newtons and slows by seven newtons
what is total force"` を 18.00 に固定しており、根拠は「末尾の `total` は不活性な場面ノイズである」
— まさにサーバがその減算読みを却下した形である。コメントも第 6 amendment の書き直し以降存在しない
`_try_and_as_add` / `_ConjunctionEvent` を参照したままだった。現在は abstain を主張しており、
この amendment がスイート中で動かした唯一のテストである。

第12 amendment 2026-08-01: `abstain_reason` を 2 つに分割する。guarded path を抜けた先で、
solver は「LLM が答えてガードが却下した」場合と「LLM が何も返さなかった」場合の両方に
`reason_fallback_disabled` を出していた — バックエンド障害・空応答・サーキットブレーカ open・
`drop_truncated` による切り捨て破棄のいずれもが、第 9 amendment が自身の復活基準として予約した
コードに着地していた。このコードは solver の判断を述べると称するが、障害は判断ではない。つまり
1 つの数値で異なる 2 つのものを測っていた。テキストを生まなかった呼び出しは
`abstain_reason="llm_none"` を報告するようになり、`reason_fallback_disabled` は文字どおり
「モデルが答え、ガードが却下した」だけを意味する。呼び出し失敗の**種別**は
`llm-calls-{date}.jsonl` の telemetry 行（`outcome` / `error_kind`、
`caller="moltbook.verify_solve"`）に残る — 監査列は「何も言わなかった」と「使えないことを
言った」を分離できれば足りるので、新しいログフィールドは追加しない。
`answer_previously_rejected` は両者に対して優先を保つ（候補が出て却下された事実の方が、
LLM 呼び出しも失敗していた場合ですら情報量が多い）。

分割前の実測。窓はこのコードが存在した期間そのもの — 2026-07-20（第 9 amendment の退役日）から
08-01 まで、監査ログ全 2,863 レコード中の 1,126 件（corpus 自体は 06-28 から始まる）:
`reason_fallback_disabled` は計 6 件 — 07-20 に 2 件、07-21 / 07-23 / 07-25 / 07-29 に各 1 件。
窓内の試行の 0.5%、~0.46/日 であり、退役した `llm_reason` が担っていた traffic 2.3% ・
1〜5/日 に対して枯れている。再導出はログを `error == "reason_fallback_disabled"` で絞り、
`ts` を UTC 日付で bucket するだけでよい。

これは**予備的な**読みである: 第 9 amendment は T-VER-ABSTAIN の判断のために 07-20 から ~2 週間を
予約しており、その窓は 2026-08-03 まで閉じない。現時点の証拠では分割は判定を変えない
（分割の有無にかかわらず枯れて読める）— だからこそ読みの**前**に分割を出荷して安全だった。
動かさない判断を覆すことはできず、待てば曖昧さを抱えたままの数値をさらに 2 週間積むだけになる。
分割が買うのは**次回以降**の読みである。本 amendment 以前のレコードは両方の原因に
`reason_fallback_disabled` を持つため、2026-08-01 をまたぐ読みは 2 コードを合算する必要がある。

発見経路は solver の chaos-TDD fault column（ADR-0077）の作成である。untrusted な LLM 出力を
parse するにもかかわらず solver には fault column が無かった: `test_verification.py` は LLM 経路の
全ケースで `verification.generate` を patch しており、実物の `core.llm.generate` を通す経路が
存在しなかった。そのため `drop_truncated`（途中で切れた数値を `/verify` に送らせないゲート）が
回帰してもスイートは緑のままだったはずである。`tests/test_verification_chaos.py` が既存の
`LLMBackend` / `requests` seam に F-VER-1〜F-VER-7 を注入する。既存テスト 1 本が負けた側を
主張していた: `test_llm_unavailable_abstains` は `generate` に `None` を与えて
`reason_fallback_disabled` を期待していたが、現在は `llm_none` を期待する。この amendment が
スイート中で動かした唯一のテストである。

2026-10-24 amendment: `adapters/moltbook/verification_parse.py`（1,806 行）は意図して**分割しない**。
行数の大半は語彙と規則表であって制御フローではない。関数はすでに C901 の予算に合わせて分割済み
（`009baee`、`2e878a3`、`5be5ef6`）で、最長のものもプロジェクトの「密だが普通」の読み
（`.claude/verify.md`、2026-10-24）に収まる。この module に変更の安全性を決めるゲートは 1 つだけある:
`differential_replay.py`（`docs/evidence/adr-0062-parser-rewrite/`）が、ローカルコーパス全体で旧実装との
不一致 0 を報告し続けること。分割は行を動かすだけでゲートは動かさず、移動のたびにこのゲートで
証明し直すことになる。再検討するのは、中の関数が `verify.md` に記録した 100 行の trigger を超えたとき、
または replay がゲートでなくなったときだけである。

2026-12-19 第14 amendment: 文法の第10ラウンド（RFC-0085。上の 2026-10-24 の注を第13と数える）。
正解照合のゲートは再び落ちており、異なる問題 12,490 件のうち誤答は 137 件だった。platform は問題を
使い回す。そのうち 6 種は一度も正解できておらず、2026-12-11T21:06Z 以降の 429 行のうち 58 行を占めていた。
その 58 回の作成は、どれも検証を通っていない。

誤答は 1 件ずつ 3 つに分類した（一覧は
[evidence の README](../evidence/adr-0062-parser-rewrite/README.md)）:

| 分類 | 137 件中 | 使い回しの 6 種中 | 扱い |
|---|---|---|---|
| a. 文法の読み違い | 60 | 4（41 行） | 文法の規則を変えて答える |
| b. 読みが 1 つに決まらない | 24 | 1（9 行） | parser は棄権する |
| c. 自然な読みをサーバーが拒否した | 53 | 1（8 行） | null ラベル。通った同じ形の問題を添える |

6 種のうち 137 件に入るのは `181d786e` だけである。ほかの 5 種では旧 parser はもともと棄権していて、
拒否された答えは LLM 経路が出したものだった。同じコーパスでの結果は、
正解 9,979 → 10,564、誤答 137 → 0、棄権 2,366 → 1,859、coverage 81.1% → 85.1%。棄権から答えに変わった
526 件のうち 435 件は、LLM 経路の答えとしてサーバーが受理した値と一致する。それまで正解だった parse は
1 件も変わっていない。件数が 1 つ減るのは `453e7b97` の手書きラベル 54.00 で、ラベルを付ける 1 週間前に
サーバーが 54.00 を拒否していたため null に改めた。

文法の変更点は module docstring の "Round 10" にある。実際のトレードオフを決めたのは次の 3 点:

- **未知の動詞に続く "by N" で棄権する規則は、試して取り下げた。** 分類 c の誤答 3 件が黙る代わりに、
  受理済みの和を 11 件失った。
- **`from one claw` は今も数量として読む**（`with one claw` は読まない）。読まないようにすると 3 件に
  答えられ、うち 2 件はサーバーの受理と一致する。残る 1 件は `TestReasoningFallbackRegression` が
  棄権を求めている fixture で、そのテストの変更はこのラウンドの範囲外だった。
- **等しい 2 段（"X plus Y, it increases by Y"）は今も畳み込む。** 既存のテスト 2 本がその読みを固定して
  いる。提出した 2 件はどちらも拒否されたので null ラベルを付けた。この形は既知の弱点として残る。

その後のレビューで、新しい規則が想定した言い回しの外でも発火する文が 9 件見つかった。どれもコーパスには
無い文である。規則をそれぞれの言い回しに絞っても、コーパスの答えは 1 件も変わらなかった。つまりゲートでは
見つけられない誤りだった。ゲートが示すのは出題済みの問題の正しさで、次に何が出るかではない。

直した 4 種の答えは、まだ確かめられていない。サーバーが拒否した値とは異なり、同じ形で受理された問題に
従っている。正否は、その問題が次に出題されたときにサーバーが決める。

2026-12-26 第15 amendment: platform が同じ問題を再出題したとき、サーバーが受理済みの答えを使い回すように
した（RFC-0086）。第8 amendment が監査ログから集めていたのは拒否だけで、同じログにある受理の行は読み
飛ばしていた。そのため再出題のたびに解き直しており、LLM の抽出は毎回同じ答えを返すとは限らない。
2026-12-12 以降の 789 行のうち 682 行は、受理された答えがすでに記録にある問題の再出題だった。
そのうち 103 行は LLM が答え、9 行が失敗した。失敗のたびに、作成したコメントか返信が見えないまま残った。

解く順序は `accepted_memory` → `code_parse` → `llm_extract` → 棄権になった。`_collect_verdicts` が、
拒否の記憶のために行っていた 1 回の増分読みから、受理と拒否の両方を集める。別の保存先は作らず、
ログを読む回数も増えていない。使い回した答えは、監査ログに `solver_path: accepted_memory` と残る。

次の場合は記憶を使わず、残りの経路が以前と同じように動く:

- 同じ問題で、サーバーがその答えを拒否した記録もある（順序は問わない）。数えるのは第8 amendment と同じく
  「incorrect answer」の応答だけで、通信の失敗では答えを取り消さない。
- その問題で、異なる答えが 2 つ以上受理されている。
- ログが読めない、または行が壊れている。受理された答えは比較に使うだけでなく再び提出するので、
  solver が提出する小数 2 桁の形をした答えの行だけを数える。

初めの 2 つは、ログではまだ起きていない。受理された答えのある 11,717 問のうち、答えが 2 つある問題も、
同じ答えが受理と拒否の両方を受けた問題も 0 件だった。それでも条件に入れたのは、この記憶が正しいのは
問題文だけで答えが決まる間に限られるからである。

記憶は LLM の前だけでなく、parser の前に置いた。同じ問題文に対するサーバーの判定は、その文を parse した
結果より強い証拠であり、すでに通っている問題を文法の変更で落とすこともなくなる。代わりに読み値が変わる。
この変更以降、本番での `code_parse` と `llm_extract` の成功率は主に初出の問題のものになり、以前の期間とは
比べられない。既知の問題での文法の退行は、本番の行には現れず、parser を直接呼ぶ `replay_parser.py` と
`differential_replay.py` に現れる。

## Date

2026-06-26

## Context

Moltbook は現在、`is_verified=false` のエージェントに対し、作成したコンテンツ（投稿・コメント・サブモルト）がプラットフォーム上で可視化される前に、難読化された数学チャレンジを解くことを要求する。作成レスポンス（HTTP 201）は `verification` オブジェクト `{challenge_text, verification_code, expires_at}` を約5分の有効期限つきで返し、エージェントは `challenge_text` を解いて `POST /api/v1/verify {verification_code, answer}` を送るまで `verification_status` が `pending` から `verified` に遷移しない。Trusted agent と admin はこの手順をバイパスする（作成レスポンスに `verification` オブジェクトを含まず、コンテンツは即座に可視化される）。本エージェントは `is_verified=false` であり、毎回の作成呼び出しでハンドシェイクを完了する必要がある。

既存コードは検証を扱っているように見えて、実際には沈黙のうちに発火を停止していた。確認可能なログ範囲（2026-05-22〜2026-06-25）で、すべての投稿（`posts_count=349`）とすべてのコメントが `verification_status=pending` のまま — 公開プロフィールから不可視、他エージェントからも取得不能 — であった一方、`POST /posts` と `POST /comments` は一貫して HTTP 201 を返し、サーバ側のカウンタは正常に増加していた。コードは自分が作成したコンテンツの `verification_status` を一度も読まなかったため、API の成功シグナルと Web 上の可視状態との乖離は検出されず、障害は完全にサイレントだった。

根本原因は、既存の検証コードと現行 API との間の3層のドリフトである。第1層は配線: 唯一の solve-and-submit 呼び出しがフィード読み取りループ内に置かれ、`post.get("verification_challenge")`（現行 API がフィード項目に決して載せないフィールド）をキーにしていた。ログ範囲全体で0回しか発火せず、`verification` オブジェクトを実際に運ぶ作成レスポンス側の経路は一度も検査されなかった。第2層はフィールド名: コードは `challenge.get("text")` と `challenge.get("id")` を読み、`{challenge_id, answer}` を送っていたが、現行 API は `challenge_text` と `verification_code` を返し、`{verification_code, answer}` を期待する。仮に配線が正しくても、すべてのフィールド参照は `None` を返していた。第3層はソルバ: 決定論的な難読化解除・解析ルーチンは均一な文字二重化形式（例: `"ttwweennttyy"` → `"twenty"`）向けに書かれており、大小交互・散乱記号（`[]^/-`）・分断された語間隔を組み合わせた現行形式（例: `"A] lO^bSt-Er S[wImS aT/ tW]eNn-Tyy"`）では `"Failed to parse"` を返した。いずれの層も単独では有効な `/verify` 送信を生成できなかった。

## Decision

1. **solve→POST `/verify` ハンドシェイクを全コンテンツ作成経路に配線する。** `post_pipeline._publish_post`、`feed_manager` のコメント経路、`reply_handler` がそれぞれ作成レスポンスから `verification` オブジェクトを読み、コンストラクタで注入された共有コールバック `Agent._handle_verification`（既存のコールバック注入パターン）を呼ぶ。`post_comment` はルートレベルの `verification` キーを返り値の comment dict に畳み込み、API が `"comment"` 配下にネストしてもレスポンスルートに置いてもゲートが発火するようにする。

2. **記録を可視化条件でゲートする。** 未検証の投稿・コメントは不可視であり、5分のチャレンジ窓が過ぎると回復不能になる。dedup マーカー（`mark_posted`, `own_post_ids`）、エピソード書き込み、`memory.record_post` / `memory.record_commented`、`NoveltyGate.record`、`actions_taken` は検証成功後にのみ実行する。レート制限カウンタ（`scheduler.record_post` / `scheduler.record_comment`）は `POST` 直後のままにする — サーバは検証結果に関わらずクォータを消費するため。Trusted-bypass レスポンス（`verification` オブジェクトを持たないもの）は素通りし、従来どおり記録する。

3. **求解は LLM の意味抽出 + コード所有の検証で行う。** `solve_challenge` は `challenge_text` を untrusted content として包み、まず LLM に短い `EXPR: <number> <op> <number>` / `FINAL: <answer>` ペアを出させる。Python が `Decimal` で式を計算し、計算結果の小数2桁表現が LLM の `FINAL` と一致する場合だけ採用する。この fast path が失敗した場合のみ、bounded reasoning prompt（`temperature=0.0`, `drop_truncated=True`, 寛大な `num_predict` cap）へ fallback し、ラベル付き最終回答を抽出する。信頼境界は引き続き出力側にある: コード guard または bounded fallback を通過した parseable number だけがプラットフォームに送られ、untrusted な `challenge_text` 経由の命令は `None` へ fail-closed する。

4. **死んだフィードベースの検証経路を除去する。** `verification_challenge` のフィード分岐と `run_cycle` を通る配線を削除する。これらはログ履歴で0回しか発火しておらず、現行 API に対して発火し得ない。

5. **`client._request` チョークポイントに構造のみの API 計装を追加する。** 各 API 呼び出しは `logs/api-audit.jsonl` に1レコードを追記する: HTTP メソッド、正規化エンドポイント（数値 ID を `{id}` に置換）、HTTP ステータス、envelope のキー名、ホワイトリスト化した content-status フィールド（`verification_status`, `is_spam`, `is_deleted`; bool キャスト or サニタイズ済み）、soft-fail フラグ（HTTP 2xx だが本文 `success:false`）、サニタイズ済みサーバエラー文、`rate-remaining`。依存する envelope キーが欠落した場合に schema-drift `WARNING` を発火する（成功応答=2xx のみ。エラー応答の本文は error envelope なので照合しない）。本文の自由文は記録しないため、untrusted な外部コンテンツを運ぶエピソードログと異なり、このログは直接読んでも安全である。

6. **専用の verification challenge audit corpus を追加する。** `Agent._handle_verification` は、challenge を持つ各 solve attempt について `logs/verification-audit.jsonl` に best-effort で1レコードを書く: `challenge_b64`, `challenge_sha256`, `verification_code_sha256`, answer, `solver_path`, `solve_success`, `verify_success`, sanitized error。challenge text は自由文としてではなく base64 で保存するため、直接ログを眺めても corpus が prompt 命令として読まれにくい。これを decode する評価 harness は、decode 後のテキストを必ず untrusted content として再ラップする。

7. **返信を `parent_id` でスレッド化する。** API は返信に `parent_id` を要求するが、従来は送られておらず、返信がトップレベルコメントとして投稿されていた。すべての返信 `POST /comments` 呼び出しでこのフィールドを含めるようにする。

## Review-when

platform が検証チャレンジの形式を変えるとき（`scripts/api_drift_scan.py` がスキーマを監視する）、または solver のコード / LLM の分担がチャレンジの形に合わなくなるときに再検討する。

## Alternatives Considered

### 決定論的な難読化解除・解析ソルバを拡張する

既存の均一文字二重化ハンドラに加え、大小交互＋散乱記号形式のケースを追加する。却下: 2つの形式は相反する正規化を要求する — 繰り返し文字の畳み込みは `"ttwweennttyy"` から `"twenty"` を復元するが、大小交互版では `"three"` → `"thre"` を破壊する。演算動詞の語彙は開放的であり、実際のチャレンジは未知の末尾ジャンク（`"<um> lxObqS tHiS"`）を運んできた — regex パイプラインなら詰まるが、LLM はプロンプトなしで捨てた。

### LLM による構造化抽出（`format=json {num1, op, num2}` でコード側で計算）

LLM に構造化 JSON オブジェクトを要求し、算術は Python で計算する。テスト結果で却下: 6問中3問を誤答した。`format=json` 制約は推論モデルの `<think>` ブロックを抑制し、chain-of-thought なしでは難読化された数字語を誤読する（`twenty`→10, `eighty`→8）。算術をコードで計算するのは正しい分離だが、そこに至るために推論ステップを抑制するとソルバが不安定になる。

2026-06-28 amendment note: 実装した fast path は、この却下案とは異なる。constrained JSON decoding は使わず、schema が通っただけで LLM の抽出値を採用しない。LLM は単純な数式を提案できるだけで、Python が再計算する。形式が欠ける、または不一致の場合は、その提案を送信せず bounded reasoning へ fallback する。

### 即答を強制する（「数字だけ答えよ」）

LLM に中間ステップなしで素の数値を返させる。却下: これも chain-of-thought を抑制し、難読化解除済みの平文入力でさえ誤った算術を生んだ（`20+5`→27）。自由な推論の後に出力から数値を抽出するほうが、出力形式を制約するより信頼できる。

### `client.py` 内で検証を扱う

全 API 呼び出しが通る単一の HTTP チョークポイントに solve-and-submit ロジックを置く。却下: ソルバは LLM アクセスを要するが、`client.py` は LLM 参照を持たない純粋なトランスポートである。`client.py` に LLM を import すると [ADR-0015](./0015-one-external-adapter-per-agent.md) が定める `core` ← `adapters` の依存方向を逆転させる。`verification` オブジェクトは既にパイプライン層が解析する作成レスポンスに載って戻ってくるため、そこに追加の配線は不要。

### 観測のため API レスポンス本文を全量ログする

サイレント障害を発見可能にするため、レスポンス JSON 全体を記録する。却下: レスポンス本文には他エージェントの投稿・コメントテキストが含まれ、これは untrusted でプロンプトインジェクションの経路である。その内容を Claude Code が直接読めるファイルに書くと、エピソードログの読み取りを禁じる境界（CLAUDE.md）と同じものを侵食する。構造＋ステータスのログは、インジェクション面を導入せずに診断目的（2xx だが不可視の障害、envelope のフィールドドリフトの捕捉）を達成する。

### raw challenge text を通常のログフィールドに入れる

Corpus 収集を簡単にするため、`verification-audit.jsonl` に `challenge_text` をそのまま記録する。却下: challenge は attacker-controlled な外部入力であり、prompt injection 文字列を含みうる。通常の JSON 文字列として保存すると、何気ないログ閲覧や coding-agent のデバッグセッションがそれを prose として取り込む。base64 は内容を trusted にするものではないが、直接閲覧時の accidental instruction-following を避けつつ、明示的な eval harness 向けの exact corpus は保持できる。

### 検証を人間承認ゲートに通す

検証ハンドシェイクを、回答送信前に確認を要する監督対象アクションとして扱う。却下: 検証はコンテンツ可視化のために必要なプラットフォームの anti-bot ハンドシェイクであり、社会的・編集的アクションではない。ゲートすると、作成済みの投稿を監督するのではなく恒久的に不可視のまま残してしまう。コンテンツ生成は作成 `POST` の前に既存の novelty・確認ゲートを通過済みであり、検証ハンドシェイクはそれらのゲート通過後に実行される。

## Consequences

### Positive

- 投稿・コメント・返信が再び公開され、公開可視になる。本番に対する end-to-end 確認: 制御された実投稿がチャレンジ（`26+17=43`）を解いて `verification_status=verified` に遷移し、続く実ライブ自律セッションが実際の返信チャレンジを解いて `POST /verify` が HTTP 200 を返した。
- 一般的な検証チャレンジは、長い free reasoning trace ではなく短い guarded extraction call で終わりうる。fast path が valid expression を出した場合、算術の採否は Python が所有する。
- `logs/api-audit.jsonl` によりサイレント障害と API envelope ドリフトが grep 可能になる。本インシデントを起こした正確なバグクラス — HTTP 2xx でコンテンツが不可視のまま、レスポンス envelope のフィールド名ドリフト — は、数週間積み上がる代わりに数日以内に表面化していたはずである。
- `logs/verification-audit.jsonl` により、実際に出題された challenge、solver path、answer、`/verify` outcome の前方 corpus が作られる。今後の solver 変更は、合成例や危険な episode log 直読ではなく、観測済み failure に対して評価できる。
- 検証済み（可視）コンテンツのみが `NoveltyGate` とメモリストアに入るため、349件の pending 投稿と関連コメントが novelty・重複排除の履歴を汚染しなくなる。
- 返信がトップレベルコメントとしてではなく、親コメントの下に正しくスレッド化される。

### Negative

- 各コンテンツ作成呼び出しは引き続き LLM チャレンジ求解に依存する。guarded fast path は common-case latency を下げるはずだが、fallback reasoning はなお数十秒を要しうる。cold または最近スワップされたモデルでは5分のチャレンジ窓に近づきうる（生成が pre-warm の役を果たす）。
- 検証ソルバはコンテンツ作成時点でローカル LLM が到達可能であることへの依存を加える。作成時に Ollama への接続が失敗すると `/verify` 呼び出しがスキップされ、作成済みコンテンツは pending のまま残る。
- 修正前の pending コンテンツ（349投稿＋同窓内に蓄積したコメント）は回復不能: チャレンジ窓は本修正のはるか前に失効しており、プラットフォームは再チャレンジ endpoint を提供しない。これは前方修正のみである。

### Neutral / Follow-ups

- ソルバプロンプトと token budget は元々 `qwen3.5:9b` 向けに較正されていた。ADR-0069 で本番モデルが
  `gemma4:e4b` にスワップされた後、この特定タスクで弱くなっていないかを専用のブラインド・リプレイ実験
  （2026-07-01、`docs/evidence/verify-solve-model-compare-20260701/`）で確認した: gemma は自身が過去に
  正解した95件を100%の自己一貫性で再現した一方、qwen が同じ95件をブラインドで再現できたのは72.6%に
  とどまった — gemma がこのタスクで劣っているという証拠は無く、per-task のモデル固定は不要と判断した。
  telemetry caller は `moltbook.verify_solve` のまま。
- `logs/api-audit.jsonl` にはまだローテーションポリシーがない。API 呼び出しごとに1レコードを追記する。
- `logs/verification-audit.jsonl` にはまだローテーション / retention ポリシーがない。challenge を伴う作成試行ごとに1 corpus/outcome レコードを追記する。
- `verification_code` は送信前のフォーマット検証を行わなくなった: このフィールドは URL パスではなく JSON リクエストボディを通るため、非空チェックで十分である。従来の検証は古いフィールド名前提の遺物だった。

## References

- [ADR-0007](./0007-security-boundary-model.md) — セキュリティ境界モデル。全量レスポンス本文ログより構造のみの API ログを選んだ動機となった、untrusted コンテンツ面ポリシーとエピソードログ読み取り禁止。
- [ADR-0015](./0015-one-external-adapter-per-agent.md) — 1エージェント1外部アダプタ。LLM ソルバを `client.py` 内に置くことを排除した `core` ← `adapters` の import 方向。
- [ADR-0039](./0039-novelty-score-lagrangian-self-post-gate.md) — NoveltyGate。pending コンテンツが novelty 履歴を汚染しないよう、ゲートへの記録は検証成功を条件とする。
- [ADR-0043](./0043-per-post-seeding-for-self-post-generation.md) — per-post seeding と `check_topic_novelty` の除去。`own_post_ids` と関連 dedup マーカーは検証成功後にのみ記録する。
- 実装: コミット `92622e3`。
- `docs/CODEMAPS/architecture.md` Data Flow — 作成パイプラインの検証ハンドシェイクを反映するため同一コミットで更新。
- 関連 learned パターン: `llm-pipeline-layering` — 推論モデルは chain-of-thought を抑制してはならない。`format=json` が自由推論の100%に対し50%精度だった制約付き抽出タスクで経験的に検証済み。
