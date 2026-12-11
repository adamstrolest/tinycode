from __future__ import annotations

import html
import json
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
)

TOOLS = [
    {
        "name": "search",
        "description": "Search the web with DuckDuckGo. Returns titles, URLs and snippets for the top results.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The search query"},
                "max_results": {"type": "integer", "description": "How many results to return (default 8)"},
            },
            "required": ["query"],
        },
    }
]


class _ResultParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.titles: list[tuple[str, str]] = []
        self.snippets: list[str] = []
        self._capture: str | None = None
        self._buffer: list[str] = []
        self._href = ""

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if "result__a" in classes:
            self._capture = "title"
            self._buffer = []
            self._href = attrs.get("href") or ""
        elif "result__snippet" in classes:
            self._capture = "snippet"
            self._buffer = []

    def handle_data(self, data):
        if self._capture:
            self._buffer.append(data)

    def handle_endtag(self, tag):
        if tag != "a" or not self._capture:
            return
        text = html.unescape("".join(self._buffer)).strip()
        if self._capture == "title" and text:
            self.titles.append((text, _clean_url(self._href)))
        elif self._capture == "snippet" and text:
            self.snippets.append(_squash(text))
        self._capture = None
        self._buffer = []


def _squash(text: str) -> str:
    return " ".join(text.split())


def _clean_url(url: str) -> str:
    if url.startswith("//"):
        url = "https:" + url
    if "uddg=" in url:
        query = urllib.parse.urlparse(url).query
        real = urllib.parse.parse_qs(query).get("uddg")
        if real:
            return urllib.parse.unquote(real[0])
    return url


def search(query: str, max_results: int = 8) -> str:
    if not query.strip():
        return "error: empty query"
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=20) as response:
        body = response.read().decode("utf-8", "replace")

    parser = _ResultParser()
    parser.feed(body)

    lines = []
    for index, (title, href) in enumerate(parser.titles[:max_results]):
        snippet = parser.snippets[index] if index < len(parser.snippets) else ""
        lines.append(f"{index + 1}. {title}\n   {href}")
        if snippet:
            lines.append(f"   {snippet}")
    if not lines:
        return f"No results found for: {query}"
    return "\n".join(lines)


def _respond(request_id, result=None, error=None) -> None:
    message = {"jsonrpc": "2.0", "id": request_id}
    if error is not None:
        message["error"] = error
    else:
        message["result"] = result
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def _handle(message: dict) -> None:
    request_id = message.get("id")
    method = message.get("method")
    params = message.get("params") or {}

    if method == "initialize":
        _respond(
            request_id,
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "ddg-search", "version": "0.1.0"},
            },
        )
    elif method == "tools/list":
        _respond(request_id, {"tools": TOOLS})
    elif method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name != "search":
            _respond(
                request_id,
                {"content": [{"type": "text", "text": f"unknown tool: {name}"}], "isError": True},
            )
            return
        try:
            text = search(str(arguments.get("query", "")), int(arguments.get("max_results", 8)))
            _respond(request_id, {"content": [{"type": "text", "text": text}]})
        except Exception as exc:
            _respond(
                request_id,
                {"content": [{"type": "text", "text": f"search failed: {exc}"}], "isError": True},
            )
    elif request_id is not None:
        _respond(request_id, error={"code": -32601, "message": f"method not found: {method}"})


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(message, dict):
            _handle(message)


if __name__ == "__main__":
    main()
