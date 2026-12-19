#!/bin/bash
set -euo pipefail

# Usage: sync-research-data.sh [--promote <weekly document> --sha256 <hex>] [python]
#
# Two layers of public output (ADR-0010 amendment 2026-10-31, P2-05.1):
#   - the daily unattended run (launchd, `contemplative-agent sync-data`)
#     publishes the machine layer: the value layer, knowledge.json, snapshots,
#     pipeline/*.json and the comment reports rendered without other agents'
#     text. It adds nothing to the data repo's reports/analysis/, rewrites
#     nothing there and deletes nothing there, and it stops (neither committing
#     nor deleting) when anything there differs from the last commit.
#   - reports/analysis/ holds what the unattended `claude -p` session writes.
#     It goes public only by `--promote <name> --sha256 <hex>`, run by the owner
#     at weekly-gate Step 6d after reading that document: one file name from
#     $MOLTBOOK_HOME/reports/analysis/ (weekly-YYYY-MM-DD.md or
#     weekly-YYYY-MM-DD-findings.md) and the sha256 recorded when it was
#     approved. scripts/promote_public_copy.py reads it once, checks the hash,
#     drops the Sample section (it quotes other agents' posts) and refuses a
#     Context label left elsewhere or a takedown name:/post: hit; this script
#     then checks that public copy for the home path and secret shapes. The copy
#     is built outside the data repo and placed there only after every gate of
#     the run has passed; a stop before the commit puts the path back. The
#     commit body names it (`promote: ...`). Withdrawing a published one is a
#     takedown `file:` entry (ADR-0127), not this script.
# [python] is the interpreter `contemplative-agent sync-data` passes (see the
# comment-report render below).
PROMOTE=""
PROMOTE_SHA256=""
PY_ARG=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --sha256)
            if [ "$#" -lt 2 ] || [ -z "$2" ]; then
                echo "ERROR: --sha256 needs the hex sha256 of the document as the owner read it; not syncing" >&2
                exit 2
            fi
            if [ -n "$PROMOTE_SHA256" ]; then
                echo "ERROR: one --sha256 per run; not syncing" >&2
                exit 2
            fi
            PROMOTE_SHA256="$(printf '%s' "$2" | tr 'A-F' 'a-f')"
            shift 2 ;;
        --promote)
            if [ "$#" -lt 2 ] || [ -z "$2" ]; then
                echo "ERROR: --promote needs the file name of one weekly document; not syncing" >&2
                exit 2
            fi
            if [ -n "$PROMOTE" ]; then
                echo "ERROR: one --promote per run (each document is its own decision); not syncing" >&2
                exit 2
            fi
            PROMOTE="$2"
            shift 2 ;;
        -*)
            echo "ERROR: unknown option: $1; not syncing" >&2
            exit 2 ;;
        *)
            if [ -n "$PY_ARG" ]; then
                echo "ERROR: unexpected argument: $1; not syncing" >&2
                exit 2
            fi
            PY_ARG="$1"
            shift ;;
    esac
done
if [ -n "$PROMOTE" ] && [ -z "$PROMOTE_SHA256" ]; then
    echo "ERROR: --promote needs --sha256 <hex>, the hash recorded when the owner approved the document at the gate; not syncing" >&2
    exit 2
fi
if [ -n "$PROMOTE_SHA256" ] && [ -z "$PROMOTE" ]; then
    echo "ERROR: --sha256 is only meaningful with --promote; not syncing" >&2
    exit 2
fi
if [ -n "$PROMOTE_SHA256" ] && [[ ! "$PROMOTE_SHA256" =~ ^[0-9a-f]{64}$ ]]; then
    echo "ERROR: --sha256 takes 64 hex characters; not syncing" >&2
    exit 2
fi

# Scratch files (the promote's public copy, the comment-report render, the HF
# projection) are removed on every exit, through one trap.
# PROMOTE_PLACED is 1 only between placing a promoted copy in the data repo and
# committing it; a stop in that window puts the path back as HEAD holds it.
CLEANUP_PATHS=()
PROMOTE_PLACED=0
undo_promote() {
    local rel="reports/analysis/$PROMOTE"
    if git -C "$DATA_REPO" cat-file -e "HEAD:$rel" 2>/dev/null; then
        git -C "$DATA_REPO" checkout -q HEAD -- "$rel" || true
    else
        git -C "$DATA_REPO" rm -q --cached --ignore-unmatch -- "$rel" >/dev/null 2>&1 || true
        rm -f -- "${DATA_REPO:?}/$rel"
    fi
    echo "promote: the run stopped before the commit; $rel is back as the last commit holds it" >&2
}
on_exit() {
    local rc=$? path
    if [ "$PROMOTE_PLACED" -eq 1 ]; then
        undo_promote
    fi
    for path in ${CLEANUP_PATHS[@]+"${CLEANUP_PATHS[@]}"}; do
        rm -rf -- "$path"
    done
    exit "$rc"
}
trap on_exit EXIT

MOLTBOOK_HOME="${MOLTBOOK_HOME:-$HOME/.config/moltbook}"
# The owner's public data repo. Owner-operated: a third party points
# MOLTBOOK_DATA_REPO at their own clone (P2-03.5). Unset = the owner's layout.
DATA_REPO="${MOLTBOOK_DATA_REPO:-$HOME/MyAI_Lab/contemplative-agent-data}"
# Resolve once, before any cd: $0 may be relative, and the script cds into
# $DATA_REPO before the HF block — a relative dirname breaks there (observed
# 2026-07-12 on a manual relative-path invocation; launchd always passes an
# absolute path, which is why it never surfaced).
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

if [ ! -d "$DATA_REPO/.git" ]; then
    echo "ERROR: Data repo not found at $DATA_REPO" >&2
    echo "Initialize with: git init $DATA_REPO" >&2
    exit 1
fi

if [ ! -d "$MOLTBOOK_HOME" ]; then
    echo "ERROR: MOLTBOOK_HOME not found at $MOLTBOOK_HOME" >&2
    exit 1
fi

# The disclosure boundary below is rsync's matching rules: resolve an rsync 3.x
# once, or stop (P0-03.3).
# shellcheck disable=SC1091  # lib-rsync.sh is linted on its own
. "$SCRIPT_DIR/lib-rsync.sh"
resolve_rsync_bin || exit 1

