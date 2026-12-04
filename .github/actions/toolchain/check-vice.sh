#!/usr/bin/env bash
# check-vice.sh PREFIX
#
# Make the VICE installed under PREFIX ready to run headless: give it a log
# directory (VICE 3.10 crashes with signal 11 when it can't open its log file,
# and a fresh runner has none), check it starts, and check the C64 ROMs were
# installed with it.
set -euo pipefail

prefix=$1

mkdir -p "${XDG_STATE_HOME:-$HOME/.local/state}/vice"
"$prefix/bin/x64sc" --version
if ! compgen -G "$prefix/share/vice/C64/kernal*" > /dev/null; then
  echo "::error::VICE installed without the C64 ROMs (no $prefix/share/vice/C64/kernal*)" >&2
  exit 1
fi
