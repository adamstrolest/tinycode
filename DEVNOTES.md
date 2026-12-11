# tinycode — dev notes

Low-RAM terminal coding agent for OpenAI-compatible APIs, with a Textual TUI.
Location: `/home/adam/tinycode`

## Run
```
./setup.sh                              # create .venv, install deps, add lightcode alias, write config
./setup.sh --link                       # also symlink into ~/.local/bin
lightcode                               # after reloading your shell profile
.venv/bin/tinycode                      # TUI (default)
.venv/bin/tinycode --plain              # line REPL
.venv/bin/tinycode "fix the bug"        # one-shot
.venv/bin/tinycode --base-url URL --model ID --api-key KEY
.venv/bin/tinycode --provider "NVIDIA NIM"  # use a provider preset
.venv/bin/tinycode --continue               # resume latest session for this workspace
.venv/bin/tinycode --session <id|prefix>    # resume a specific session
.venv/bin/tinycode --list-sessions          # list saved sessions and exit
.venv/bin/tinycode --init-config            # write default settings and exit
.venv/bin/tinycode --list-providers         # show presets (name/base/model)
```
Sessions are stored as JSON in `$XDG_DATA_HOME/tinycode/sessions` (fallback
`~/.local/share/tinycode/sessions`), one file per workspace, dir 0700 / file 0600.
Settings file: `~/.config/tinycode/config.json` (auto-created on first TUI launch).
Env: `TINYCODE_BASE_URL`/`OPENAI_BASE_URL`,
`TINYCODE_API_KEY`/`OPENAI_API_KEY`, `TINYCODE_MODEL`, `TINYCODE_MAX_STEPS`, `TINYCODE_NO_STREAM`.

## Environment gotchas
- Python 3.14.4. `.venv` created with `python3 -m venv --without-pip` (ensurepip missing).
- Install deps with: `python3 -m pip --python .venv/bin/python install <pkg>`
- typer 0.29.3 (no longer depends on click; bundles rich/pydantic). textual 8.2.8.
- Installed: `textual`, `typer`, `pyfiglet`, `duckduckgo-mcp-server[browser]` (adds curl_cffi).
  Editable install `pip install -e .`. pyproject now lists these; requires-python >=3.10.

## Layout
- `setup.sh` — idempotent bootstrap: finds Python 3.10+, creates `.venv` (falls back to
  `--without-pip` + system pip `--python` when ensurepip is unavailable), installs editable,
  adds/updates an `alias lightcode='<venv>/bin/tinycode'` in the detected shell profile
  (`--no-alias` skips; `PROFILE` overrides), writes config if missing (`--no-init` skips),
  optional `--link` to `~/.local/bin`
- `tinycode/config.py` — dataclass Config (base_url, model, max_steps, stream, theme, mcp_servers,
  active_provider, providers); `load()`/`save()`, `find_provider`, `apply_provider` (stores the
  key back into the provider entry so it persists), `config_path`
- `tinycode/providers.py` — `DEFAULT_PROVIDERS` presets (NVIDIA NIM, Token Harbor, DeepSeek, OpenAI,
  OpenRouter, Ollama, LM Studio) with base_url/api_key/model/env
- `tinycode/client.py` — OpenAI chat completions, SSE streaming + tool_call assembly, reasoning
  deltas (`reasoning_content` / `reasoning`), `list_models()`
- `tinycode/tools.py` — read_file/write_file/edit_file/list_dir/grep/run_shell; sandboxed to root;
  `read_only` hides/denies write tools (chat mode)
- `tinycode/sessions.py` — `Session` + `SessionStore`; id `YYYYmmdd-HHMMSS-xxxxxx`, atomic JSON
  writes, list/filter by resolved workspace root, unique-prefix resolve, delete; skips corrupt files
- `tinycode/agent.py` — tool loop, history trimming; emits events via `on_event`
  (text, reasoning, turn_end, tool_call, tool_result, info, error); reasoning is forwarded to
  the UI for status only and never sent back in history; `set_read_only`, `set_mcp`,
  `export_messages` / `load_history` for sessions (system prompt is rebuilt, not stored);
  `interrupt()` sets a cancel event checked between stream chunks (tool batches finish)
- `tinycode/gitinfo.py` — branch/changed files via git subprocess
- `tinycode/mcp/client.py` — MCP stdio JSON-RPC client + MCPManager (sanitized tool names `server__tool`)
- `tinycode/mcp/defaults.py` — picks standard ddg server; env `DDG_SEARCH_BACKEND=curl`
- `tinycode/mcp/ddg_server.py` — bundled fallback DDG scraper (blocked by DDG bot detection here)
- `tinycode/tui/logo.py` — pyfiglet `ansi_regular` block wordmark (grey `light`, blue `█`
  separator + `code`); falls back to a bold text wordmark below 72 columns
