#!/usr/bin/env bash
#
# build.sh - the single entry point for building SimulationOS.
#
#   ./build.sh
#
# This is the ONE build engine. Local developers, CI and the release pipeline
# all call this same script, so a local build and a CI build cannot drift.
#
# It does not itself know how to build an ISO. It works out *where* the build
# can legally happen and then runs scripts/build-iso.sh there:
#
#   Arch Linux x86_64      -> run natively
#   any other Linux/macOS  -> run inside an x86_64 Arch container
#
# SimulationOS targets x86_64. On an arm64 host the container is forced to
# linux/amd64 so we can never silently emit an arm64 ISO.
#
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE="${SIMOS_BUILDER_IMAGE:-docker.io/archlinux:latest}"
TARGET_ARCH="x86_64"

CLEAN=0
NO_CACHE=0
VERBOSE=0
FORCE_NATIVE=0
FORCE_CONTAINER=0
VALIDATE_ONLY=0

red()   { printf '\033[31m%s\033[0m\n' "$*" >&2; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
info()  { printf '\033[36m==>\033[0m %s\n' "$*"; }
die()   { red "ERROR: $*"; exit 1; }

usage() {
    cat <<'EOF'
usage: ./build.sh [options]

  --clean          remove work/ and out/ before building
  --no-cache       do not reuse the host pacman package cache
  --validate       run static validation only, then stop
  --native         force a native build (fails unless Arch x86_64 + root)
  --container      force a containerised build even on Arch
  --verbose        verbose build output
  -h, --help       this message

Environment:
  SIMOS_BUILDER_IMAGE   builder image        (default docker.io/archlinux:latest)
  SIMOS_MIRRORLIST      a pacman mirrorlist for [core], [extra] and [multilib]
                        in the builder (default: the image's own). Pass
                        /etc/pacman.d/mirrorlist on Arch to download from the
                        mirrors this machine already uses; containerised only
  SIMOS_CONTAINER       container runtime    (default: a runtime that can mount,
                        e.g. "docker" or "sudo podman"; rootless podman cannot)
  SIMOS_WORK_DIR        work directory       (default ./work)
  SIMOS_OUT_DIR         output directory     (default ./out)
  SOURCE_DATE_EPOCH     reproducible build: fixes timestamps and the version
                        (default: now). Natively: sudo SOURCE_DATE_EPOCH=... ./build.sh

Output (<version> is YYYY.MM.DD+g<commit>, e.g. 2026.12.06+g1a2b3c4, plus
".dirty" with uncommitted changes; only a release is plain YYYY.MM.DD):
  out/simulationos-<version>-x86_64.iso  (+ .sha256, build-info.json, build.log)
  out/simulationos-<version>-x86_64.iso.spdx.json      SBOM (SPDX 2.3)
  out/simulationos-<version>-x86_64.iso.packages.txt   every package and version
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --clean)     CLEAN=1 ;;
        --no-cache)  NO_CACHE=1 ;;
        --validate)  VALIDATE_ONLY=1 ;;
        --native)    FORCE_NATIVE=1 ;;
        --container) FORCE_CONTAINER=1 ;;
        --verbose)   VERBOSE=1 ;;
        -h|--help)   usage; exit 0 ;;
        *)           die "unknown option: $1 (try --help)" ;;
    esac
    shift
done

HOST_OS="$(uname -s)"
HOST_ARCH="$(uname -m)"

# ----------------------------------------------------------------- validation
# Static validation runs on the host: it is pure bash and needs no pacman, so
# there is no reason to spin up a container to be told the profile is broken.
info "Validating profile"
"$REPO/scripts/validate-profile.sh" || die "profile validation failed"
if [ "$VALIDATE_ONLY" -eq 1 ]; then
    green "Validation only (--validate); stopping here."
    exit 0
fi

# ------------------------------------------------------------- where to build
is_native_capable() {
    [ "$HOST_OS" = "Linux" ] || return 1
    [ "$HOST_ARCH" = "$TARGET_ARCH" ] || return 1
    command -v mkarchiso >/dev/null 2>&1 || return 1
    return 0
}

MODE="container"
if [ "$FORCE_NATIVE" -eq 1 ]; then
    MODE="native"
elif [ "$FORCE_CONTAINER" -eq 1 ]; then
    MODE="container"
elif is_native_capable; then
    MODE="native"
fi

printf '\n'
info "Host:    $HOST_OS $HOST_ARCH"
info "Target:  linux $TARGET_ARCH"
info "Builder: $MODE"
printf '\n'

# ---------------------------------------------------------------- clean first
if [ "$CLEAN" -eq 1 ]; then
    "$REPO/scripts/clean-build.sh"
fi