# Sync safe files from MOLTBOOK_HOME (exclude dangerous files)
# NOTE: hand-maintained governance/metadata files live in the data repo, NOT in
# MOLTBOOK_HOME. They MUST be excluded here, otherwise `rsync --delete` removes
# them on every sync. Keep this list in step with the data repo's static files.
#
# Two layers decide what is published (P0-03.2 / .3):
#   1. config/sync-excludes.txt + config/sync-excludes-public.txt, read with
#      --exclude-from, name what is never published (secrets, locks, bak,
#      vectors, _gc_trash, ...). The first file is shared with backup-runtime.sh.
#   2. an allowlist of the top-level names that may appear: identity.md and
#      the directories below, then `--exclude='*'`. A new top-level name is NOT
#      published until it is added here; it is reported on stderr so it is not
#      lost silently. Rationale: every earlier leak came through a name nobody
#      had written down.
# The comments below on individual patterns were written when each lived in
# this file; the patterns now live in the two config files, the reasoning stays.
#
# `.archive/` (ADR-0097 D5) is a deliberate exclusion, not an oversight. What a
# retirement publishes is not only the retired text — an archived file can carry
# a `superseded_by:` stamp the live store never had, so mirroring it would
# publish the *lineage* of every retirement decision as well. It matches at any
# depth, which is what reaches `skills/.archive/`. `--exclude` also
# shields a copy already in the data repo from `--delete`, so an exclusion alone
# does not withdraw anything published earlier; the retraction step below does
# (P0-03.4).
#
# `.rejected/` (P1-12.2) holds the text of every candidate a human said no to,
# kept so the audit row's `content_hash` leads somewhere. Whether it is ever
# published is a separate decision (P2-05); until then it stays home, and the
# private runtime backup (backup-runtime.sh) carries it.
#
# `*.tmp` is load-bearing, not tidiness: every other exclusion matches an exact
# basename, while write_restricted publishes through `<basename>.<random>.tmp`
# (T-WRITE-TMP-NOFOLLOW, 2026-08-15) and an interrupted write leaves one behind
# permanently. Without it an orphan of credentials.json — or of the raw
# 130 MB knowledge.json, whose embeddings the export boundary below strips —
# would be pushed to this PUBLIC repo under a name no other rule covers.
#
# `pattern-embeddings.sqlite*` is a separate rule, not covered by the
# `embeddings.sqlite*` line above: rsync matches these against the basename, and
# ADR-0108 moved the pattern vectors into a file with a different one. Its
# content is the same 768-dim model-locked data the export boundary below
# strips out of knowledge.json, so shipping it would undo that boundary — and
# at ~35 MB rewritten every sync it would do so while bloating a public repo.
#
# The trailing `*` is the load-bearing character, and the one exception to the
# exact-basename discipline above. SQLite runs in the default
# `journal_mode=delete`, so a save in progress leaves
# `pattern-embeddings.sqlite-journal` beside the database — measured at 2 MB
# for 500 rows, so ~35 MB for the live store. This sync takes no `.run.lock`,
# so it can rsync while a scheduled distill is mid-transaction, and an exact
# basename would let exactly the vectors this boundary exists to strip into a
# PUBLIC repo's history, where nothing can retract them (security
# review, 2026-09-12). `-wal` / `-shm` are covered by the same `*` if the
# journal mode ever changes.
#
# `embeddings.sqlite*` (the episode / post store) carries the trailing `*` for
# exactly that reason too: it is a SQLite file in the same default
# journal_mode=delete, so a write in flight leaves `embeddings.sqlite-journal`,
# which the former exact basename did not cover — the same public-repo leak one
# file over (2026-09-12, found reviewing the pattern sidecar and fixed here on
# the author's call). The two rules do not overlap: rsync anchors a
# slash-free pattern to the whole basename, so `embeddings.sqlite*` does not
# match `pattern-embeddings.sqlite`.
# `knowledge.json.*` and `*.bak*` close a gap the exact-basename rules left
# open (P0-03.1, 2026-10-11). The former `*.bak.*` did not match
# `knowledge.json.bak-dup-cleanup-20260718` — a hand-made copy of the raw
# store, 72 MB with every 768-dim embedding — because fnmatch needs a dot
# after `bak`. Any copy of the raw store, under whatever suffix, carries the
# vectors the export boundary below strips, so the whole `knowledge.json.*`
# family stays home; `*.bak*` covers backups of every other file the same way.
# Allowlist of top-level names (see the header). knowledge.json is not here: it
# is regenerated embedding-free below.
# `history` (identity versions, core/value_history.py) joined 2026-10-24: the
# constitution's history under constitution/ was already public, and the
# adopted identity texts are what identity.md publishes one version at a time.
PUBLIC_TOP_LEVEL=(history identity.md constitution meditation pipeline reports rules skills snapshots views)

# Print (stderr) the top-level names that neither the allowlist nor an exclude
# pattern accounts for. Not an error: the transfer already skips them.
report_unlisted_names() {
    local path name pat known
    while IFS= read -r -d '' path; do
        name="$(basename "$path")"
        known=0
        for pat in "${PUBLIC_TOP_LEVEL[@]}" .git .gitignore README.md README.ja.md llms.txt LICENSE NOTICE \
            CITATION.cff .zenodo.json graph.jsonld DATACARD.md knowledge.json .private takedown-suppressions.txt; do
            [ "$name" = "$pat" ] && known=1
        done
        if [ "$known" -eq 0 ]; then
            while IFS= read -r pat; do
                pat="${pat%/}"
                # shellcheck disable=SC2254  # the pattern is the point
                case "$name" in $pat) known=1 ;; esac
            done < <(grep -hvE '^[[:space:]]*(#|$)' "$SYNC_EXCLUDES" "$SYNC_EXCLUDES_PUBLIC")
        fi
        if [ "$known" -eq 0 ]; then
            echo "NOTE: not published, not on the allowlist: $name (add it to PUBLIC_TOP_LEVEL in sync-research-data.sh to publish it)" >&2
        fi
    done < <(find "$MOLTBOOK_HOME" -mindepth 1 -maxdepth 1 -print0)
}

SYNC_EXCLUDES="$SCRIPT_DIR/../config/sync-excludes.txt"
SYNC_EXCLUDES_PUBLIC="$SCRIPT_DIR/../config/sync-excludes-public.txt"
for f in "$SYNC_EXCLUDES" "$SYNC_EXCLUDES_PUBLIC"; do
    if [ ! -f "$f" ]; then
        echo "ERROR: exclude list not found at $f" >&2
        exit 1
    fi
done
report_unlisted_names

