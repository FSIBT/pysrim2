#!/bin/sh
# Run the benchmark in one set-up. Results go to results/<os>-<arch>/<label>.json
# (the host's OS and CPU, e.g. linux-x86_64 or darwin-arm64).
#   ./run.sh host                 # host wine (Linux)
#   ./run.sh image-main           # ghcr.io/fsibt/pysrim2:main (linux/amd64, classic wine)
#   ./run.sh wow64-amd64          # pysrim2-bench:wow64-amd64 (build: see README.md)
#   ./run.sh arm64-box64          # pysrim2-bench:arm64-hangover, i386 via Box64 (default)
#   ./run.sh arm64-fex            # pysrim2-bench:arm64-hangover, i386 via FEX
# Extra arguments go to bench.py, e.g. --cases boron200 --repeat 1
set -eu
here=$(cd "$(dirname "$0")" && pwd)
label=$1
shift
rt=${RUNTIME:-$(command -v podman >/dev/null 2>&1 && echo podman || echo docker)}
out=results/$(uname -s | tr "[:upper:]" "[:lower:]")-$(uname -m)
mkdir -p "$here/$out"
chmod a+rwx "$here/$out"

in_image() {
    image=$1
    platform=$2
    shift 2
    extra=""
    [ "$rt" = podman ] && extra="--userns=keep-id:uid=1000,gid=1000"
    if [ "$rt" = docker ] && [ -f "$here/../srim/data/seccomp-docker.json" ]; then
        extra="$extra --security-opt seccomp=$here/../srim/data/seccomp-docker.json"
    fi
    # shellcheck disable=SC2086
    "$rt" run --rm --init --platform "$platform" $extra "$@" \
        -v "$here:/bench:Z" -w /bench "$image" \
        python /bench/bench.py "$label" --out "/bench/$out" $ARGS
}

ARGS="$*"
case $label in
    host) cd "$here" && uv run python bench.py host --out "$out" "$@" ;;
    image-main) in_image ghcr.io/fsibt/pysrim2:main linux/amd64 --entrypoint "" ;;
    wow64-amd64) in_image pysrim2-bench:wow64-amd64 linux/amd64 ;;
    arm64-box64) in_image pysrim2-bench:arm64-hangover linux/arm64 ;;
    arm64-fex) in_image pysrim2-bench:arm64-hangover linux/arm64 -e HODLL=libwow64fex.dll ;;
    *) echo "unknown label $label" >&2; exit 2 ;;
esac
