#!/usr/bin/env bash
# Remove an exposed secret from ALL git history. Read SECURITY.md first.
#
# ORDER MATTERS:  1) REVOKE the secret at the provider (rewriting history does not un-leak it).
#                 2) Run this script on a fresh mirror clone.   3) Force-push.   4) Everyone re-clones.
#
# The secret is read from the environment, never from argv, so it is not written to shell history or `ps`:
#     read -rs LEAKED_SECRET && export LEAKED_SECRET        # paste the old key, press Enter (nothing is echoed)
#     ./scripts/purge_secret_from_history.sh git@github.com:OWNER/REPO.git
set -euo pipefail

REMOTE="${1:?usage: purge_secret_from_history.sh <remote-url>}"
: "${LEAKED_SECRET:?export LEAKED_SECRET first (see header)}"
command -v git-filter-repo >/dev/null || { echo "pip install git-filter-repo"; exit 1; }

WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
umask 077
git clone --mirror "$REMOTE" "$WORK/repo.git"
cp -r "$WORK/repo.git" "./backup-before-purge-$(date +%Y%m%d%H%M%S).git"     # keep a backup until you verify

printf '%s==>REMOVED-SECRET\n' "$LEAKED_SECRET" > "$WORK/replacements.txt"
( cd "$WORK/repo.git" && git filter-repo --replace-text "$WORK/replacements.txt" --force )

# Verify: the old value must no longer appear anywhere in the rewritten history.
if ( cd "$WORK/repo.git" && git log --all -p | grep -qF -- "$LEAKED_SECRET" ); then
  echo "Secret still present in history. Do NOT push."; exit 1
fi
echo "Rewritten history is clean. To publish it (destructive):"
echo "  cd $WORK/repo.git && git push --force --mirror $REMOTE      # (run manually, after the trap is disabled or copy the dir)"
trap - EXIT
echo "Working copy kept at: $WORK/repo.git"
