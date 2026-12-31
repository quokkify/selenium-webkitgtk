#!/bin/sh
# Tests ci/composition.sh: a content change must show up in its output, because
# a change it misses is never published, and a new version label must not.
# Usage: sh tests/composition.sh IMAGE   (the image must be present locally)
set -eu

if [ "$#" -ne 1 ]; then
  echo "usage: $0 IMAGE" >&2
  exit 2
fi
image=$1
root=$(cd -P -- "$(dirname -- "$0")/.." && pwd -P)
work=$(mktemp -d)
derived=$(basename "$work" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9\n' '-')-composition-test
trap 'rm -r "$work"; docker rmi --force "$derived" >/dev/null 2>&1 || true' EXIT
failures=0

# compose OUTPUT INSTRUCTIONS [BUILD OPTION...]: the composition of the image plus INSTRUCTIONS.
compose() {
  output=$1 instructions=$2
  shift 2
  printf 'FROM %s\n%s\n' "$image" "$instructions" | docker build --quiet --tag "$derived" "$@" - >/dev/null
  sh "$root/ci/composition.sh" "$derived" >"$output"
}

# as_root COMMAND: instructions that change nothing in the image but what COMMAND does.
as_root() {
  printf 'USER root\nRUN %s\nUSER webkit\n' "$1"
}

# files COMPOSITION: only the file listing, so the image history cannot hide a gap in it.
files() {
  sed -n '/^## files$/,$p' "$1"
}

check() {
  if [ "$2" = "$3" ]; then
    echo "ok   $1"
  else
    echo "FAIL $1"
    failures=$((failures + 1))
  fi
}

sh "$root/ci/composition.sh" "$image" >"$work/original"
files "$work/original" >"$work/original.files"

compose "$work/label" "" --label org.opencontainers.image.version=other
cmp -s "$work/original" "$work/label" && same=true || same=false
check "a new version label is not a change" "$same" true

compose "$work/run" "$(as_root 'chmod 0755 /tmp/.X11-unix')"
cmp -s "$work/original" "$work/run" && same=true || same=false
check "a RUN instruction outside /opt is a change" "$same" false

while IFS='|' read -r name command; do
  compose "$work/changed" "$(as_root "$command")"
  files "$work/changed" | cmp -s "$work/original.files" - && same=true || same=false
  check "$name is a change" "$same" false
done <<'CASES'
a removed file|rm /opt/profile/.config/user-dirs.dirs
an added file|touch /opt/webkitgtk/extra
other content|echo "# comment" >>/opt/webkitgtk/adapter.py
another mode|chmod 0755 /opt/webkitgtk/adapter.py
another owner|chown webkit /opt/webkitgtk/adapter.py
a removed directory|rmdir /opt/profile/Downloads
CASES

if [ "$failures" -gt 0 ]; then
  echo "composition: $failures failure(s)" >&2
  exit 1
fi
echo "composition: all passed"
