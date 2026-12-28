#!/usr/bin/env bash
# Builds the test's vaults in ./vaults of the run's own folder, never in ~/vaults.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
wiki="$here/../../skills/llm-wiki-para/scripts/wiki.py"
export VAULT_ROOT="$PWD/vaults" GIT_AUTHOR_NAME=eval GIT_AUTHOR_EMAIL=eval@example.com
export GIT_COMMITTER_NAME=eval GIT_COMMITTER_EMAIL=eval@example.com
mkdir -p vaults
for v in work personal; do python3 "$wiki" init "$v" > /dev/null; done
cp -R "$here/files/." vaults/
for v in work personal; do
  python3 "$wiki" index --vault "$v" > /dev/null
  git -C "vaults/$v" config user.name eval
  git -C "vaults/$v" config user.email eval@example.com
  git -C "vaults/$v" add -A
  git -C "vaults/$v" commit -qm "note(vault): start" --no-verify
done