- `tinycode/tui/tips.py` — 205 tips + 103 coding jokes; start page picks 2 tips + 1 joke, chat
  shows a random quick tip, `/tip` and `/joke` print one on demand
- `tinycode/tui/themes.py` — "lightcode" + "lightcode-paper"; CYCLE list
- `tinycode/tui/widgets.py` — ChatLog, AssistantMessage (lightweight Static while streaming,
  converted to Markdown once on turn end), UserMessage, notice widgets, and `ToolCard` (Rich
  Panel per tool call: shell/search/edit/write/read/list/MCP titles + colors, command/path
  summaries, edit diffs, write previews, clipped results, red failure borders); `load_messages`
  re-renders saved user/assistant/tool history as cards
- `tinycode/tui/screens.py` — ProviderPicker (active marker, host/model preview) /
  ModelPicker (type-to-filter, arrows, enter) / SessionPicker (current marker, title, msgs,
  time, model) / ApiKeyScreen (`/provider` → pick preset → paste key → saved in settings)
- `tinycode/tui/app.py` — TinyCodeApp (logo, floating composer overlay, mode, themes, sidebar,
  status, MCP worker, /provider + /models pickers, config save). Composer is a rounded translucent
  card centered over the chat (`overlay: screen` + `offset: 0 -100%`, wrapper-align center,
  max-width 120); `:focus-within` brightens the border. Logo shows only on the empty start page;
  the tip area shows 2 tips + 1 joke there (new picks per new session) and collapses to one random
  quick tip once a conversation starts (both hide below 28 rows). `/tip` and `/joke` print another.
  Double `esc` arms then interrupts a run; the composer/status show `esc again to stop` / `stopping…`.
  Session lifecycle: create/resume on mount (`session_id`/`resume_latest`), title from first
  user message, autosave after each completed run + mode/rename + unmount; sidebar SESSION block.
- `tinycode/cli.py` — typer; launches TUI unless prompt or `--plain`; `--continue`/`--session`/
  `--list-sessions`; plain REPL has `/sessions`, `/resume`, `/new`, `/rename`, `/session`

## Key decisions
- UI = Textual (rich ecosystem). Selected by user; heavier RAM than bare CLI (~40-60MB idle).
- Modes: edit (tools enabled) vs chat (read-only, write/shell denied).
- **No official DuckDuckGo MCP exists.** Default `ddg-search` = nickclyde `duckduckgo-mcp-server`.
  It needs `DDG_SEARCH_BACKEND=curl` to use curl_cffi TLS impersonation; plain httpx gets a
  DDG bot-challenge page (200, zero results). Verified: curl_cffi gets 10 results.
- Bundled scraper server kept only as fallback if the PyPI package is missing.
- Tool names sanitized to `[a-zA-Z0-9_]` (e.g. `ddg_search__search`).
- DeepSeek has **no free API tier**; `deepseek-chat`/`deepseek-reasoner` were retired 2026-07-24.
  Use `deepseek-flash`. NVIDIA NIM's free `deepseek-ai/deepseek-v4.1-flash` was deprecated
  2026-11-16 (410 Gone), so the NIM preset defaults to `moonshotai/kimi-k3.1-pro`; use `/models`
  to see what NIM currently serves. OpenRouter's `deepseek/deepseek-chat` is retired too; the
  preset now pins the reproducible snapshot `deepseek/deepseek-v4.1-flash-1017`.
- Easter egg: on Fridays show a muted italic line "do not push on fridays!" in the TUI
  and a plain banner. Logic in `tinycode/easter_eggs.py` (`is_friday`, `friday_meme`).
- Sessions are per workspace root; resumed sessions re-apply their provider/model (falling back
  to the current config if the provider preset no longer exists) and restore edit/chat mode.
- Session saves happen after a run completes / on mode change, rename, session switch, and
  unmount (not mid-tool-call) so a resumed history never has dangling `tool_calls`.

## Verified
- `py_compile` all modules OK.
- Headless Textual test: mount, theme=lightcode, ctrl+o toggles mode, sidebar visible,
  status renders, theme cycles to textual-dark, clear works.
- MCP: `ddg-search` starts, tools = search/fetch_content/expand_link, live search works with curl backend.
- Providers: picker applies preset, prompts for key when none, saves key per provider + top-level
  to the settings file, then fetches `/models`; reconnect skips the prompt. Model picker sets model.