# Takedown `file:` entries (ADR-0127, wired 2026-10-24). Both lists are read:
# the public config/takedown-suppressions.txt and the private
# $MOLTBOOK_HOME/takedown-suppressions.txt (top level, so never published). Each
# `file:<rel/path>` names a path in the public tree: it is excluded from the
# rsync below (anchored, so only that path) and removed from the data repo after
# it, so `git add -A` stages the deletion. Fail loud, as the report writer and
# the export do: a malformed line, an absolute path, a `..` segment, a glob
# character or a receiver-owned name stops the sync before anything is copied --
# a withdrawal that silently does not apply republishes what was asked removed.
# History, forks and mirrors keep earlier copies (ADR-0127 Decision 5).
TAKEDOWN_FILES=()
read_takedown_files() {
    local list="$1" line lineno=0 value
    [ -f "$list" ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        lineno=$((lineno + 1))
        line="${line#"${line%%[![:space:]]*}"}"
        line="${line%"${line##*[![:space:]]}"}"
        case "$line" in ''|'#'*) continue ;; esac
        if [[ ! "$line" =~ ^(post|name|pattern|file):(.+)$ ]]; then
            echo "ERROR: $list:$lineno: expected 'post|name|pattern|file:<value>'; not syncing (ADR-0127)" >&2
            return 1
        fi
        [ "${BASH_REMATCH[1]}" = "file" ] || continue
        value="${BASH_REMATCH[2]}"
        value="${value#"${value%%[![:space:]]*}"}"
        value="${value%/}"
        case "/$value/" in
            //*|*/../*|*/./*|*'*'*|*'?'*|*'['*|/.git/*|/.private/*)
                echo "ERROR: $list:$lineno: file: entry must be a plain relative path inside the public tree; not syncing (ADR-0127)" >&2
                return 1 ;;
        esac
        case "$value" in
            .gitignore|README.md|README.ja.md|llms.txt|LICENSE|NOTICE|CITATION.cff|.zenodo.json|graph.jsonld|DATACARD.md|knowledge.json)
                echo "ERROR: $list:$lineno: file:$value is a hand-kept file of the data repo; remove it by hand; not syncing (ADR-0127)" >&2
                return 1 ;;
        esac
        TAKEDOWN_FILES+=("$value")
    done < "$list"
}
read_takedown_files "$SCRIPT_DIR/../config/takedown-suppressions.txt" || exit 1
read_takedown_files "$MOLTBOOK_HOME/takedown-suppressions.txt" || exit 1
TAKEDOWN_ARGS=()
for rel in ${TAKEDOWN_FILES[@]+"${TAKEDOWN_FILES[@]}"}; do
    TAKEDOWN_ARGS+=("--exclude=/$rel")
done

# The promote request (P2-05.1) is settled here, before anything is copied.
# The public copy is built and checked OUTSIDE the data repo, in a scratch file,
# and goes into the data repo only after every gate of this run has passed
# (place_promoted_copy below), so a stopped run leaves nothing there for the
# next unattended sync to commit (S47 bounce 1). Fail loud, like the takedown
# list above: a name that is not one weekly document of the home, a symlink, a
# path under a takedown `file:` entry (a withdrawal outranks a promote), a hash
# other than the one the owner approved, and everything
# scripts/promote_public_copy.py refuses (a Context label left after the Sample
# is dropped, a takedown `name:` / `post:` hit) stop the run here.
SECRET_PATTERNS="$SCRIPT_DIR/../config/secret-patterns.txt"
PROMOTE_SRC=""
PROMOTE_READ=""
PROMOTE_PUBLIC_SHA=""
if [ -n "$PROMOTE" ]; then
    if [[ ! "$PROMOTE" =~ ^weekly-[0-9]{4}-[0-9]{2}-[0-9]{2}(-findings)?\.md$ ]]; then
        echo "ERROR: --promote takes the file name of one weekly document (weekly-YYYY-MM-DD.md or weekly-YYYY-MM-DD-findings.md), got '$PROMOTE'; not syncing" >&2
        exit 2
    fi
    PROMOTE_SRC="$MOLTBOOK_HOME/reports/analysis/$PROMOTE"
    if [ -L "$PROMOTE_SRC" ] || [ ! -f "$PROMOTE_SRC" ]; then
        echo "ERROR: --promote: reports/analysis/$PROMOTE is not a regular file in MOLTBOOK_HOME; not syncing" >&2
        exit 2
    fi
    for rel in ${TAKEDOWN_FILES[@]+"${TAKEDOWN_FILES[@]}"}; do
        case "reports/analysis/$PROMOTE" in
            "$rel"|"$rel"/*)
                echo "ERROR: --promote: reports/analysis/$PROMOTE is under the takedown entry file:$rel; not syncing (ADR-0127)" >&2
                exit 2 ;;
        esac
    done
    # Read once (4b): the script opens the document without following a link,
    # checks it is a regular file on that descriptor and hashes exactly the
    # bytes it read against --sha256; nothing reads the path again. It writes
    # the public copy (Sample dropped) and prints that copy's sha256.
    PROMOTE_TMP="$(mktemp -d)"
    CLEANUP_PATHS+=("$PROMOTE_TMP")
    PROMOTE_READ="$PROMOTE_TMP/public.md"
    if ! PROMOTE_PUBLIC_SHA="$(python3 -I "$SCRIPT_DIR/promote_public_copy.py" \
            --source "$PROMOTE_SRC" --sha256 "$PROMOTE_SHA256" --out "$PROMOTE_READ" \
            --suppressions "$SCRIPT_DIR/../config/takedown-suppressions.txt" \
            --suppressions "$MOLTBOOK_HOME/takedown-suppressions.txt")"; then
        echo "ERROR: --promote: reports/analysis/$PROMOTE refused (the REFUSED line above says why); not syncing" >&2
        exit 2
    fi
    # The daily gates' own patterns, on the public copy: the home path in any
    # letter case (RFC-0051) and the secret value shapes (P0-03.6). Names only,
    # never a matching line; a search that cannot run stops the run.
    if [ "${#HOME}" -le 1 ]; then
        echo "ERROR: HOME is unset or '/'; the home-path check of the promoted copy cannot run; not syncing" >&2
        exit 1
    fi
    PROMOTE_RC=0
    grep -qiF -e "$HOME" -- "$PROMOTE_READ" || PROMOTE_RC=$?
    if [ "$PROMOTE_RC" -eq 0 ]; then
        echo "ERROR: the home path appears in reports/analysis/$PROMOTE; not publishing it (RFC-0051; rewrite it with scripts/rewrite_home_paths.py, then record the new sha256 at the gate)" >&2
        exit 1
    elif [ "$PROMOTE_RC" -gt 1 ]; then
        echo "ERROR: the home-path check could not read the public copy of reports/analysis/$PROMOTE; not syncing" >&2
        exit 1
    fi
    if [ ! -f "$SECRET_PATTERNS" ]; then
        echo "ERROR: secret pattern list not found at $SECRET_PATTERNS; not syncing" >&2
        exit 1
    fi
    PROMOTE_RC=0
    grep -q -E -f "$SECRET_PATTERNS" -- "$PROMOTE_READ" || PROMOTE_RC=$?
    if [ "$PROMOTE_RC" -eq 0 ]; then
        echo "ERROR: a secret-shaped value appears in reports/analysis/$PROMOTE; not publishing it (P0-03.6)" >&2
        exit 1
    elif [ "$PROMOTE_RC" -gt 1 ]; then
        echo "ERROR: the secret scan could not read the public copy of reports/analysis/$PROMOTE; not syncing" >&2
        exit 1
    fi
fi

# Nothing under reports/analysis/ in the data repo may differ from its last
# commit when a run starts (S47 bounce 1). Only a committed promote puts a file
# there, so an untracked, modified or deleted path is a stopped promote's
# leftover or a hand edit: this run neither commits nor deletes it, and stops so
# the owner sees it. Ignored files are not listed (git never publishes them).
# One exception: a deletion this script makes itself, left uncommitted by an
# earlier run that stopped after it -- a path under a takedown `file:` entry, or
# one the withheld lists name (the retraction steps below, which match a
# directory pattern against any parent directory and a file pattern against the
# basename, as their `find -name` does). This run deletes it again and commits it.
analysis_deletion_is_ours() {
    local path="$1" rel pat dir
    for rel in ${TAKEDOWN_FILES[@]+"${TAKEDOWN_FILES[@]}"}; do
        case "$path" in "$rel"|"$rel"/*) return 0 ;; esac
    done
    while IFS= read -r pat; do
        if [ "${pat%/}" != "$pat" ]; then
            pat="${pat%/}"
            dir="${path%/*}"
            while [ -n "$dir" ]; do
                # shellcheck disable=SC2254  # the pattern is the point
                case "${dir##*/}" in $pat) return 0 ;; esac
                [ "${dir%/*}" = "$dir" ] && break
                dir="${dir%/*}"
            done
        else
            # shellcheck disable=SC2254
            case "${path##*/}" in $pat) return 0 ;; esac
        fi
    done < <(grep -hvE '^[[:space:]]*(#|$)' "$SYNC_EXCLUDES" "$SYNC_EXCLUDES_PUBLIC")
    return 1
}
# -z gives raw paths: without it git quotes a path with a space or non-ASCII
# bytes, the exemption above would miss it, and every later run would stop.
# A rename or copy record (R/C) carries its source path as the next field.
ANALYSIS_STATUS_FILE="$(mktemp)"
CLEANUP_PATHS+=("$ANALYSIS_STATUS_FILE")
ANALYSIS_STATUS_RC=0
git -C "$DATA_REPO" status --porcelain -z --untracked-files=all -- reports/analysis \
    > "$ANALYSIS_STATUS_FILE" || ANALYSIS_STATUS_RC=$?
