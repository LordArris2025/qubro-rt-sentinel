#!/usr/bin/env bash
# sync.sh - one-command update for qubro-rt-sentinel
#
#   scripts/sync.sh                      commit everything with an auto message, then push
#   scripts/sync.sh "agent: add resmgr"  same, with your own commit message
#   scripts/sync.sh --pull               only pull the latest (use when you switch machine)
#   scripts/sync.sh --status             show what would be committed
#
# Safety: refuses to commit likely secrets (API keys, private keys, .env, license
# serials) and files over 5 MB. Add your OWN private strings to block (e.g. your
# license serial, e-mail) one per line in:  .git/sync-block-patterns
# That file lives inside .git, so it is never committed or pushed.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
BRANCH=$(git symbolic-ref --short HEAD)
REMOTE=${SYNC_REMOTE:-origin}
MAX_BYTES=$((5 * 1024 * 1024))

red()   { printf '\033[31m%s\033[0m\n' "$*"; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }

pull_latest() {
  if git ls-remote --exit-code --heads "$REMOTE" "$BRANCH" >/dev/null 2>&1; then
    git pull --rebase --autostash "$REMOTE" "$BRANCH" \
      || { red "pull failed (conflict?). Fix it, then run again."; exit 1; }
  else
    echo "remote branch '$BRANCH' not found yet; will create it on push."
  fi
}

case "${1:-}" in
  --pull)   pull_latest; green "up to date."; exit 0 ;;
  --status) git status --short; exit 0 ;;
esac

MSG=${1:-"update $(date '+%Y-%m-%d %H:%M')"}

pull_latest
git add -A

if git diff --cached --quiet; then
  echo "nothing new to commit."
else
  # --- 1. forbidden file names ---
  bad_names=$(git diff --cached --name-only --diff-filter=AM \
    | grep -E '(^|/)\.env(\.|$)|\.key$|\.pem$|\.kev$|id_rsa|\.p12$' || true)
  if [ -n "$bad_names" ]; then
    red "BLOCKED: these files should not be committed:"; echo "$bad_names"
    git reset -q; exit 1
  fi

  # --- 2. oversized files ---
  while IFS= read -r f; do
    [ -f "$f" ] || continue
    sz=$(wc -c < "$f")
    if [ "$sz" -gt "$MAX_BYTES" ]; then
      red "BLOCKED: $f is $((sz / 1024 / 1024)) MB (limit 5 MB)."; git reset -q; exit 1
    fi
  done < <(git diff --cached --name-only --diff-filter=AM)

  # --- 3. secret patterns in added lines ---
  added=$(git diff --cached -U0 --no-color | grep -E '^\+' | grep -vE '^\+\+\+' || true)
  hit=$(printf '%s\n' "$added" | grep -nE \
    -e 'AKIA[0-9A-Z]{16}' \
    -e '(^|[^A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}' \
    -e '-----BEGIN [A-Z ]*PRIVATE KEY-----' \
    || true)
  hit2=$(printf '%s\n' "$added" | grep -inE \
    -e '(api[_-]?key|secret|token|passwd|password)[[:space:]]*[=:][[:space:]]*["'\'']?[A-Za-z0-9_./+-]{16,}' \
    || true)
  hit=$(printf '%s\n%s' "$hit" "$hit2" | sed '/^$/d')
  if [ -n "$hit" ]; then
    red "BLOCKED: possible secret in staged changes:"; echo "$hit" | head -5
    echo "Remove it (use environment variables), then run again."
    git reset -q; exit 1
  fi

  # --- 4. your own private strings (never committed) ---
  BLOCKFILE=".git/sync-block-patterns"
  if [ -f "$BLOCKFILE" ]; then
    own=$(printf '%s\n' "$added" | grep -nF -f "$BLOCKFILE" || true)
    if [ -n "$own" ]; then
      red "BLOCKED: a private string from $BLOCKFILE is in the staged changes:"
      echo "$own" | head -5
      git reset -q; exit 1
    fi
  else
    echo "tip: create $BLOCKFILE with your license serial / e-mail (one per line) for extra protection."
  fi

  git commit -q -m "$MSG"
  green "committed: $MSG"
fi

git push "$REMOTE" "$BRANCH"
green "pushed to $REMOTE/$BRANCH"
git log -1 --stat --format='%h %s' | head -12
