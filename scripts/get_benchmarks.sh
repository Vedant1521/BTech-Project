#!/usr/bin/env bash
# Download the pinned benchmarks into a folder next to this repository (about 64 MB).
#
#     scripts/get_benchmarks.sh [folder]        default: ../<name of this folder>-benchmarks
#
# Only their tools, data and tasks are fetched, not the recorded runs. All three are MIT licensed.
# If you choose another folder, set BENCHMARKS_DIR to it when you run the code.
set -euo pipefail

repository="$(cd "$(dirname "$0")/.." && pwd)"
target="${1:-${BENCHMARKS_DIR:-$repository-benchmarks}}"

get() { # folder, GitHub name, commit, paths to fetch
  local folder="$target/$1" source="https://github.com/$2.git" commit="$3"
  shift 3
  if [ -d "$folder/.git" ] && [ "$(git -C "$folder" rev-parse HEAD 2>/dev/null)" = "$commit" ]; then
    echo "$folder is already there"
    return
  fi
  mkdir -p "$folder"
  git -C "$folder" init -q
  git -C "$folder" sparse-checkout set --no-cone "$@"
  git -C "$folder" fetch -q --depth 1 --filter=blob:none "$source" "$commit"
  git -C "$folder" config remote.origin.url "$source"
  git -C "$folder" config remote.origin.promisor true
  git -C "$folder" config remote.origin.partialclonefilter blob:none
  git -C "$folder" checkout -q --detach "$commit"
  echo "$folder is ready"
}

get tau2-bench sierra-research/tau2-bench 9daa383b5fe51615248e320759c86a9e100ba5fa \
  /LICENSE /README.md /pyproject.toml /src/tau2/ '!/src/tau2/voice/' \
  /data/tau2/domains/retail/ /data/tau2/domains/airline/
get WorkBench olly-styles/WorkBench 49c7dfd00c03d384ec59ea57374f50b766aa5613 \
  '/*' '!/data/results/' '!/data/figures/' '!/data/plots/' '!/retro/'
get agentdojo ethz-spylab/agentdojo 089ed468cf3ed0322acc66b0211f26d9d90dbf60 \
  '/*' '!/runs/' '!/docs/' '!/notebooks/'
