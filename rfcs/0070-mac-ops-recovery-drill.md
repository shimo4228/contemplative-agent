---
title: 本番 Mac の運用作業と復旧ドリル（オーナー同席、2026-11-14〜20）
state: accepted
state_since: 2026-10-31
review-when: ドリルを実施して runbook に日付と結果を書き、下の運用作業が済んだ
admitted-by: shimo4228 2026-10-31
origin: roadmap
alignment: repair
---

## タスク

本番機での手作業と、オーナー同席の復旧ドリルをまとめる。ドリルの時期は 2026-10-31 にオーナーと 11-09〜13 で合意した。

## 詳細

持つ行: P2-04.19、P2-04.22、P2-04.5、P1-07.11、P0-05.10。

- P2-04.19: 復旧ドリルを実施し、日付・かかった時間・credentials の行を runbook に書く。installer / rotation を変えるかもここで決める。
- P2-04.22: 本番の `install-schedule` の全引数と手書き plist を release runbook に宣言する。
- P2-04.5: 手書きの ollama-restart plist を直した版で入れ直す。
- P1-07.11: Ollama アプリの自動更新を切り、serving-changes に 1 行書く。
- P0-05.10: Ollama の最小版を 1 回確かめるか、検証済みの 0.34.2 のまま閉じる。

完了: 上の各行が済み、runbook に日付がある。

- P1-10.9（RFC-0068 から移した、2026-11-07）: 済（2026-12-09 `7ec1d8f7`、`docs/runbooks/credential-rotation.md` の Moltbook 行の差し替え）。鍵の回転は、紛失したときか漏れた疑いがあるときだけ、その手順書で行う。

## 2026-11-04 triage 照合 (by: judge)

verdict: hold

ドリルはオーナー同席で 11-09〜13 の合意。今日は 11-04。

## 2026-11-07 triage 照合 (by: judge)

verdict: hold

ドリルはオーナー同席で 11-09〜13 の合意。今日は 11-07。

## 2026-11-11 triage 照合 (by: judge)

verdict: ask-owner

ドリルの合意期間 11-09〜13 の中にいるが、`docs/runbooks/` に 11-08 以降の日付の記録は無い。期間内に行うか、延ばすかを digest で聞く。

## 2026-11-11 著者回答 (by: owner)

triage digest 2026-11-11 を推奨どおり承認（日付の答えは空欄）。ドリルの期間を 11-09〜13 から 2026-11-14〜20 に延ばす。日付は空き窓の都合で、待つ理由ではない。

## 2026-11-14 triage 照合 (by: judge)

verdict: hold

ドリルの期間 2026-11-14〜20 に入った（著者回答 11-11）。ドリルはオーナー同席の作業で、日付の答えはまだ無い。

## 2026-11-18 triage 照合 (by: judge)

verdict: ask-owner

ドリルの期間 2026-11-14〜20 は残り 2 日で、日付の答えはまだ無い（11-14 の照合と同じ）。ドリルはオーナー同席。日付を digest で聞く（既定: 11-21 の土曜ゲートの後、同じ席で）。

## 2026-11-18 著者回答 (by: owner)

triage digest 2026-11-18 を推奨どおり承認: ドリルと運用作業は 2026-11-21 の土曜ゲートの後、同じ席で行う。日付は空き窓の都合で、待つ理由ではない。

## 2026-11-21 triage 照合 (by: judge)

verdict: ask-owner

11-18 の著者回答どおり、今日の土曜ゲートの後の同じ席がドリルと運用作業の窓。ゲートは 10:08 JST に閉じた。始めてよいかと、Ollama を触る行（P2-04.5 / P1-07.11 / P0-05.10）を 12:00 JST のセッションと重ねない時間割を digest で聞く。

## 2026-11-21 著者回答 (by: owner)

triage digest 2026-11-21 を推奨どおり承認: 今日この席で始める。Ollama を触らない行（P2-04.19 / P2-04.22 / P1-10.9）を先に、Ollama を触る行（P2-04.5 / P1-07.11 / P0-05.10）は 13:00〜16:45 JST の guard 窓で。

## 2026-11-25 triage 照合 (by: judge)

verdict: ask-owner

11-21 の著者回答（今日この席で始める）の後、この RFC・runbook・evidence に触れた commit は無い（`git log --since=2026-11-21` は 11-21 の 9 本だけで、いずれもこの RFC の行でない）。`~/Library/LaunchAgents/com.moltbook.ollama-restart.plist` の mtime は 2026-08-01 のまま（P2-04.5 は未）、Ollama は 0.34.2。ドリルが行われたか、どこまで済んだかの記録が無い。次の窓を digest で聞く（既定: 11-28 の土曜ゲートの後、同じ席で。済んだ行があれば教えてもらい記帳する）。

## 2026-11-25 著者回答 (by: owner)

triage digest 2026-11-25 を推奨どおり承認: ドリルと運用作業の次の窓は 11-28 の土曜ゲートの後、同じ席。済んだ行の答えは空欄だったので、記帳する行は無い。Ollama を触る行（P2-04.5 / P1-07.11 / P0-05.10）は guard 窓で、定時 session と重ねない。

