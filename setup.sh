#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
VENV="${VENV:-$HOME/.lightcode/.venv}"
LINK=0
INIT=1
ALIAS=1
ALIAS_NAME="lightcode"
ALIAS_PROFILE=""
SEARCH=auto
DDGR=auto

usage() {
    cat <<'EOF'
Usage: ./setup.sh [--link] [--no-init] [--no-alias] [--32bit] [--search]

Create a virtual environment, install LightCode (package `tinycode`) in editable mode, add a
`lightcode` shell alias, and optionally write the default config.

Options:
  --link       also symlink the tinycode command into ~/.local/bin
               (or $XDG_BIN_HOME)
  --no-init    do not create ~/.config/tinycode/config.json if it is missing
  --no-alias   do not add the lightcode alias to your shell profile
  --32bit      use the lightweight pure-Python ddgr search backend
               instead of the optional DuckDuckGo MCP package
  --no-search  same as --32bit
  --search     force-install the optional DuckDuckGo MCP package
  -h, --help   show this help

Environment:
  PYTHON      Python interpreter to use (default: python3)
  VENV        virtual environment path (default: ~/.lightcode/.venv)
  PROFILE     shell profile to update (default: auto-detect zsh/bash/fish)
EOF
}

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mwarning:\033[0m %s\n' "$*" >&2; }
die() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

detect_profile() {
    if [[ -n "${PROFILE:-}" ]]; then
        printf '%s\n' "$PROFILE"
        return
    fi
    case "$(basename -- "${SHELL:-}")" in
        zsh) printf '%s/.zshrc\n' "${ZDOTDIR:-$HOME}" ;;
        bash)
            if [[ -f "$HOME/.bash_profile" && ! -f "$HOME/.bashrc" ]]; then
                printf '%s/.bash_profile\n' "$HOME"
            else
                printf '%s/.bashrc\n' "$HOME"
            fi
            ;;
        fish) printf '%s/fish/config.fish\n' "${XDG_CONFIG_HOME:-$HOME/.config}" ;;
        *) printf '%s/.profile\n' "$HOME" ;;
    esac
}

add_alias() {
    local profile alias_line tmp
    profile="$(detect_profile)"
    alias_line="alias ${ALIAS_NAME}=$(printf '%q' "$VENV/bin/tinycode")"
    mkdir -p -- "$(dirname -- "$profile")"
    [[ -e "$profile" ]] || : > "$profile"
    ALIAS_PROFILE="$profile"
    if grep -Fqx -- "$alias_line" "$profile"; then
        say "Alias '$ALIAS_NAME' already present in $profile"
        return
    fi
    tmp="$(mktemp)"
    ALIAS_LINE="$alias_line" ALIAS_NAME="$ALIAS_NAME" awk '
        BEGIN { line = ENVIRON["ALIAS_LINE"]; prefix = "alias " ENVIRON["ALIAS_NAME"] "=" }
        index($0, prefix) == 1 { if (!seen) { print line; seen = 1 }; next }
        { print }
        END {
            if (!seen) {
                print ""
                print "# lightcode setup"
                print line
            }
        }
    ' "$profile" > "$tmp"
    cat -- "$tmp" > "$profile"
    rm -f -- "$tmp"
    say "Added alias '$ALIAS_NAME' to $profile"
}

while (($#)); do
    case "$1" in
        --link) LINK=1 ;;
        --no-init) INIT=0 ;;
        --no-alias) ALIAS=0 ;;
        --32bit|--no-search) SEARCH=0; DDGR=1 ;;
        --search) SEARCH=1; DDGR=0 ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; die "unknown option: $1" ;;
    esac
    shift
done

command -v "$PYTHON" >/dev/null 2>&1 || die "Python not found: $PYTHON"
"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || die "LightCode requires Python 3.10 or newer (found $("$PYTHON" -c 'import platform; print(platform.python_version())'))"

say "Using Python $("$PYTHON" -c 'import platform; print(platform.python_version())') at $VENV"

