#!/usr/bin/env bash
# Set up the pinned PDK, an OSDI-capable ngspice and the compiled models.
#
#   scripts/setup-env.sh          # idempotent; re-run is cheap
#   source .cache/env.sh          # PDK_ROOT, PDK and PATH
#
# Pins: sim/pdk.json. Every download is sha256-checked. Needs python3 (>= 3.10),
# curl, tar; building ngspice also needs a C/C++ toolchain, make, bison, flex.
# The pinned openvaf-r is a linux x86-64 binary.
#
#   TRNG_PDK_ROOT=<dir>    put the PDK trees somewhere else (shared by worktrees)
#   TRNG_BUILD_NGSPICE=1   build the pinned ngspice even if PATH has a usable one
#   SETUP_JOBS=<n>         make -j for the ngspice build (default 2)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CACHE="$ROOT/.cache"
PDK_ROOT="${TRNG_PDK_ROOT:-$ROOT/pdks/ihp-open-pdk}"
mkdir -p "$CACHE/downloads" "$PDK_ROOT"
PDK_ROOT="$(cd "$PDK_ROOT" && pwd)"

die() { echo "setup-env: error: $*" >&2; exit 1; }
log() { echo "setup-env: $*"; }

pin() { # pin <dotted.key>
    python3 -I -c 'import functools, json, sys
v = functools.reduce(lambda d, k: d[k], sys.argv[2].split("."), json.load(open(sys.argv[1])))
print(" ".join(v) if isinstance(v, list) else v)' "$ROOT/sim/pdk.json" "$1"
}

fetch() { # fetch <url> <sha256> <dest>: nothing unverified is left at <dest>
    local url="$1" want="$2" dest="$3"
    if [[ -f "$dest" ]] && echo "$want  $dest" | sha256sum -c --status; then return 0; fi
    log "downloading $url"
    curl -fsSL --retry 3 -o "$dest.part" "$url" || die "download failed: $url"
    echo "$want  $dest.part" | sha256sum -c --status \
        || die "checksum mismatch for $url: expected $want, got $(sha256sum "$dest.part" | cut -d' ' -f1)"
    mv "$dest.part" "$dest"
}

for tool in python3 curl tar sha256sum; do
    command -v "$tool" >/dev/null || die "missing tool: $tool"
done

# 1. PDK: both trees from the one pinned tarball.
COMMIT="$(pin source.commit)"
VARIANT="$(pin default_variant)"
SIBLING="$(pin sibling)"
at_commit() { [[ -f "$PDK_ROOT/$1/.pdk-commit" && "$(cat "$PDK_ROOT/$1/.pdk-commit")" == "$COMMIT" ]]; }
if ! { at_commit "$VARIANT" && at_commit "$SIBLING"; }; then
    for tree in "$VARIANT" "$SIBLING"; do
        # Never delete a tree this script did not write.
        [[ ! -e "$PDK_ROOT/$tree" || -f "$PDK_ROOT/$tree/.pdk-commit" ]] \
            || die "$PDK_ROOT/$tree exists and was not installed by this script; move it or set TRNG_PDK_ROOT"
    done
    tarball="$CACHE/downloads/IHP-Open-PDK-$COMMIT.tar.gz"
    fetch "$(pin source.tarball_url)" "$(pin source.tarball_sha256)" "$tarball"
    stage="$(mktemp -d "$PDK_ROOT/.stage.XXXXXX")"
    trap 'rm -rf "$stage"' EXIT
    log "extracting $VARIANT and $SIBLING"
    tar -xzf "$tarball" -C "$stage" --strip-components=1 \
        "IHP-Open-PDK-$COMMIT/$VARIANT" "IHP-Open-PDK-$COMMIT/$SIBLING"
    for tree in "$VARIANT" "$SIBLING"; do
        echo "$COMMIT" >"$stage/$tree/.pdk-commit"
        rm -rf "${PDK_ROOT:?}/$tree"
        mv "$stage/$tree" "$PDK_ROOT/$tree"
    done
fi