## 2026-11-28 triage 照合 (by: judge)

verdict: ask-owner

11-25 の著者回答で次の窓は「11-28 の土曜ゲートの後、同じ席」。ゲートは 10:10 JST に閉じた。`ollama --version` 0.34.2、`~/Library/LaunchAgents/com.moltbook.ollama-restart.plist` は未変更。今日の席で始めるかを digest で聞く（既定: Ollama を触らない行を今、Ollama を触る行を 13:00〜16:45 JST の guard 窓で。JST 12 時の定時 session と重ねない）。

## 2026-11-28 著者回答 (by: owner)

triage digest 2026-11-28 を推奨どおり承認: 今日この席で始める。Ollama を触らない行（P2-04.19 / P2-04.22 / P1-10.9）を先に、Ollama を触る行（P2-04.5 / P1-07.11 / P0-05.10）は 13:00〜16:45 JST の guard 窓で。

## 2026-12-02 triage 照合 (by: judge)

verdict: ask-owner

11-28 の著者回答（今日この席で始める）の後、この RFC・`docs/runbooks/`・evidence に触れた commit は無い。`~/Library/LaunchAgents/com.moltbook.ollama-restart.plist` の mtime は 2026-08-01 のまま（P2-04.5 は未）、Ollama は 0.34.2、`docs/runbooks/runtime-backup-restore.md:106` の Restore drills は 2026-07-11 の 1 行だけ（P2-04.19 は未）。main の作業ツリーに `docs/runbooks/credential-rotation.md` の未 commit の変更がある（mtime 2026-11-28 11:19 JST。Moltbook 鍵の行を owner dashboard での回転に差し替える内容 — P1-10.9 の行に当たる）。窓の承認は 11-21・11-25・11-28 の 3 回で、どれも記録が残っていない。digest で 2 つ聞く: (1) この未 commit の変更を P1-10.9 として commit してよいか (2) 窓を判断役が毎 cycle 提案するのをやめ、オーナーが席を言ったときに始める形（RFC-0069 と同じ hold）にするか。

## 2026-12-09 triage 照合 (by: judge)

verdict: ask-owner

12-02 の 2 つの問いは 12-02 の digest が公開されなかったので今回の digest に出す: (1) main の作業ツリーにある `docs/runbooks/credential-rotation.md` の未 commit の変更（mtime 2026-11-28 11:19 JST、Moltbook 鍵の回転を owner dashboard で行う形に差し替える — P1-10.9）を commit してよいか (2) 窓を判断役が毎 cycle 提案するのをやめ、オーナーが席を言ったときに始める hold にするか。照合: `~/Library/LaunchAgents/com.moltbook.ollama-restart.plist` の mtime は 2026-08-01 のまま、Ollama 0.34.2。

## 2026-12-09 著者回答 (by: owner)

triage digest 2026-12-09 を推奨どおり承認: (1) P1-10.9 — `docs/runbooks/credential-rotation.md` の変更を commit した（`7ec1d8f7`。Moltbook 鍵は owner dashboard で回転し、新規登録は dashboard に届かないときの fallback）。dashboard での実際の回転と旧鍵の確認はオーナーの操作として残る（期日なし）。(2) hold — 判断役は窓を提案しない。オーナーが「今やる」と言った session で残りの行（P2-04.5 / P2-04.19 / P2-04.22 / P1-07.11 / P0-05.10）を始める。以後の照合は dead-band（照合先: オーナーの開始の一言）。

## 2026-12-12 triage 照合 (by: judge)

verdict: dead-band

照合先はオーナーの開始の一言（12-09 の著者回答）。この session では無かった。

## 2026-12-12 著者回答 (by: owner)

Moltbook 鍵の実際の回転は残りの作業から外す。12-09 の著者回答の欄が「オーナーの操作として残る（期日なし）」と書いた分。漏洩の記録は無く、2026-10-31 の所在の点検（`docs/runbooks/credential-rotation.md`）でも私的 backup の履歴に鍵のファイルは無かった。回転は、紛失したときか漏れた疑いがあるときだけ行う。残りの行は P2-04.5 / P2-04.19 / P2-04.22 / P1-07.11 / P0-05.10 で、hold のまま。

## 2026-12-16 triage 照合 (by: judge)

verdict: hold

照合先はオーナーの開始の一言。この cycle では無かった。

## 2026-12-19 triage 照合 (by: judge)

verdict: hold

照合先はオーナーの開始の一言。この cycle では無かった。

## 2026-12-23 triage 照合 (by: judge)

verdict: hold

照合先はオーナーの開始の一言。この cycle では無かった。

## 2026-12-26 triage 照合 (by: judge)

verdict: hold

照合先はオーナーの開始の一言。この cycle では無かった。

## 2026-12-30 triage 照合 (by: judge)

verdict: hold

照合先はオーナーの開始の一言。この cycle では無かった。

## 2027-01-02 triage 照合 (by: judge)

verdict: hold

照合先はオーナーの開始の一言。この cycle では無かった。