# -------------------------------------------------------------- native build
if [ "$MODE" = "native" ]; then
    is_native_capable || die "--native requested but this host cannot build natively
       (need Linux $TARGET_ARCH with mkarchiso installed; this is $HOST_OS $HOST_ARCH)."
    [ "$(id -u)" -eq 0 ] || die "a native build must run as root. Try: sudo ./build.sh"
    unset SIMOS_BUILDER_IMAGE SIMOS_BUILDER_DIGEST    # no image is used natively
    exec "$REPO/scripts/build-iso.sh"
fi

# ----------------------------------------------------------- container build
# pacstrap bind-mounts /dev inside the chroot, which needs real CAP_SYS_ADMIN
# on the host. A ROOTLESS podman cannot provide that even with --privileged:
#   mount: .../airootfs/dev: permission denied
#   ==> ERROR: failed to setup chroot
# GitHub's ubuntu-latest ships rootless podman alongside a rootful docker, so
# the runtime is chosen by capability, not by name order.
RUNTIME=()
if [ -n "${SIMOS_CONTAINER:-}" ]; then
    # Explicit override: honour it verbatim, including "sudo podman".
    read -r -a RUNTIME <<<"$SIMOS_CONTAINER"
else
    if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
        RUNTIME=(docker)
    elif command -v podman >/dev/null 2>&1; then
        if [ "$(podman info --format '{{.Host.Security.Rootless}}' 2>/dev/null)" = "true" ]; then
            if [ "$(id -u)" -eq 0 ]; then
                RUNTIME=(podman)
            elif sudo -n true 2>/dev/null; then
                info "podman is rootless; using 'sudo podman' so pacstrap can mount /dev"
                RUNTIME=(sudo podman)
            else
                die "podman here is ROOTLESS and docker is unavailable.
       pacstrap must bind-mount /dev inside the chroot, which rootless
       containers cannot do even with --privileged. Either:
         - install/start docker, or
         - run: sudo ./build.sh, or
         - set SIMOS_CONTAINER='sudo podman'"
            fi
        else
            RUNTIME=(podman)
        fi
    fi
fi

[ "${#RUNTIME[@]}" -gt 0 ] || die "no usable container runtime found. Install docker or podman,
       or build on an Arch Linux $TARGET_ARCH host and use --native."

"${RUNTIME[@]}" info >/dev/null 2>&1 \
    || die "${RUNTIME[*]} is installed but not responding. Start it and retry."

EMULATED=0
if [ "$HOST_ARCH" != "$TARGET_ARCH" ]; then
    EMULATED=1
    red "NOTE: host is $HOST_ARCH but the target is $TARGET_ARCH."
    red "      The builder runs under emulation, which is CORRECT but SLOW."
    red "      A native x86_64 machine will be dramatically faster."
    printf '\n'
fi

CACHE_ARGS=()
if [ "$NO_CACHE" -eq 0 ]; then
    CACHE_DIR="$REPO/.cache/pacman"
    mkdir -p "$CACHE_DIR"
    CACHE_ARGS=(-v "$CACHE_DIR:/var/cache/pacman/pkg")
    info "Reusing package cache at .cache/pacman (use --no-cache to disable)"
fi

# mkarchiso needs loop devices, mount and squashfs; those require elevated
# container privileges. This is the same model CachyOS uses in its CI.
# In a git worktree, .git is a file naming the main repository's .git by its
# absolute path, which does not exist in the container: git then fails and
# build-info.json cannot say which commit was built. Mount that directory at
# the same path, read-only.
GIT_ARGS=()
if [ -f "$REPO/.git" ]; then
    GIT_COMMON="$(git -C "$REPO" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" \
        || die "$REPO/.git is a worktree link, but git cannot resolve it"
    GIT_ARGS=(-v "$GIT_COMMON:$GIT_COMMON:ro")
    info "Building from a git worktree; mounting $GIT_COMMON read-only"
fi

# The image's mirrorlist names the global CDN, which can be far slower than a
# nearby mirror (measured: 0.15 MB/s against 2.5 MB/s on the same line). A
# list of the builder's own choosing is mounted read-only; packages are
# still verified against the keyring, so a mirror cannot change what is
# installed, only how fast it arrives.
MIRROR_ARGS=()
if [ -n "${SIMOS_MIRRORLIST:-}" ]; then
    [ -f "$SIMOS_MIRRORLIST" ] && [ -r "$SIMOS_MIRRORLIST" ] \
        || die "SIMOS_MIRRORLIST=$SIMOS_MIRRORLIST is not a readable file"
    grep -qE '^[[:space:]]*Server[[:space:]]*=[[:space:]]*https?://' "$SIMOS_MIRRORLIST" \
        || die "SIMOS_MIRRORLIST=$SIMOS_MIRRORLIST has no 'Server = http(s)://...' line"
    MIRROR_ARGS=(-v "$(realpath "$SIMOS_MIRRORLIST"):/etc/pacman.d/mirrorlist:ro")
    info "Using the mirrors in $SIMOS_MIRRORLIST ($(grep -cE '^[[:space:]]*Server' "$SIMOS_MIRRORLIST") servers)"
