#!/usr/bin/env bash
# fetch-vice.sh URL SHA256 WORKDIR
#
# Download the VICE release tarball from URL into WORKDIR, refuse it unless its
# SHA-256 is exactly SHA256, then unpack it there.  A tarball that fails the
# check is deleted before anything is unpacked, so CI's emulator is always the
# reference one.
set -euo pipefail

url=$1 sha256=$2 work=$3

mkdir -p "$work"
archive="$work/vice.tar.gz"
curl -sSfL --retry 3 -o "$archive" "$url"

actual=$(sha256sum "$archive" | cut -d' ' -f1)
if [[ "$actual" != "$sha256" ]]; then
  rm -f "$archive"
  echo "::error::VICE tarball checksum mismatch: $url has SHA-256 $actual, expected $sha256" >&2
  exit 1
fi

tar xzf "$archive" -C "$work"
rm -f "$archive"