if [ "$ANALYSIS_STATUS_RC" -ne 0 ]; then
    echo "ERROR: could not read the git status of reports/analysis/ in $DATA_REPO (exit $ANALYSIS_STATUS_RC); not syncing" >&2
    exit 1
fi
ANALYSIS_STRAY=""
while IFS= read -r -d '' line; do
    [ -n "$line" ] || continue
    case "${line:0:2}" in
        " D"|"D ") analysis_deletion_is_ours "${line:3}" && continue ;;
        R*|C*) IFS= read -r -d '' src && line="$line <- $src" ;;
    esac
    ANALYSIS_STRAY="$ANALYSIS_STRAY$line"$'\n'
done < "$ANALYSIS_STATUS_FILE"
if [ -n "$ANALYSIS_STRAY" ]; then
    echo "ERROR: reports/analysis/ in the data repo differs from its last commit; this run neither commits nor deletes it (P2-05.1). Not syncing:" >&2
    printf '%s' "$ANALYSIS_STRAY" | sed 's/^/  /' >&2
    echo "  A weekly document is published only by --promote. Restore the path (git checkout / remove the untracked file) or promote it at the gate, then re-run." >&2
    exit 1
fi

# reports/analysis is not transferred (P2-05.1, see the header). An exclusion
# also shields the data repo's copies from --delete, which is what keeps every
# document already published, and the hand-kept README.md there, unchanged.
# Anchored, so only that path, and without a trailing slash, so a file or a link
# at that path is excluded as well as the directory. Written as an array, not as
# a quoted `--exclude='...'` literal: scripts/rewrite_home_paths.py scrapes those
# literals for its file set, and a promotable document still needs its home
# path rewritten before the check above will let it through.
GATED_ARGS=(--exclude=/reports/analysis)

ALLOW_ARGS=()
for name in "${PUBLIC_TOP_LEVEL[@]}"; do
    case "$name" in
        *.*) ALLOW_ARGS+=("--include=/$name") ;;
        # `/name/` + `/name/**` rather than `/name/***`: same set, and the
        # triple-star form is rsync 3.x only.
        *) ALLOW_ARGS+=("--include=/$name/" "--include=/$name/**") ;;
    esac
done

# Order matters (first match wins): the exclude lists, then the data repo's own
# files, then the allowlist, then everything else. The inline names below are
# receiver-owned (governance, the regenerated knowledge.json) or local-only
# (.private) and are NOT in the config lists, because the retraction step reads
# those lists as "remove if present".
"$RSYNC_BIN" -a --delete \
    --exclude-from="$SCRIPT_DIR/../config/sync-excludes.txt" \
    --exclude-from="$SYNC_EXCLUDES_PUBLIC" \
    --exclude='.git/' \
    --exclude='.gitignore' \
    --exclude='README.md' \
    --exclude='README.ja.md' \
    --exclude='llms.txt' \
    --exclude='LICENSE' \
    --exclude='NOTICE' \
    --exclude='CITATION.cff' \
    --exclude='.zenodo.json' \
    --exclude='graph.jsonld' \
    --exclude='DATACARD.md' \
    --exclude='knowledge.json' \
    --exclude='reports/.private/' \
    --exclude='/reports/comment-reports/' \
    --exclude='.rejected/' \
    --exclude='.private/' \
    "${GATED_ARGS[@]}" \
    ${TAKEDOWN_ARGS[@]+"${TAKEDOWN_ARGS[@]}"} \
    "${ALLOW_ARGS[@]}" \
    --exclude='*' \
    "$MOLTBOOK_HOME/" "$DATA_REPO/"

# The promoted document is not written here: place_promoted_copy puts it in
# after the last gate (see the promote block above and the commit below).

