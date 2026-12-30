<div align="center">

# LightCode

**A tiny, low-RAM terminal coding agent for OpenAI-compatible APIs.**

Edit files. Run commands. Search the web. Keep sessions. Generate themes.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square)](LICENSE)
[![TUI](https://img.shields.io/badge/TUI-Textual-4a5bd4?style=flat-square)](https://textual.textualize.io/)
[![Search](https://img.shields.io/badge/Search-ddgr%20%2B%20stdlib-f2e600?style=flat-square)](#mcp)
[![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20macOS%20%7C%20WSL2-c9c9d4?style=flat-square)](#requirements)

</div>

LightCode reads and edits files, searches a workspace, and runs shell commands through a
model-driven tool loop. It can run as a full Textual TUI, a plain line REPL, or a one-shot command.

> **Compatibility note:** the repository, Python package, config paths, environment variables, and
> compatibility command remain `tinycode`. The app is branded **LightCode**, and setup adds the
> `lightcode` alias.

## Quick start

```sh
git clone https://github.com/adamstrolest/tinycode.git
cd tinycode
./setup.sh
source ~/.zshrc   # or ~/.bashrc
lightcode
```

On first launch, run `/provider`, choose a preset, paste an API key, and start coding. No config
file editing required.

## Why LightCode?

| | |
| --- | --- |
| **Built for the terminal** | A focused Textual TUI with streaming replies, tool cards, a git sidebar, and double-`esc` interruption. |
| **Low-RAM and 32-bit friendly** | Pure-Python tooling, optional `ddgr` search, and a setup path that works on 32-bit Linux. |
| **Bring your own model** | OpenAI-compatible endpoints with 17 presets: free tiers, paid APIs, local models, and custom endpoints. |
| **Session-aware** | Workspace-scoped sessions preserve the conversation, provider, model, and edit/chat mode. |
| **Safe by default** | File tools stay inside the workspace unless you explicitly allow outside access. |
| **Themes that match your mood** | Built-in palettes, a light “paper” theme, and AI-generated custom themes. |

## Highlights

- **Edit mode** with file, search, and shell tools; **chat mode** disables writes and shells.
- **Professional tool cards** for commands, search results, diffs, and file writes.
- **Outside-workspace access** with a per-request permission dialog.
- **Mouse-drag text selection** copies automatically; `ctrl+c` copies the current selection.
- **History compaction**: older turns are summarized automatically when context fills.
- **Cached update checks** with an update badge and `/update`.
- **Provider and model pickers**, API-key entry, and optional MCP tool servers.
- **Plain REPL and one-shot modes** for scripts or minimal terminals.
- **Generated block logo**, tips, and a well-earned Friday easter egg.

## Providers

Free presets ship with a conservative default output budget (`max_tokens`) so they work well on
free tiers. Selecting a preset applies the budget automatically. Paid and local presets leave the
budget at the provider default (`0`). Run `lightcode --list-providers` to see the live list.

### Free presets

| Preset | API key env | Default model | Budget |
| --- | --- | --- | --- |
| Token Harbor (free) | `TOKENHARBOR_API_KEY` | `deepseek-v4.1-flash:free` | 4k |
| Groq (free) | `GROQ_API_KEY` | `llama-3.3-70b-versatile` | 4k |
| Google Gemini (free) | `GEMINI_API_KEY` | `gemini-2.5-flash` | 8k |
| Mistral (free) | `MISTRAL_API_KEY` | `mistral-small-latest` | 4k |
| Cerebras (free) | `CEREBRAS_API_KEY` | `llama-3.3-70b` | 8k |
| SambaNova (free) | `SAMBANOVA_API_KEY` | `Meta-Llama-3.3-70B-Instruct` | 4k |
| GitHub Models (free) | `GITHUB_TOKEN` | `gpt-4o-mini` | 4k |
| Together (free) | `TOGETHER_API_KEY` | `meta-llama/Llama-3.3-70B-Instruct-Turbo-Free` | 4k |
| OpenRouter | `OPENROUTER_API_KEY` | `deepseek/deepseek-v4.1-flash-1017` | 4k |
| Qwen (free quota) | `DASHSCOPE_API_KEY` | `qwen-plus` | 4k |

### Other presets

| Preset | API key env | Default model | Budget |
| --- | --- | --- | --- |
| NVIDIA NIM | `NVIDIA_API_KEY` | `moonshotai/kimi-k3.1-pro` | 4k |
| DeepSeek | `DEEPSEEK_API_KEY` | `deepseek-flash` | auto |
| OpenAI | `OPENAI_API_KEY` | `gpt-4.1-mini` | auto |
| Anthropic (Claude) | `ANTHROPIC_API_KEY` | `claude-sonnet-5` | auto |
| Ollama (local) | none | `llama3.1` | auto |
| LM Studio (local) | none | `local-model` | auto |
| Custom (OpenAI-compatible) | optional | user-defined | auto |

Select **Custom (OpenAI-compatible)** in the picker to enter a name, base URL, model, and optional
API key. The custom entry is saved in settings and can be edited again from the picker.

Use `/provider`, `/key`, `/models`, and `/model` in the TUI, or `--provider NAME` on the command
line. `/models` fetches the endpoint’s model list.

## Themes

Built-in themes:

- `lightcode` — the default dark palette
- `lightcode-paper` — a warm light palette
- `textual-dark`, `nord`, `gruvbox`, `catppuccin-mocha`

Cycle themes with `ctrl+t`, or apply one with `/theme <name>`.

Generate a new theme from the active model:

```text
/theme ai warm forest at night
```

The model returns a palette, LightCode validates and contrast-corrects it, saves it in settings,
and applies it immediately. Custom themes join the `ctrl+t` cycle and are restored on restart.
Theme generation is blocked while an agent task is running.

## Requirements

- Python **3.10+**
- Linux or macOS; native Windows is not supported (use WSL2 on 64-bit Windows)
- Network access for remote providers; Ollama and LM Studio work offline
- 32-bit Linux uses the pure-Python `ddgr` search backend; setup skips the optional DDG MCP package

## Installation

```sh
git clone https://github.com/adamstrolest/tinycode.git
cd tinycode
./setup.sh
```

Setup:

- creates a virtual environment at `~/.lightcode/.venv`
- installs dependencies and the `tinycode` package in editable mode
- adds or updates `alias lightcode='<venv>/bin/tinycode'` in your shell profile
- writes `~/.config/tinycode/config.json` if it does not exist

Reload your shell after setup:

```sh
source ~/.zshrc   # or ~/.bashrc, depending on your shell
lightcode
```

### Setup flags

```sh
./setup.sh --link       # also symlink the `tinycode` command into ~/.local/bin
./setup.sh --no-alias   # skip the lightcode alias
./setup.sh --no-init    # do not write the default config
./setup.sh --32bit      # use ddgr backend instead of optional DDG package
./setup.sh --search     # force-install the optional DDG package
```

Without the alias or symlink, run `~/.lightcode/.venv/bin/tinycode` directly. The `PYTHON`, `VENV`,
and `PROFILE` environment variables override setup defaults.

## 32-bit devices

32-bit Linux works with Python 3.10+. Setup detects 32-bit Python, installs the pure-Python `ddgr`
search tool instead of the optional `duckduckgo-mcp-server` package. On 32-bit Python the bundled
server is always selected and uses `ddgr` (even if an old external package is still installed).
The external MCP package is skipped because its MCP dependency chain pulls Rust-built wheels that
are not available for 32-bit Linux. If `ddgr` is unavailable, the bundled standard-library HTML
parser is still used.

Use `--plain` on low-RAM machines:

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

## Command line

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

Configure a provider from flags instead of the picker:

```sh
lightcode --provider "Google Gemini (free)"
lightcode --base-url https://api.example.com/v1 --model my-model --api-key "$API_KEY"
```

## Configuration

Settings live in `~/.config/tinycode/config.json` (respecting `XDG_CONFIG_HOME`) and are written
with mode `0600` because they may contain API keys.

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

Provider presets live in the same config file. Existing configs are merged with new presets on
load without losing saved keys, models, or custom endpoints.

Outside-workspace file access is disabled by default. Toggle it with `/outside`, or pass
`--allow-outside`. When enabled, the default `confirm_outside_root: true` setting asks for
permission before each outside access. Set it to `false` or pass `--no-confirm-outside` to allow
without prompting.

When history exceeds `max_history_chars`, LightCode asks the model to summarize older turns and
keeps the recent conversation. Use `/compact` to force this, or set `compact_history: false` to
disable summarization and only drop old messages.

The TUI checks GitHub for newer commits at most once every `update_check_hours` (default 24) and
caches the result in `$XDG_CACHE_HOME/tinycode/update.json`. Set `check_updates: false`, pass
`--no-update-check`, or set `TINYCODE_NO_UPDATE_CHECK=1` to disable it. Use `/update` or
`--check-updates` to force a check. The checker compares a git checkout with `main`; installed
copies without `.git` show the latest commit but cannot determine the local version.

Model reasoning is hidden by default. Toggle it with `/reasoning`, set `show_reasoning: true`, or
set `TINYCODE_SHOW_REASONING=1`.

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

Commands: `/mode` `/chat` `/edit` `/theme [name|ai <prompt>]` `/reasoning` `/provider [name]`
(alias `/connect`) `/key` `/models` `/model [name]` `/git` `/outside [on|off|confirm on|off|status]`
`/compact` `/update` `/sessions` `/resume [id]` `/session` `/new` `/rename <title>` `/clear`
`/reset` `/settings` `/tip` `/joke` `/help` `/exit`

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
