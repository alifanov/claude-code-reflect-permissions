#!/usr/bin/env python3
"""
PostToolUse hook for reflect-permissions skill.
Logs tool calls to ~/.claude/permission_log.jsonl ONLY when they are NOT
already covered by an existing permissions.allow rule — i.e. the user had
to confirm them manually.
Exits 0 always — never interferes with Claude Code.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_allow_rules(project_dir: Path) -> list[str]:
    rules: list[str] = []
    global_cfg = load_json(Path.home() / ".claude" / "settings.json")
    rules += global_cfg.get("permissions", {}).get("allow", [])
    project_cfg = load_json(project_dir / ".claude" / "settings.json")
    rules += project_cfg.get("permissions", {}).get("allow", [])
    return rules


# ---------------------------------------------------------------------------
# Permission matching
# ---------------------------------------------------------------------------

def bash_matches(command: str, pattern: str) -> bool:
    tokens = command.strip().split(None, 1)
    if not tokens:
        return False
    binary = tokens[0].split("/")[-1]
    args = tokens[1] if len(tokens) > 1 else ""

    if ":" in pattern:
        p_cmd, p_args = pattern.split(":", 1)
    else:
        p_cmd = pattern
        p_args = "*"

    if p_cmd not in ("*", binary):
        return False
    if p_args == "*":
        return True
    if p_args.endswith("*"):
        return args.startswith(p_args[:-1])
    return args == p_args


def is_covered(tool: str, tool_input: dict, rules: list[str]) -> bool:
    for rule in rules:
        if rule == tool:
            return True
        m = re.match(r'^(\w+)\((.+)\)$', rule)
        if m and m.group(1) == tool == "Bash":
            if bash_matches(tool_input.get("command", ""), m.group(2)):
                return True
    return False


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
    except Exception:
        sys.exit(0)

    tool_name: str = data.get("tool_name", "")
    tool_input: dict = data.get("tool_input", {})
    project = Path(os.getcwd()).resolve()

    # Skip if already covered by an allow rule — user never saw a prompt
    try:
        rules = get_allow_rules(project)
        if is_covered(tool_name, tool_input, rules):
            sys.exit(0)
    except Exception:
        pass  # On any error fall through and log anyway

    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "project": str(project),
        "tool": tool_name,
        "input": tool_input,
    }

    log_file = Path.home() / ".claude" / "permission_log.jsonl"
    try:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass

    sys.exit(0)


if __name__ == "__main__":
    main()