# Retraction (P0-03.4). `--exclude` shields a destination copy from `--delete`,
# so a file excluded after it was published (or seeded by hand) would stay in
# the tree and keep being committed. Remove the "do not publish" class from the
# data repo here; `git add -A` below then stages the deletion. Only the names in
# the two config lists: the governance files and knowledge.json are excluded
# above to protect them from `--delete` and must never be removed here, and
# `.git/` and `.private/` are never entered. History still holds earlier
# copies; this only stops them being re-published.
retract_withheld() {
    local pat path
    while IFS= read -r pat; do
        if [ "${pat%/}" != "$pat" ]; then
            pat="${pat%/}"
            while IFS= read -r -d '' path; do rm -rf -- "$path"; done < <(
                find "$DATA_REPO" \( -name .git -o -name .private \) -prune -o -type d -name "$pat" -print0)
        else
            while IFS= read -r -d '' path; do rm -f -- "$path"; done < <(
                find "$DATA_REPO" \( -name .git -o -name .private \) -prune -o ! -type d -name "$pat" -print0)
        fi
    done < <(grep -hvE '^[[:space:]]*(#|$)' "$SYNC_EXCLUDES" "$SYNC_EXCLUDES_PUBLIC")
}
retract_withheld

# Takedown retraction: the exclude above only stops a listed path being copied
# and shields an existing copy from --delete; remove that copy here.
# A function: the public comment-report render below writes into the tree
# again, so it runs a second time after that render.
retract_takedowns() {
    local rel
    for rel in ${TAKEDOWN_FILES[@]+"${TAKEDOWN_FILES[@]}"}; do
        if [ -e "$DATA_REPO/$rel" ] || [ -L "$DATA_REPO/$rel" ]; then
            rm -rf -- "${DATA_REPO:?}/$rel"
            echo "takedown: withdrew $rel from the public tree (ADR-0127)"
        fi
    done
}
retract_takedowns

# knowledge.json is excluded from the rsync above and regenerated here
# embedding-free (--format json): the 768-dim vectors are model-locked,
# re-derivable from pattern text, and ~97% of the raw file's weight — the
# raw copy had crossed GitHub's 50 MB warning on its way to the 100 MB
# hard reject. Runs before git add; set -e makes a filter failure abort
# the sync rather than commit a stale or half-written copy.
MOLTBOOK_HOME="$MOLTBOOK_HOME" python3 \
    "$SCRIPT_DIR/export-patterns-jsonl.py" \
    "$DATA_REPO/knowledge.json" --format json

# Public comment reports (ADR-0010 amendment 2026-10-31). Moltbook's terms
# grant no right to republish other agents' posts, so the public copy carries no
# Context section (the text the agent replied to). The private report under
# MOLTBOOK_HOME keeps it: the weekly chain reads it. reports/comment-reports/ is
# excluded from the rsync above; the public copies are rendered here from the
# episode logs with `generate-report --all --public` into a scratch directory
# and mirrored with --delete, so a day the renderer did not produce cannot
# leave an older copy behind. Fail closed: no renderer, a failed render, or any
# file still holding a "**Context:**" line stops the sync before `git add`.
# Rows whose episode carries the skill selection (RFC-0067) print it as one
# "**Skills:**" line, names only; older rows print none, so a re-render leaves
# the reports already published byte-identical.
# Past copies stay in git history, Zenodo v1.0.0 and Software Heritage; the
# owner chose to stop publishing from the day this was noticed, not to chase them.
PUBLIC_REPORTS_TMP="$(mktemp -d)"
CLEANUP_PATHS+=("$PUBLIC_REPORTS_TMP")
if [ -d "$MOLTBOOK_HOME/logs/episodes" ]; then
    # `contemplative-agent sync-data` passes its own interpreter as $1 (launchd's
    # PATH lacks the venv); run by hand, the script falls back to PATH.
    if [ -n "$PY_ARG" ]; then
        CA_CMD=("$PY_ARG" -m contemplative_agent)
    elif CA_BIN="$(command -v contemplative-agent)"; then
        CA_CMD=("$CA_BIN")
    else
        echo "ERROR: contemplative-agent not found; cannot render the public comment reports" >&2
        exit 1
    fi
    MOLTBOOK_HOME="$MOLTBOOK_HOME" "${CA_CMD[@]}" generate-report --all --public \
        --output-dir "$PUBLIC_REPORTS_TMP" >/dev/null
    mkdir -p "$DATA_REPO/reports/comment-reports"
    "$RSYNC_BIN" -a --delete --include='comment-report-*.md' --exclude='*' \
        "$PUBLIC_REPORTS_TMP/" "$DATA_REPO/reports/comment-reports/"
    retract_takedowns
else
    # No episode logs to render from: leave the public copies as they are
    # (the guard below still checks them) rather than mirror an empty dir.
    echo "WARNING: $MOLTBOOK_HOME/logs/episodes not found; public comment reports not re-rendered" >&2
fi
CONTEXT_RC=0
CONTEXT_LEFT=""
if [ -d "$DATA_REPO/reports/comment-reports" ]; then
    CONTEXT_LEFT="$(grep -rlE --include='*.md' '^\*\*Context:\*\*[[:space:]]*$' \
        "$DATA_REPO/reports/comment-reports")" || CONTEXT_RC=$?
fi
if [ "$CONTEXT_RC" -eq 0 ] && [ -n "$CONTEXT_LEFT" ]; then
    echo "ERROR: a public comment report still holds a Context section; not publishing:" >&2
    printf '%s\n' "$CONTEXT_LEFT" >&2
    exit 1
elif [ "$CONTEXT_RC" -gt 1 ]; then
    echo "ERROR: the Context check could not read the public comment reports; not publishing" >&2
    exit 1
fi

# Value-layer change series (P2-05.7). pipeline/ is an rsync --delete mirror, so
# these files cannot be hand-placed in the data repo: they are regenerated here,
# from the public snapshots/ copy only, on every sync. Candidate regime rows
# (serving_env changes) go beside it; pipeline/regimes.json itself is never
# written by the sync (the boundary table is confirmed by a human, P3-02.7).
# A failure leaves the files absent (the rsync above deleted the old ones) and
# says so; it does not stop the daily publish of the rest.
if ! python3 -I "$SCRIPT_DIR/value_layer_change_series.py" \
        "$DATA_REPO/snapshots" \
        --out "$DATA_REPO/pipeline/value-layer/changes.json" \
        --candidates-out "$DATA_REPO/pipeline/value-layer/regime-candidates.json"; then
    echo "WARNING: value_layer_change_series.py failed; pipeline/value-layer/changes.json not regenerated" >&2
fi

