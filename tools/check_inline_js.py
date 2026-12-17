"""Syntax-check inline JavaScript blocks in a static HTML page."""
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess
import sys
import tempfile


class ScriptParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.blocks = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "script":
            return
        values = {key.lower(): value or "" for key, value in attrs}
        if "src" in values:
            return
        script_type = values.get("type", "").split(";", 1)[0].strip().lower()
        if script_type and script_type not in {
            "text/javascript", "application/javascript",
            "text/ecmascript", "application/ecmascript", "module",
        }:
            return
        line = self.getpos()[0]
        self.current = {"line": line, "module": script_type == "module", "parts": []}

    def handle_data(self, data):
        if self.current is not None:
            self.current["parts"].append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self.current is not None:
            self.blocks.append(self.current)
            self.current = None


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python tools/check_inline_js.py path/to/index.html")
    source = Path(sys.argv[1])
    parser = ScriptParser()
    parser.feed(source.read_text(encoding="utf-8"))
    failed = False

    for index, block in enumerate(parser.blocks, 1):
        code = "".join(block["parts"])
        if not code.strip():
            continue
        suffix = ".mjs" if block["module"] else ".js"
        with tempfile.NamedTemporaryFile("w", suffix=suffix, encoding="utf-8", delete=False) as tmp:
            temp_path = Path(tmp.name)
            tmp.write("\n" * (block["line"] - 1))
            tmp.write(code)
        try:
            result = subprocess.run(
                ["node", "--check", str(temp_path)],
                capture_output=True, text=True, timeout=60,
            )
        finally:
            temp_path.unlink(missing_ok=True)
        if result.returncode:
            matches = re.findall(re.escape(str(temp_path)) + r":(\d+)", result.stderr)
            line = int(matches[0]) if matches else block["line"]
            print(f"{source.as_posix()}:{line}: inline script {index} has a syntax error")
            print(result.stderr, end="")
            failed = True

    if failed:
        raise SystemExit(1)
    print(f"Inline JavaScript syntax is valid in {source}.")


if __name__ == "__main__":
    main()
