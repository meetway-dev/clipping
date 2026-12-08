import json
import os
import sys

LIMIT_BYTES = 60_000
TEXT_EXT = {".py", ".js", ".css", ".html", ".md", ".json", ".txt"}

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

tool_input = data.get("tool_input") or {}
path = tool_input.get("file_path") or ""
if not path or tool_input.get("limit") or tool_input.get("allow_large"):
    sys.exit(0)
if os.path.splitext(path)[1].lower() not in TEXT_EXT:
    sys.exit(0)
try:
    size = os.path.getsize(path)
except OSError:
    sys.exit(0)
if size > LIMIT_BYTES:
    print(
        f"{os.path.basename(path)} is {size // 1024} KB. Grep for the symbol first, "
        "then Read with offset and limit (<= 300 lines).",
        file=sys.stderr,
    )
    sys.exit(2)
sys.exit(0)