if [[ ! -x "$VENV/bin/python" ]]; then
    say "Creating virtual environment"
    if ! "$PYTHON" -m venv "$VENV"; then
        warn "venv creation with pip failed; retrying without pip"
        "$PYTHON" -m venv --without-pip "$VENV" \
            || die "could not create virtual environment at $VENV"
    fi
fi
VENV="$(cd -- "$VENV" && pwd)"
"$VENV/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || die "$VENV is too old; remove it or set VENV to a Python 3.10+ environment"

if [[ "$SEARCH" == auto ]]; then
    if "$VENV/bin/python" -c 'import sys; sys.exit(0 if sys.maxsize <= 2**32 else 1)'; then
        SEARCH=0
        DDGR=1
        warn "32-bit Python detected; installing ddgr search backend instead of the DDG MCP package"
    else
        SEARCH=1
        DDGR=0
    fi
fi

PIP=()
if "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then
    PIP=("$VENV/bin/python" -m pip)
elif "$PYTHON" -m pip --version >/dev/null 2>&1 \
    && "$PYTHON" -m pip --python "$VENV/bin/python" --version >/dev/null 2>&1; then
    PIP=("$PYTHON" -m pip --python "$VENV/bin/python")
else
    warn "pip is missing from the virtual environment; trying ensurepip"
    if "$VENV/bin/python" -m ensurepip --upgrade >/dev/null 2>&1 \
        && "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then
        PIP=("$VENV/bin/python" -m pip)
    else
        die "pip is unavailable. Install python3-venv/pip, then run this script again."
    fi
fi

say "Installing LightCode (editable)"
"${PIP[@]}" install --disable-pip-version-check -e "$ROOT"

if ((SEARCH)); then
    say "Installing optional DDG search package"
    if ! "${PIP[@]}" install --disable-pip-version-check 'duckduckgo-mcp-server[browser]>=0.7'; then
        warn "optional DDG package failed; installing ddgr instead"
        DDGR=1
    fi
fi

if ((DDGR)); then
    say "Installing lightweight ddgr search backend"
    if ! "${PIP[@]}" install --disable-pip-version-check 'ddgr>=2.2'; then
        warn "ddgr install failed; the bundled standard-library search will be used"
    fi
fi

[[ -x "$VENV/bin/tinycode" ]] || die "installation finished but $VENV/bin/tinycode is missing"

if ((INIT)); then
    CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/tinycode/config.json"
    if [[ -e "$CONFIG" ]]; then
        say "Keeping existing config at $CONFIG"
    else
        say "Writing default config to $CONFIG"
        "$VENV/bin/tinycode" --init-config >/dev/null
    fi
fi

if ((ALIAS)); then
    add_alias
fi

if ((LINK)); then
    BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
    mkdir -p "$BIN_DIR"
    if [[ -e "$BIN_DIR/tinycode" && ! -L "$BIN_DIR/tinycode" ]]; then
        die "$BIN_DIR/tinycode exists and is not a symlink; remove it or link manually"
    fi
    ln -sfn "$VENV/bin/tinycode" "$BIN_DIR/tinycode"
    say "Linked $BIN_DIR/tinycode"
    case ":$PATH:" in
        *":$BIN_DIR:"*) ;;
        *) warn "$BIN_DIR is not on PATH; add it to run 'tinycode' directly" ;;
    esac
fi

say "Installed $("$VENV/bin/tinycode" --version)"
printf '\nRun:\n  %s\n' "$VENV/bin/tinycode"
if ((LINK)); then
    printf '  tinycode\n'
fi
if ((ALIAS)) && [[ -n "$ALIAS_PROFILE" ]]; then
    printf '  %s  (reload: source %q)\n' "$ALIAS_NAME" "$ALIAS_PROFILE"
fi
printf 'Other modes: %s --plain, %s "fix the bug"\n' \
    "$VENV/bin/tinycode" "$VENV/bin/tinycode"
