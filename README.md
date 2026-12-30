# LightCode

A tiny, low-RAM terminal coding agent for OpenAI-compatible APIs, with a Textual TUI.

LightCode reads and edits files, searches a workspace, and runs shell commands through a
model-driven tool loop. It can also run as a plain line REPL or one-shot command.

The repository, Python package, and compatibility command remain `tinycode`; the app is branded
LightCode.

## Features

- Textual TUI with streaming responses and double-`esc` interruption; reasoning is hidden by default.
- Edit mode with file/search/shell tools, or chat mode with write and shell tools disabled.
- Professional tool cards showing commands and output, search results, edit diffs, and writes.
- Optional outside-workspace file access with a permission dialog for each request.
- Mouse-drag text selection copies automatically; `ctrl+c` also copies the current selection.
- Workspace-scoped sessions with resume, rename, and per-session provider/model/mode.
- Automatic history compaction: older turns are summarized when the context budget fills.
- Cached update checks against GitHub, with an update badge and `/update` command.
- Provider presets for NVIDIA NIM, Token Harbor, DeepSeek, OpenAI, OpenRouter, Ollama, and LM Studio.
- Provider and model pickers, API-key entry, and optional MCP tool servers.
- Plain REPL and one-shot modes for scripts or minimal terminals.
- Generated block logo, themes, tips, and a well-earned Friday easter egg.

## Requirements

- Python 3.10 or newer.
- Linux or macOS. Native Windows is not supported; use WSL2 on 64-bit Windows.
- Network access for remote providers; local providers such as Ollama and LM Studio work offline.
- 32-bit Linux uses the pure-Python `ddgr` search backend; setup skips the optional DDG MCP package there.

## Install

```sh
git clone https://github.com/adamstrolest/tinycode.git
cd tinycode
./setup.sh
```

The setup script:

- creates a virtual environment at `~/.lightcode/.venv`,
- installs dependencies and the `tinycode` package in editable mode,
- adds or updates `alias lightcode='<venv>/bin/tinycode'` in your shell profile,
- writes `~/.config/tinycode/config.json` if it does not exist.

Reload your shell after setup:

```sh
source ~/.zshrc   # or ~/.bashrc, depending on your shell
lightcode
```

Useful setup flags:

```sh
./setup.sh --link       # also symlink the `tinycode` command into ~/.local/bin
./setup.sh --no-alias   # skip the lightcode alias
./setup.sh --no-init    # do not write the default config
./setup.sh --32bit      # use ddgr backend instead of optional DDG package
./setup.sh --search     # force-install the optional DDG package
```

Without the alias or symlink, run `~/.lightcode/.venv/bin/tinycode` directly. The `PYTHON`, `VENV`, and
`PROFILE` environment variables override setup defaults.

## 32-bit devices

32-bit Linux works with Python 3.10+. Setup detects 32-bit Python, installs the pure-Python
`ddgr` search tool instead of the optional `duckduckgo-mcp-server` package. On 32-bit Python the
bundled server is always selected and uses `ddgr` (even if an old external package is still
installed). The external MCP package is skipped because its MCP dependency chain pulls Rust-built
wheels that are not available for 32-bit Linux. If `ddgr` is unavailable, the bundled
standard-library HTML parser is still used. Use `--plain` on low-RAM machines:

```sh
./setup.sh --32bit
~/.lightcode/.venv/bin/tinycode --plain
```

If the CPU supports 64-bit (`grep -qw lm /proc/cpuinfo && echo yes`), installing a 64-bit Linux
distribution gives better performance and avoids the missing-wheel problem. 32-bit macOS is not
supported by current Python and macOS releases.

## Windows

Native Windows is not supported. `setup.sh` is Bash-only, the shell tool runs commands through
`cmd.exe`, and LightCode is built for Linux/macOS terminal behavior. On 64-bit Windows, use WSL2
with a Linux distribution. 32-bit Windows cannot run WSL2, so it is not a supported target.

## Quick start

```sh
lightcode                              # TUI (default)
lightcode --plain                      # line-based REPL
lightcode "fix the failing tests"      # one-shot task
lightcode --continue                   # resume the latest session for this workspace
lightcode --session <id|prefix>        # resume a specific session
lightcode --list-sessions              # list saved sessions and exit
lightcode --list-providers             # show provider presets and exit
lightcode --init-config                # write default settings and exit
lightcode --check-updates              # check GitHub for a newer commit and exit
lightcode --allow-outside              # permit outside files; ask before each access
```

On first launch, use `/provider` to choose a preset and paste an API key, or configure one with
command-line flags:

```sh
lightcode --provider "NVIDIA NIM"
lightcode --base-url https://api.example.com/v1 --model my-model --api-key "$API_KEY"
```

## Configuration

Settings are stored in `~/.config/tinycode/config.json` (respecting `XDG_CONFIG_HOME`) and are
written with mode `0600` because they may contain API keys.

Environment overrides:

| Variable | Purpose |
| --- | --- |
| `TINYCODE_BASE_URL` / `OPENAI_BASE_URL` | OpenAI-compatible API base URL |
| `TINYCODE_API_KEY` / `OPENAI_API_KEY` | API key |
| `TINYCODE_MODEL` | Model identifier |
| `TINYCODE_MAX_STEPS` | Maximum tool-call rounds per task |
| `TINYCODE_NO_STREAM` | Disable streaming when set |
| `TINYCODE_SHOW_REASONING` | Show model reasoning in the TUI |
| `TINYCODE_NO_UPDATE_CHECK` | Disable automatic update checks |
| `TINYCODE_UPDATE_CHECK_HOURS` | Hours between cached update checks (default 24) |
| `TINYCODE_GITHUB_TOKEN` | Optional GitHub token (or `GITHUB_TOKEN`) to raise API rate limits |