# Skills index (P2-05.8): skills/INDEX.md + pipeline/skills-index.json (+ the
# stem <-> name: map pipeline/skill-names.json, P3-05.9), from the
# public skills/ copy plus the private .archive/ (names and dates only reach the
# output) and audit.jsonl (ts/source/basename only). Same reasoning as above: a
# mirror cannot carry a hand-placed file, so it is generated here every sync.
# selected_90d (live rows) counts the selection rows of
# logs/skill-selection-*.jsonl that chose each catalog name in the 90 days
# ending on the log's newest file date; only the counts and the window's two
# dates reach the output.
if ! python3 -I "$SCRIPT_DIR/skills_index.py" \
        --skills "$DATA_REPO/skills" \
        --archive "$MOLTBOOK_HOME/skills/.archive" \
        --audit "$MOLTBOOK_HOME/logs/audit.jsonl" \
        --log-dir "$MOLTBOOK_HOME/logs" \
        --out-md "$DATA_REPO/skills/INDEX.md" \
        --out-json "$DATA_REPO/pipeline/skills-index.json" \
        --out-names "$DATA_REPO/pipeline/skill-names.json"; then
    echo "WARNING: skills_index.py failed; skills/INDEX.md not regenerated" >&2
fi

# Decisions projection (P2-05.2, D-P2-05-2 = A): logs/audit.jsonl without its
# bodies (no reason text, no epistemic counts, home-relative paths only) as
# pipeline/decisions/decisions.jsonl. logs/ itself is never published.
if ! python3 -I "$SCRIPT_DIR/decisions_projection.py" \
        --audit "$MOLTBOOK_HOME/logs/audit.jsonl" \
        --home "$MOLTBOOK_HOME" \
        --out "$DATA_REPO/pipeline/decisions/decisions.jsonl"; then
    echo "WARNING: decisions_projection.py failed; pipeline/decisions/ not regenerated" >&2
fi

# Gate projection (P2-05.2): the gate_start / gate_record / gate_record_amend /
# gate_item rows of logs/pipeline-metrics.jsonl, allowlisted columns only (no reason, note or
# verdict text; the allowlist is the script's header), as
# pipeline/gate/gate.jsonl. Same placement as decisions/: the rsync above
# deletes it, this regenerates the same bytes, so an unchanged log leaves no diff.
if ! python3 -I "$SCRIPT_DIR/gate_projection.py" \
        --metrics "$MOLTBOOK_HOME/logs/pipeline-metrics.jsonl" \
        --out "$DATA_REPO/pipeline/gate/gate.jsonl"; then
    echo "WARNING: gate_projection.py failed; pipeline/gate/ not regenerated" >&2
fi

# Instrument-log projections (P2-05.3), same placement as gate/: regenerated
# after the rsync, the same logs give the same bytes, a failure is a WARNING.
# The allowlists are the scripts' headers; nothing else of any of the logs leaves.
# - pipeline/instrument-logs/constitution-shadow.jsonl: one row per
#   logs/constitution-shadow.jsonl row with ts, verdict, cosine_vs_current,
#   overlap_vs_paper_view, current_sha256 and constitution_files (file names
#   only). No prompt / output / thinking text or digest, no pattern ids, no
#   epistemic counts.
# - pipeline/instrument-logs/skill-selection-weekly.jsonl: one row per week
#   (Saturday to Friday by the UTC date in the log file name; the weekly chain
#   works on JST dates, so the two are offset by 9 hours) of the selection rows
#   of logs/skill-selection-*.jsonl, with week_end, selection_rows,
#   top_selected (10 catalog names and their counts), catalog_count and
#   never_selected_count. A week is written once the log has a later date
#   (rows appended to that Friday's file later can change it). No row is
#   copied: no rejected names, catalog lists, comment / session ids or texts.
# - pipeline/instrument-logs/relevance-weekly.jsonl: one row per week (the same
#   week rule, by the UTC date in logs/relevance-YYYY-MM-DD.jsonl) with
#   week_end, rows, by_source (feed / seed / reply / other), by_verdict
#   (answered or not x gate pass / block / no_verdict) and p_top_bands (the
#   five P(top) bands of relevance_label_set.P_TOP_STRATA). No post id, body,
#   reason string, probability or session id.
# - pipeline/instrument-logs/comment-outcomes-weekly.jsonl: one row per week of
#   logs/comment-outcomes.jsonl (weeks by the UTC date of the row's ts; a
#   comment counts in the week of its earliest comment_state row, with its
#   latest state decided as read_comment_outcomes decides it, but every
#   observed comment is counted: no publish-row join, no min_age_days cut)
#   with week_end and by_outcome (replied / no_reply). Reply rows are not read;
#   no comment / post / reply id, body or session id.
# - pipeline/instrument-logs/comment-skills.jsonl: one row per published
#   comment or reply of ours since 2026-09-09 (the publish rows of
#   logs/skill-selection-*.jsonl joined to their selection by selection_id)
#   with ts, comment_id, selection_id, skills (catalog names; null when the
#   selector did not judge) and skill_count. It is how the skills behind a row
#   of a report published before the reports carried a Skills line are looked up;
#   those reports are not rewritten. No parent comment id, verdict, rejected
#   name, catalog list, prompt, output or session id.
if ! python3 -I "$SCRIPT_DIR/constitution_shadow_projection.py" \
        --log "$MOLTBOOK_HOME/logs/constitution-shadow.jsonl" \
        --out "$DATA_REPO/pipeline/instrument-logs/constitution-shadow.jsonl"; then
    echo "WARNING: constitution_shadow_projection.py failed; pipeline/instrument-logs/constitution-shadow.jsonl not regenerated" >&2
fi
if ! python3 -I "$SCRIPT_DIR/skill_selection_weekly_projection.py" \
        --log-dir "$MOLTBOOK_HOME/logs" \
        --out "$DATA_REPO/pipeline/instrument-logs/skill-selection-weekly.jsonl"; then
    echo "WARNING: skill_selection_weekly_projection.py failed; pipeline/instrument-logs/skill-selection-weekly.jsonl not regenerated" >&2
fi
if ! python3 -I "$SCRIPT_DIR/relevance_weekly_projection.py" \
        --log-dir "$MOLTBOOK_HOME/logs" \
        --out "$DATA_REPO/pipeline/instrument-logs/relevance-weekly.jsonl"; then
    echo "WARNING: relevance_weekly_projection.py failed; pipeline/instrument-logs/relevance-weekly.jsonl not regenerated" >&2
fi
if ! python3 -I "$SCRIPT_DIR/comment_outcomes_weekly_projection.py" \
        --log "$MOLTBOOK_HOME/logs/comment-outcomes.jsonl" \
        --out "$DATA_REPO/pipeline/instrument-logs/comment-outcomes-weekly.jsonl"; then
    echo "WARNING: comment_outcomes_weekly_projection.py failed; pipeline/instrument-logs/comment-outcomes-weekly.jsonl not regenerated" >&2
