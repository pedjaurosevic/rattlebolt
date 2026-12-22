#!/usr/bin/env bash
# Build and formally verify RattleBolt Layer 1 (Rattle + AnTT) on po-master,
# then install the static x86-64 binary into rattlebolt/bin/.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
TOOLCHAIN_ENV="${RATTLE_TOOLCHAIN_ENV:-$HOME/hand-rattle/_tools/env.sh}"
if [[ ! -f "$TOOLCHAIN_ENV" ]]; then
  echo "Missing Rattle toolchain env at $TOOLCHAIN_ENV" >&2
  exit 1
fi

# shellcheck source=/dev/null
source "$TOOLCHAIN_ENV"

cd "$ROOT/kernel"
bazel --batch --output_user_root="$ROOT/.bazel-cache" build --jobs=2 //logic:gate_logic //cli:rattlebolt_kernel

BIN="$ROOT/kernel/bazel-bin/cli/rattlebolt_kernel"
test -x "$BIN"
mkdir -p "$ROOT/rattlebolt/bin"
cp -f "$BIN" "$ROOT/rattlebolt/bin/rattlebolt-kernel-linux-x86_64"
chmod +x "$ROOT/rattlebolt/bin/rattlebolt-kernel-linux-x86_64"
echo "Verified and installed: $ROOT/rattlebolt/bin/rattlebolt-kernel-linux-x86_64"