# 2. ngspice: PATH's if new enough, else the pinned one built in this checkout.
FLOOR="$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["ngspice_min_major"])' "$ROOT/sim/toolchain.json")"
ng_major() { "$1" --version 2>/dev/null | sed -n 's/.*ngspice-\([0-9][0-9]*\).*/\1/p' | head -1; }
usable() { local m; [[ -n "$1" && -x "$1" ]] && m="$(ng_major "$1")" && [[ -n "$m" && "$m" -ge "$FLOOR" ]]; }
NG_VERSION="$(pin ngspice_source.version)"
NG_PREFIX="$CACHE/ngspice-$NG_VERSION"
NGSPICE="$(command -v ngspice || true)"
if [[ "${TRNG_BUILD_NGSPICE:-0}" == 1 ]] || ! usable "$NGSPICE"; then
    NGSPICE="$NG_PREFIX/bin/ngspice"
    if ! usable "$NGSPICE"; then
        tarball="$CACHE/downloads/ngspice-$NG_VERSION.tar.gz"
        fetch "$(pin ngspice_source.tarball_url)" "$(pin ngspice_source.tarball_sha256)" "$tarball"
        build="$CACHE/ngspice-build"
        mkdir -p "$build"
        tar -xzf "$tarball" -C "$build"
        log "building ngspice-$NG_VERSION (logs in $build)"
        ( cd "$build/ngspice-$NG_VERSION" \
            && ./configure --prefix="$NG_PREFIX" --with-x=no --with-readline=no \
                   --enable-xspice --enable-osdi --disable-debug >"$build/configure.log" 2>&1 \
            && nice make -j"${SETUP_JOBS:-2}" >"$build/make.log" 2>&1 \
            && make install >"$build/install.log" 2>&1 ) \
            || die "ngspice build failed; see $build/*.log"
    fi
fi
usable "$NGSPICE" || die "no ngspice >= $FLOOR at $NGSPICE"
log "ngspice-$(ng_major "$NGSPICE"): $NGSPICE"

# 3. OSDI models, always compiled here from the pinned Verilog-A.
TAG="$(pin openvaf.tag)"
OVA="$CACHE/openvaf-r-$TAG"
OSDI_DIR="$PDK_ROOT/$VARIANT/$(pin osdi_dir)"
read -r -a MODELS <<<"$(pin osdi)"
[[ ${#MODELS[@]} -gt 0 ]] || die "sim/pdk.json lists no OSDI models"
marker="$OSDI_DIR/.built-by"
built=1
[[ -f "$marker" && "$(cat "$marker")" == "$TAG $COMMIT" ]] || built=0
for m in "${MODELS[@]}"; do [[ -f "$OSDI_DIR/$m.osdi" ]] || built=0; done
if [[ $built -eq 0 ]]; then
    tarball="$CACHE/downloads/openvaf-r-$TAG.tar.gz"
    fetch "$(pin openvaf.tarball_url)" "$(pin openvaf.tarball_sha256)" "$tarball"
    mkdir -p "$OVA"
    tar -xzf "$tarball" -C "$OVA"
    rm -rf "${OSDI_DIR:?}"
    log "compiling Verilog-A models with openvaf-r $TAG"
    ( cd "$PDK_ROOT/$VARIANT/libs.tech/verilog-a" \
        && PATH="$OVA:$PATH" bash ./openvaf-compile-va.sh ) || die "OSDI build failed"
    echo "$TAG $COMMIT" >"$marker"
fi
for m in "${MODELS[@]}"; do
    [[ -f "$OSDI_DIR/$m.osdi" ]] || die "OSDI model not built: $m.osdi"
    deck="$(mktemp --suffix=.cir)"
    printf '* osdi load check\n.control\npre_osdi %s\ndevhelp\nquit\n.endc\n.end\n' "$OSDI_DIR/$m.osdi" >"$deck"
    out="$("$NGSPICE" -b "$deck" 2>&1)" || { rm -f "$deck"; die "ngspice failed loading $m.osdi: $out"; }
    rm -f "$deck"
    if grep -qiE "only supports OSDI|couldn't be loaded|undefined symbol|error" <<<"$out"; then
        die "ngspice cannot load $m.osdi: $out"
    fi
    log "OSDI ok: $m"
done

cat >"$CACHE/env.sh" <<EOT
# Generated by scripts/setup-env.sh -- do not edit.
export PDK_ROOT="$PDK_ROOT"
export PDK="$VARIANT"
export PATH="$(dirname "$NGSPICE"):\$PATH"
EOT
log "done. Next: source .cache/env.sh"