fi

# Record the exact builder image in build-info.json: a tag such as
# archlinux:latest names a different image every week, a digest does not.
if ! "${RUNTIME[@]}" image inspect "$IMAGE" >/dev/null 2>&1; then
    info "Pulling $IMAGE"
    "${RUNTIME[@]}" pull --platform linux/amd64 "$IMAGE" >/dev/null || die "could not pull $IMAGE"
fi
IMAGE_DIGEST="$("${RUNTIME[@]}" image inspect --format '{{index .RepoDigests 0}}' "$IMAGE" 2>/dev/null || true)"

info "Starting ${RUNTIME[*]} builder ($IMAGE, platform linux/amd64)"
exec "${RUNTIME[@]}" run --rm -i \
    --platform linux/amd64 \
    --privileged \
    -v "$REPO:/simulationos" \
    "${CACHE_ARGS[@]}" \
    "${GIT_ARGS[@]}" \
    "${MIRROR_ARGS[@]}" \
    -w /simulationos \
    -e "SIMOS_VERBOSE=$VERBOSE" \
    -e "SIMOS_EMULATED=$EMULATED" \
    -e "SIMOS_WORK_DIR=/var/tmp/simulationos-work" \
    -e "SIMOS_OUT_DIR=/simulationos/out" \
    -e "SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-}" \
    -e "SIMOS_RELEASE_VERSION=${SIMOS_RELEASE_VERSION:-}" \
    -e "SIMOS_BUILDER_IMAGE=$IMAGE" \
    -e "SIMOS_BUILDER_DIGEST=${IMAGE_DIGEST:-unknown}" \
    "$IMAGE" \
    bash -euo pipefail -c '
        printf "\033[36m==>\033[0m builder arch: $(uname -m)\n"
        [ "$(uname -m)" = "x86_64" ] || { echo "ERROR: builder is not x86_64"; exit 1; }

        # pacman >=7 sandboxes downloads with seccomp and an unprivileged
        # user. Under qemu-user emulation that syscall filter fails outright:
        #   error restricting syscalls via seccomp: 22!   (EINVAL)
        # It must be disabled BEFORE the first pacman call, and only for this
        # throwaway builder. Signature verification is untouched and the
        # committed pacman.conf is never modified - validate-profile.sh fails
        # if DisableSandbox ever appears in a committed config.
        if [ "${SIMOS_EMULATED:-0}" = "1" ]; then
            printf "\033[33m==>\033[0m Emulated builder: disabling the pacman sandbox (this container only)\n"
            grep -q "^DisableSandbox" /etc/pacman.conf \
                || sed -i "0,/^\[options\]/s//[options]\nDisableSandbox/" /etc/pacman.conf
            SIMOS_PACMAN_CONF=/tmp/pacman.emulated.conf
            sed "0,/^\[options\]/s//[options]\nDisableSandbox/" \
                /simulationos/pacman.conf > "$SIMOS_PACMAN_CONF"
            export SIMOS_PACMAN_CONF
            # Belt and braces: the conf setting is not always honoured for
            # pacman calls made here, so pass the flag explicitly too.
            PACFLAGS="--disable-sandbox"
        fi
        PACFLAGS="${PACFLAGS:-}"

        printf "\033[36m==>\033[0m Refreshing keyring and installing archiso\n"
        pacman $PACFLAGS -Sy --noconfirm --needed archlinux-keyring >/dev/null
        pacman $PACFLAGS -S  --noconfirm --needed archiso git python >/dev/null

        # Without this, git refuses to read the bind-mounted repo ("dubious
        # ownership") and build-info.json records git_commit: unknown, which
        # defeats the point of build provenance.
        git config --global --add safe.directory /simulationos

        printf "\033[36m==>\033[0m Trusting the CachyOS signing key\n"
        pacman-key --init >/dev/null 2>&1 || true
        pacman-key --populate archlinux >/dev/null 2>&1 || true
        pacman-key --recv-keys F3B607488DB35A47 --keyserver keyserver.ubuntu.com >/dev/null 2>&1 \
            || { echo "ERROR: could not fetch the CachyOS signing key"; exit 1; }
        pacman-key --lsign-key F3B607488DB35A47 >/dev/null 2>&1

        # Install the keyring through the profile pacman.conf so there is no
        # hardcoded package-version URL to go stale.
        pacman $PACFLAGS -Sy --noconfirm --needed --config "${SIMOS_PACMAN_CONF:-/simulationos/pacman.conf}" \
            cachyos-keyring cachyos-mirrorlist >/dev/null \
            || { echo "ERROR: could not install cachyos-keyring"; exit 1; }
        pacman-key --populate cachyos >/dev/null 2>&1 || true

        exec /simulationos/scripts/build-iso.sh
    '