- UI: provider picker shows active marker + host/model; model picker has live filter (`↓`/`tab` to
  move into list); colored status bar; sidebar shows PROJECT/MODEL/GIT/MCP; composer placeholder
  changes per mode; 401/403 hints on model fetch and agent errors.
- Headless: provider list = 7 with active highlight; model filter narrows and selects; tab moves
  focus to list and arrows+enter choose; status/sidebar/placeholder render as expected.
- Floating composer: verified at 120x34, 80x24, 200x40, 80x20 — centered (max 120 wide), bottom
  sits one row above status, alpha bg/border resolve in both themes, logo hides under 28 rows.
- Streaming perf: text is batched (50 ms) and rendered as plain Static while streaming, then
  converted to Markdown once at `turn_end`; 1500-chunk fake stream kept the main thread's worst
  timer gap at ~64 ms. `Input` is never disabled, click anywhere on the card focuses it, and
  submitting while busy keeps the typed text. `read_git` moved to a worker thread. Verified
  event ordering (text → tool call → tool result → markdown), busy submit preserves input.
- Reasoning: client parses both `delta.reasoning_content` and `delta.reasoning`; the composer
  hint shows a spinner + `thinking…` (status bar too) on the first reasoning delta, switches to
  `working…` once content/tool calls start, and restores the idle hint afterward. Reasoning
  deltas are coalesced to a single UI notification; 5000 fake reasoning chunks kept the worst
  main-thread gap at ~35 ms. Verified reasoning then text then idle transitions and spinner ticks.
- CLI: `--init-config` writes settings; `--provider NAME` applies a preset; `--list-providers` prints them.
- Setup: `bash -n`, `--help`, and full `./setup.sh --no-init` against the existing venv; fresh
  `VENV=/tmp/...` run exercised the failed-ensurepip `--without-pip` fallback, system pip
  bootstrap, full dependency install, and `tinycode --version`. Alias handling verified with a
  temp `PROFILE`: old `alias lightcode=…` replaced in place, rerun was a no-op, and the alias
  line targets the venv binary.
- Interrupt: single `esc` only arms (with a 0.9 s window), second `esc` sets the agent cancel
  event; a fake slow stream stopped, partial turn was ended, `interrupted` notice shown, session
  saved with the user message only. Verified `esc` still closes the SessionPicker and does not
  leak into modal screens. Logo: block wordmark on the empty start page at 120×40 and 80×30
  (69-71 cols), compact text wordmark at 70 cols, hidden while busy / after messages and at
  80×24, restored by `/new`. Tips: three lines on the start page (2 tips + 1 joke), one random
  quick tip during chat, refreshed on `/new`; all hidden under 28 rows.
- Tip bank: 205 tips + 103 jokes (308 total); `/tip`, `/joke`, start-page sampling, and quick tip
  verified in the TUI, plus `/tip` and `/joke` in the plain REPL and the updated `/help` output.
- Sessions: store round-trip, dir 0700/file 0600, newest-first ordering (microsecond timestamps),
  workspace filter, corrupt-file skip, unique-prefix resolve, delete. Headless TUI: create →
  run → autosave (title from first message), `/rename`, `/sessions` picker, `/new`, `/resume`
  restores history + mode + title; stale session id starts fresh. Plain REPL: session commands
  verified and second session saved separately. CLI `--list-sessions` output and bad `--session` error.
- Tool cards: rendered panels at 100 cols for shell (`[ok]`/`[exit N]`, output), grep,
  edit (old/new diff), write (line/byte count + preview), read/list, MCP fallback, and error
  result (red border). Headless TUI: a fake turn produced cards in order; reloading a saved
  session rebuilt them with results, including a message with two parallel tool calls
  (`tool_call_id` pairing); `/new` resets the pending card.
- Settings file holds keys, so `save()` writes atomically and chmods file 0600 / dir 0700.
- `/models` failures surface 401/403 with a hint to `/key` + enable free models in the dashboard.

## TUI keys / commands
- ctrl+o edit/chat · ctrl+t theme · ctrl+b git sidebar · ctrl+l new session · ctrl+q quit
- esc esc during a run: interrupt (first esc arms, second stops)
- /mode /chat /edit /theme [name] /provider [name] (alias /connect) /key /models
  /model [name] /git /sessions /resume [id] /session /new /rename <title> /clear /reset
  /settings /tip /joke /help /exit

## Next steps
- End-to-end test against a real OpenAI-compatible endpoint (provider + key).
- Git panel actions (commit/stage) + project management (open/switch dir).
- Optional: session delete from the picker, MCP config docs, tests, README, package build.
