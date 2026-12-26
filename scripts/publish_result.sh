#!/bin/sh
# Puts a run file on the results branch, or writes the final verdict there.
#
#   REMOTE=<git url> CODE_HASH=<commit> scripts/publish_result.sh add <run file>
#   REMOTE=<git url> CODE_HASH=<commit> scripts/publish_result.sh final
#   REMOTE=<git url> CODE_HASH=<commit> scripts/publish_result.sh failed <what failed>
#
# `failed` leaves a small note (the time and the words given, no market data) so that a session which crashed or never
# got as far as a run file is still on the record.
#
# Safe when two runs overlap or a push races: every attempt starts from a fresh copy of the branch, adds its file,
# rebuilds the derived files and pushes without force. If the push loses the race, the attempt is repeated.
set -eu
mode=${1:?add or final}
SORTAQUANT=${SORTAQUANT:-"$(cd "$(dirname "$0")/.." && pwd)/.venv/bin/sortaquant"}
: "${REMOTE:?}" "${CODE_HASH:?}"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

attempt=1
while [ "$attempt" -le "${PUBLISH_ATTEMPTS:-8}" ]; do
  rm -rf "$work/r"
  if git ls-remote --exit-code --heads "$REMOTE" results >/dev/null 2>&1; then
    git clone --quiet --depth 1 --branch results "$REMOTE" "$work/r"
  else
    git init --quiet "$work/r"
    git -C "$work/r" checkout --quiet --orphan results
    git -C "$work/r" remote add origin "$REMOTE"
  fi
  git -C "$work/r" config user.name "sortaquant forward"
  git -C "$work/r" config user.email "41898282+github-actions[bot]@users.noreply.github.com"

  case "$mode" in
    add)
      "$SORTAQUANT" add "${2:?run file}" --results "$work/r" --code-hash "$CODE_HASH"
      message="session $(basename "$2" .json)"
      ;;
    final)
      "$SORTAQUANT" final --results "$work/r" --code-hash "$CODE_HASH"
      message="final verdict"
      ;;
    failed)
      at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
      folder="$work/r/failures/$(echo "$at" | cut -c1-4)/$(echo "$at" | cut -c6-7)/$(echo "$at" | cut -c9-10)"
      mkdir -p "$folder"
      file="$folder/$(echo "$at" | cut -c12-13)$(echo "$at" | cut -c15-16)$(echo "$at" | cut -c18-19).json"
      [ -e "$file" ] || printf '{"at_utc": "%s", "note": "%s"}\n' "$at" "$(echo "${2:?what failed}" | tr -d '"\\')" > "$file"
      message="failed session $at"
      ;;
    *) echo "unknown mode $mode" >&2; exit 2 ;;
  esac

  git -C "$work/r" add -A
  if git -C "$work/r" diff --cached --quiet; then
    echo "nothing to publish"
    exit 0
  fi
  git -C "$work/r" commit --quiet -m "$message"
  if git -C "$work/r" push --quiet origin results; then
    echo "published on attempt $attempt"
    [ "$mode" = final ] && cat "$work/r/FINAL.md"
    exit 0
  fi
  attempt=$((attempt + 1))
  sleep "$(( $(od -An -N1 -tu1 /dev/urandom) % 6 + ${PUBLISH_PAUSE:-2} ))"
done
echo "could not publish after $((attempt - 1)) attempts" >&2
exit 1