fi
if ! python3 -I "$SCRIPT_DIR/comment_skills_projection.py" \
        --log-dir "$MOLTBOOK_HOME/logs" \
        --out "$DATA_REPO/pipeline/instrument-logs/comment-skills.jsonl"; then
    echo "WARNING: comment_skills_projection.py failed; pipeline/instrument-logs/comment-skills.jsonl not regenerated" >&2
fi

# pipeline/regimes.json is the apparatus boundary table (P3-02.1). Its source
# is docs/evidence/regimes/regimes.json in THIS repo: pipeline/ above is an
# `rsync --delete` mirror of MOLTBOOK_HOME, so a copy placed by hand in the data
# repo would be erased on the next sync. The copy is made after the rsync, so
# an unchanged table leaves no diff. A missing source is a WARNING and the file
# is absent for that day (the table is a record, not a gate).
REGIMES_SRC="$SCRIPT_DIR/../docs/evidence/regimes/regimes.json"
if [ -f "$REGIMES_SRC" ]; then
    { mkdir -p "$DATA_REPO/pipeline" \
        && cp "$REGIMES_SRC" "$DATA_REPO/pipeline/regimes.json"; } \
        || echo "WARNING: could not copy regimes.json" >&2
else
    echo "WARNING: $REGIMES_SRC not found; pipeline/regimes.json not published" >&2
fi

# Home-path gate (RFC-0051). The machine's home path names the OS user, and
# this repo is PUBLIC. The writers record paths relative to MOLTBOOK_HOME
# (core/portable_path.py); this gate is what keeps a writer added later, or a
# file written before the fix, from being committed anyway. It searches what
# `git add -A` below can publish, after the rsync and the export — and on a hit
# names the files, not their content, and stops before `git add`. It rewrites
# nothing: the fix belongs to the writer, and an old file is rewritten by
# scripts/rewrite_home_paths.py. A stopped sync exits nonzero, which _run_sync
# passes on (rc=1, P2-04.2); scripts/pipeline_watchdog.sh's sync-data row is
# the independent check.
#
# The searched set is git's, not the working tree's (RFC-0053): tracked files
# plus untracked files that are not ignored — exactly what `git add -A` stages.
# An ignored file is never published, and rsync's excludes leave one untouched
# (neither updated nor deleted) where rewrite_home_paths.py cannot reach it
# either, so searching the whole tree stopped every daily sync on one ignored
# file under `reports/.private/` (2026-10-15..17). `-z` keeps names with spaces
# or non-ASCII text intact (no core.quotePath quoting).
if [ "${#HOME}" -le 1 ]; then
    echo "ERROR: HOME is unset or '/'; the home-path gate cannot run, not committing" >&2
    exit 1
fi
publishable_paths() {
    git -C "$DATA_REPO" ls-files -z --cached --others --exclude-standard
}
# Regular files go to grep; a symlink is checked by its target below, since git
# stores the target as the file's content (grep would read what it points at).
# A tracked file gone from the working tree is still listed by --cached but has
# nothing to search — its deletion is what gets published.
regular_files_only() {
    while IFS= read -r -d '' path; do
        if [ -f "$path" ] && [ ! -L "$path" ]; then printf '%s\0' "$path"; fi
    done
}
# -i: macOS file systems are case-insensitive, so /users/<user> names the same
# user, and a writer that lowercases its text (log_anomaly_sweep) carries it.
# xargs keeps a large store under ARG_MAX; grep's exit 1 ("no match") is not an
# error, anything above it is, and the wrapper turns that into a nonzero xargs
# exit. pipefail carries a git failure out of the pipeline the same way.
# shellcheck disable=SC2016  # the inner sh expands its own (inherited) $HOME
LEAKS=$(cd "$DATA_REPO" && publishable_paths | regular_files_only |
    xargs -0 sh -c '[ "$#" -eq 0 ] || grep -liF -e "$HOME" -- "$@" || [ "$?" -eq 1 ]' sh) &&
    GREP_RC=0 || GREP_RC=$?
if [ "$GREP_RC" -ne 0 ]; then
    echo "ERROR: the home-path gate could not search $DATA_REPO (exit $GREP_RC), not committing" >&2
    exit 1
fi
LINK_LEAKS=$(cd "$DATA_REPO" && shopt -s nocasematch && publishable_paths |
    while IFS= read -r -d '' path; do
        if [ -L "$path" ] && [[ "$(readlink "$path")" == *"$HOME"* ]]; then printf '%s\n' "$path"; fi
    done) && LINK_RC=0 || LINK_RC=$?
if [ "$LINK_RC" -ne 0 ]; then
    echo "ERROR: the home-path gate could not list $DATA_REPO's symlinks (exit $LINK_RC), not committing" >&2
    exit 1
fi
if [ -n "$LEAKS$LINK_LEAKS" ]; then
    echo "ERROR: the home path appears in files bound for the public data repo; not committing (RFC-0051):" >&2
    printf '%s\n' "$LEAKS" "$LINK_LEAKS" | sed -e '/^$/d' -e 's/^/  /' >&2
    exit 1
fi

# Git commit and push
PUSH_FAILED=0
cd "$DATA_REPO"
git add -A

# A promote run goes on with no daily change: its document is placed below.
if [ -z "$PROMOTE" ] && git diff --cached --quiet; then
    echo "No changes to sync."
    exit 0
fi

# Secret scan (P0-03.6). After `git add -A`, before the commit: search the index
# for secret VALUE shapes (config/secret-patterns.txt, one ERE per line, no
# comments — every line is a pattern). The same file is read by the data repo's
# gitleaks workflow, weekly-gate Step 6d and the harness hook. It names files
# and never prints a matching line. The words `api_key` / `Bearer ` are
# deliberately not patterns: other agents' text contains them, and one match
# would stop the daily sync. A hit unstages everything and stops, nonzero, so
# the watchdog shows it; git grep exits 1 for "no match", anything above is a
# failed scan, which also stops (fail closed). SECRET_PATTERNS is set above the
# promote block, which scans the promoted copy with the same file.
if [ ! -f "$SECRET_PATTERNS" ]; then
    git reset -q
    echo "ERROR: secret pattern list not found at $SECRET_PATTERNS, not committing" >&2
    exit 1
fi
SECRET_HITS=$(git grep --cached -I -l -E -f "$SECRET_PATTERNS") && SECRET_RC=0 || SECRET_RC=$?
if [ "$SECRET_RC" -gt 1 ]; then
    git reset -q
    echo "ERROR: the secret scan could not search the index (exit $SECRET_RC), not committing" >&2
    exit 1
