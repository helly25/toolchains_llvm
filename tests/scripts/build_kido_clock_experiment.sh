#!/bin/bash
# Temporary fork-only experiment; no runtime release or catalog is published.
set -euo pipefail
mode="${1:?Expected released, stock or aligned}"
case "${mode}" in
released | stock | aligned) ;;
*) exit 2 ;;
esac
scripts_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
scratch="$(mktemp -d "${RUNNER_TEMP:?}/kido-source-experiment.XXXXXX")"
runtime="$(mktemp -d "${RUNNER_TEMP}/kido-runtime-experiment.XXXXXX")"
# This is private scratch, not a user's Go cache.
trap 'chmod -R u+w "${scratch}"; rm -rf "${scratch}"' EXIT

fetch() {
  local url="$1" checksum="$2" output="$3"
  curl --fail --location --silent --show-error --retry 3 --output "${output}" "${url}"
  printf '%s  %s\n' "${checksum}" "${output}" | sha256sum --check
}

fetch https://github.com/hermeticbuild/rules_kido/releases/download/runtime-v0.1.3/kido-runtime-linux-amd64.tar.gz \
  8577462d80d09c4b6cf09b43bae312b4cd0385e3b554e6cb1effd04611584db0 "${scratch}/runtime.tar.gz"
# Preserve all original license notices and source references in test artifacts.
tar -xzf "${scratch}/runtime.tar.gz" -C "${runtime}"
if [[ ${mode} != released ]]; then
  fetch https://github.com/kido-sh/kido/archive/737ca58f5c9df2cfbff96735f767528244cd9cb1.tar.gz \
    01e9b230114148309a62d7c1de22ea58208b825ddfd7ee8a1d46bf8c6bc20780 "${scratch}/source.tar.gz"
  fetch https://github.com/hermeticbuild/rules_kido/releases/download/v0.1.2/rules_kido-v0.1.2.tar.gz \
    8786aa9caa48c7c1dd1fa8f8b87cc070e39087a1162a34e613491bb4a35adfaa "${scratch}/rules.tar.gz"
  mkdir "${scratch}/source" "${scratch}/rules"
  tar -xzf "${scratch}/source.tar.gz" -C "${scratch}/source" --strip-components=1
  tar -xzf "${scratch}/rules.tar.gz" -C "${scratch}/rules" --strip-components=1
  for patch_name in tcg-clock copy-back reported-capacity disk-scan; do
    patch --batch --forward -p1 -d "${scratch}/source" -i "${scratch}/rules/runner/kido-${patch_name}.patch"
  done
  if [[ ${mode} == aligned ]]; then
    patch --batch --forward -p1 -d "${scratch}/source" -i "${scripts_dir}/kido-sleep-clock.patch"
    cp "${scripts_dir}/kido-sleep-clock.patch" "${runtime}/sources/kido-aligned-clock.patch"
  fi
  cd "${scratch}/source"
  export CGO_ENABLED=0 GOMAXPROCS=2 GOMEMLIMIT=2GiB GOTOOLCHAIN=go1.26.3
  export GOCACHE="${scratch}/go-cache" GOMODCACHE="${scratch}/go-modules"
  go version
  go test -p 2 ./internal/runtime -run '^TestLinuxQEMUAccelConfig$' -count=1
  go build -p 2 -trimpath -ldflags='-s -w -X main.version=0.6.0' -o "${runtime}/kido" ./cmd/kido
  go version -m "${runtime}/kido"
fi
"${runtime}/kido" --version
printf 'KIDO_EXPERIMENT_RUNTIME=%s\n' "${runtime}" >>"${GITHUB_ENV:?}"