Provider presets live in the same config file. Use `/provider` and `/key` in the TUI, or
`--provider NAME` on the command line. `/models` fetches the endpoint's model list.

Outside-workspace file access is disabled by default. Toggle it in the TUI with `/outside`,
or pass `--allow-outside`. When enabled, the default `confirm_outside_root: true` setting asks
for permission before each outside access. Set it to `false` or pass `--no-confirm-outside` to
allow without prompting.

When the history exceeds `max_history_chars`, LightCode asks the model to summarize older turns
and keeps the recent conversation. Use `/compact` to force this, or set
`compact_history: false` to disable summarization and only drop old messages.

The TUI checks GitHub for newer commits at most once every `update_check_hours` (default 24) and
caches the result in `$XDG_CACHE_HOME/tinycode/update.json`. Set `check_updates: false`, pass
`--no-update-check`, or set `TINYCODE_NO_UPDATE_CHECK=1` to disable it. Use `/update` or
`--check-updates` to force a check. The checker compares a git checkout with `main`; installed
copies without `.git` show the latest commit but cannot determine the local version.

Model reasoning is hidden by default. Toggle it in the TUI with `/reasoning`, set
`show_reasoning: true`, or set `TINYCODE_SHOW_REASONING=1`.

## Sessions

Sessions are saved as JSON in `$XDG_DATA_HOME/tinycode/sessions` (falling back to
`~/.local/share/tinycode/sessions`), one file per workspace. Session files are written atomically
with `0600` permissions and are filtered by the resolved workspace root.

Sessions preserve the conversation, provider, model, and edit/chat mode. Resume the newest one
with `--continue`, pick one with `/sessions`, or use `--session` with an ID or unique prefix.

## Tools and safety

File tools operate inside the selected workspace root by default:

- `read_file`, `list_dir`, `grep`
- `write_file`, `edit_file`
- `run_shell`

With outside access enabled, file tools may resolve paths outside the workspace only after the
permission dialog approves the action and path. Symlinks that resolve outside the root also
require permission.

Edit mode enables all tools. Chat mode is read-only and denies write and shell tools. Shell
commands run with the workspace as their working directory but are not sandboxed, so review
commands before running them and use chat mode when you only want analysis.

## MCP

LightCode can launch MCP stdio servers and expose their tools to the model. A DuckDuckGo search
server is configured by default. The optional `duckduckgo-mcp-server[browser]` package adds an
external implementation. When it is absent, the bundled server uses `ddgr` if installed, then
falls back to its standard-library HTML parser. Setup skips the external package on 32-bit Python
because its MCP dependency chain needs Rust-built wheels.

Set `TINYCODE_DDG_BACKEND=ddgr` to require `ddgr`, or `TINYCODE_DDG_BACKEND=stdlib` to force the
built-in parser.

Custom servers are listed under `mcp_servers` in the settings file:

```json
{
  "mcp_servers": [
    {
      "name": "my-server",
      "argv": ["my-mcp-server", "--stdio"],
      "env": {"MY_VAR": "value"}
    }
  ]
}
```

Tool names are sanitized and exposed as `server__tool`.

## TUI keys and commands

| Key | Action |
| --- | --- |
| `ctrl+o` | Toggle edit/chat mode |
| `ctrl+t` | Cycle themes |
| `ctrl+b` | Toggle the git sidebar |
| `ctrl+l` | New session |
| `ctrl+q` | Quit |
| `esc esc` | Interrupt the current run |
| mouse drag | Select text and copy it automatically |
| `ctrl+c` | Copy the current selection |

Commands: `/mode` `/chat` `/edit` `/theme [name]` `/reasoning` `/provider [name]` (alias `/connect`) `/key`
`/models` `/model [name]` `/git` `/outside [on|off|confirm on|off|status]` `/compact` `/update`
`/sessions` `/resume [id]` `/session` `/new` `/rename <title>` `/clear` `/reset`
`/settings` `/tip` `/joke` `/help` `/exit`

## Project layout

```text
tinycode/
├── setup.sh
├── pyproject.toml
├── README.md
├── LICENSE
└── tinycode/
    ├── cli.py          # CLI, plain REPL, one-shot mode
    ├── config.py       # settings and provider handling
    ├── providers.py    # built-in provider presets
    ├── client.py       # OpenAI-compatible HTTP/SSE client
    ├── agent.py        # model/tool loop and streaming events
    ├── tools.py        # file, search, and shell tools
    ├── sessions.py     # workspace-scoped session store
    ├── gitinfo.py      # git status for the sidebar
    ├── update.py       # cached GitHub update checks
    ├── mcp/            # MCP client, defaults, and fallback server
    └── tui/            # Textual app, screens, widgets, logo, themes, tips
```

## Development

```sh
python -m py_compile tinycode/*.py tinycode/tui/*.py tinycode/mcp/*.py
```

The project currently has no automated test suite. Please exercise changes in both TUI and plain
modes before submitting them.

## License

MIT. See [LICENSE](LICENSE).