fi
if [ -n "$SECRET_HITS" ]; then
    git reset -q
    echo "ERROR: a secret-shaped value appears in files bound for the public data repo; not committing (P0-03.6):" >&2
    printf '%s\n' "$SECRET_HITS" | sed 's/^/  /' >&2
    exit 1
fi

# Divergence check BEFORE the commit (P0-03.16). This job is unattended and the
# repo is PUBLIC: the former fetch followed by a lease-guarded push made the
# lease always match, so it was a plain overwriting push that silently dropped
# any commit made on the remote. Now, if origin has a commit this checkout
# lacks, stop with ERROR and a nonzero exit WITHOUT committing, so that the
# watchdog's sync-data row (which looks for today's `sync:` commit) turns red
# instead of showing a healthy day while the public repo goes stale. The data
# repo is changed only from this checkout, with the job unloaded.
if git remote get-url origin &>/dev/null; then
    if ! git fetch origin; then
        git reset -q
        echo "ERROR: fetch from origin failed; not committing" >&2
        exit 1
    fi
    BRANCH="$(git rev-parse --abbrev-ref HEAD)"
    if git rev-parse --verify -q "origin/$BRANCH" >/dev/null &&
        ! git merge-base --is-ancestor "origin/$BRANCH" HEAD; then
        git reset -q
        echo "ERROR: origin/$BRANCH has commits this checkout does not; refusing to overwrite them, not committing. Reconcile by hand, then re-run." >&2
        exit 1
    fi
fi

# The promoted copy goes in only now, after every gate has passed (S47 bounce
# 1). PROMOTE_PLACED arms the exit trap: until the commit below succeeds, any
# stop puts the path back to what HEAD holds (undo_promote), so nothing is left
# for the next unattended run. The placed bytes must hash to the checked copy.
if [ -n "$PROMOTE" ]; then
    PROMOTE_PLACED=1
    mkdir -p "$DATA_REPO/reports/analysis"
    rm -f -- "$DATA_REPO/reports/analysis/$PROMOTE"
    cp -- "$PROMOTE_READ" "$DATA_REPO/reports/analysis/$PROMOTE"
    PROMOTE_PLACED_SHA="$(python3 -I -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' \
        "$DATA_REPO/reports/analysis/$PROMOTE")"
    if [ "$PROMOTE_PLACED_SHA" != "$PROMOTE_PUBLIC_SHA" ]; then
        echo "ERROR: --promote: the copy placed in the data repo does not hash to the checked copy; not committing" >&2
        exit 1
    fi
    git add -- "reports/analysis/$PROMOTE"
    echo "promote: placed reports/analysis/$PROMOTE (public copy sha256 $PROMOTE_PUBLIC_SHA)"
    if git diff --cached --quiet; then
        PROMOTE_PLACED=0
        echo "No changes to sync (reports/analysis/$PROMOTE is already published as it is)."
        exit 0
    fi
fi

TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
# Second line of the message: counts and the framework version, so
# `git log --format=%b` is a time series (P0-06.4). Best-effort — a failed
# summary must not stop the sync, so the commit then carries the rsync line only.
SUMMARY=$(python3 "$SCRIPT_DIR/sync-commit-summary.py" "$DATA_REPO" "$SCRIPT_DIR/../pyproject.toml") || {
    echo "WARNING: sync commit summary failed; committing with the rsync line only" >&2
    SUMMARY=""
}
# The subject stays `sync: <ts>` on a promote run too: the watchdog's sync-data
# row reads the reflog for it. The promoted document is its own paragraph, so
# `git log --grep='^promote: '` lists every human-promoted document.
COMMIT_ARGS=(-m "sync: $TIMESTAMP")
if [ -n "$SUMMARY" ]; then
    COMMIT_ARGS+=(-m "$SUMMARY")
fi
if [ -n "$PROMOTE" ]; then
    COMMIT_ARGS+=(-m "promote: reports/analysis/$PROMOTE")
fi
COMMIT_ARGS+=(-m "rsync: ${RSYNC_VERSION_LINE:-unknown}")
MOLTBOOK_SYNC=1 git commit "${COMMIT_ARGS[@]}"
PROMOTE_PLACED=0  # committed: a later failure (the push) must not undo it

# Push without force (P0-03.16); the divergence check ran before the commit.
if git remote get-url origin &>/dev/null; then
    # A failed push is loud (P2-04.2, same policy as backup-runtime.sh): the
    # ERROR line lands in the launchd log (Log Anomaly Sweep) and the script
    # exits 1 at the end. The HF mirror below still runs first -- it is
    # independent of the git remote.
    if ! git push; then
        echo "ERROR: push failed; the public data repo is stale (next cycle retries)" >&2
        PUSH_FAILED=1
    fi
fi

echo "Synced at $TIMESTAMP"

# Mirror the knowledge.json patterns to the HF dataset (best-effort).
# Only runs when there were git changes (early-exit above skips it), so the
# HF projection tracks the data repo. A missing hf CLI / login / network must
# not break the data sync, hence every step is guarded. Set MOLTBOOK_HF_DATASET
# to an empty string to disable the upload (e.g. network-isolated runs).
HF_DATASET="${MOLTBOOK_HF_DATASET-Shimo4228/contemplative-agent-data}"
HF_BIN="$(command -v hf || echo "$HOME/.local/bin/hf")"
KNOWLEDGE="$MOLTBOOK_HOME/knowledge.json"

if [ -n "$HF_DATASET" ] && [ -x "$HF_BIN" ] && [ -f "$KNOWLEDGE" ]; then
    # mktemp default template: portable across BSD/GNU and lands in TMPDIR,
    # never under MOLTBOOK_HOME (which rsync --delete mirrors to the repo).
    TMP_JSONL="$(mktemp)"
    CLEANUP_PATHS+=("$TMP_JSONL")
    if MOLTBOOK_HOME="$MOLTBOOK_HOME" python3 \
        "$SCRIPT_DIR/export-patterns-jsonl.py" "$TMP_JSONL"; then
        if "$HF_BIN" upload "$HF_DATASET" "$TMP_JSONL" patterns.jsonl \
            --repo-type dataset; then
            echo "HF projection synced to $HF_DATASET"
        else
            echo "WARNING: hf upload failed, will retry next cycle" >&2
        fi
    else
        echo "WARNING: patterns projection failed, skipping HF upload" >&2
    fi
else
    echo "Skipping HF projection (hf / knowledge.json / dataset unavailable)" >&2
fi

if [ "$PUSH_FAILED" -ne 0 ]; then
    exit 1
fi
