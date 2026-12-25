#!/usr/bin/env bash
# Download the pinned benchmarks into a folder next to this repository.
#
#     scripts/get_benchmarks.sh [folder]                    tools, data and tasks (about 64 MB)
#     scripts/get_benchmarks.sh --recorded-runs [folder]    what models did in them (about 195 MB)
#
# The folder is ../<name of this folder>-benchmarks by default. If you choose another one, set
# BENCHMARKS_DIR to it when you run the code. The recorded runs come from the same commits and go
# into <folder>/recorded-runs. All three benchmarks are MIT licensed.
set -euo pipefail

recorded=
if [ "${1:-}" = --recorded-runs ]; then recorded=yes; shift; fi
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

tau2=(sierra-research/tau2-bench 9daa383b5fe51615248e320759c86a9e100ba5fa)
workbench=(olly-styles/WorkBench 49c7dfd00c03d384ec59ea57374f50b766aa5613)
agentdojo=(ethz-spylab/agentdojo 089ed468cf3ed0322acc66b0211f26d9d90dbf60)

if [ -n "$recorded" ]; then
  target="$target/recorded-runs"
  # Only runs in which nobody attacks the agent, and only the domains that we use.
  get tau2-bench "${tau2[@]}" /LICENSE '/data/tau2/results/final/*_retail_*.json' '/data/tau2/results/final/*_airline_*.json'
  get WorkBench "${workbench[@]}" /LICENSE /data/results/
  get agentdojo "${agentdojo[@]}" /LICENSE '/runs/*/*/user_task_*/none/none.json'
  exit
fi

get tau2-bench "${tau2[@]}" \
  /LICENSE /README.md /pyproject.toml /src/tau2/ '!/src/tau2/voice/' \
  /data/tau2/domains/retail/ /data/tau2/domains/airline/
get WorkBench "${workbench[@]}" \
  '/*' '!/data/results/' '!/data/figures/' '!/data/plots/' '!/retro/'
get agentdojo "${agentdojo[@]}" \
  '/*' '!/runs/' '!/docs/' '!/notebooks/'
