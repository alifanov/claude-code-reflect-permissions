#!/usr/bin/env python3
"""
Analyze ~/.claude/permission_log.jsonl for the current project.
Finds tool calls that are NOT covered by existing permission rules —
i.e., the user had to manually confirm them each time.
Outputs JSON with suggested permission rules.
"""
import json
import os
import re
import sys
from pathlib import Path


# ---------------------------------------------------------------------------
# Settings loading
# ---------------------------------------------------------------------------

def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_allow_rules(project_dir: Path) -> list[str]:
    """Merge permission allow rules from global + project settings."""
    rules: list[str] = []

    global_cfg = load_json(Path.home() / ".claude" / "settings.json")
    rules += global_cfg.get("permissions", {}).get("allow", [])

    project_cfg = load_json(project_dir / ".claude" / "settings.json")
    rules += project_cfg.get("permissions", {}).get("allow", [])

    return rules


# ---------------------------------------------------------------------------
# Permission matching  (format: "Bash(cmd:arg_pattern)")
# ---------------------------------------------------------------------------

def bash_matches(command: str, pattern: str) -> bool:
    """
    Check if a bash command string matches a permission pattern.

    Pattern format:  cmd:arg_pattern
      - cmd        — first word of command (binary name), or "*"
      - arg_pattern — remaining args; "*" = any, "foo*" = prefix, else exact
    """
    tokens = command.strip().split(None, 1)
    if not tokens:
        return False

    binary = tokens[0].split("/")[-1]  # basename only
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
    """Return True if this tool call is already covered by an allow rule."""
    for rule in rules:
        if rule == tool:
            return True  # e.g. "Read" covers every Read call

        m = re.match(r'^(\w+)\((.+)\)$', rule)
        if m and m.group(1) == tool == "Bash":
            if bash_matches(tool_input.get("command", ""), m.group(2)):
                return True

    return False


# ---------------------------------------------------------------------------
# Pattern generation
# ---------------------------------------------------------------------------

def suggest_patterns(tool: str, tool_input: dict) -> tuple[str, str]:
    """
    Return (wildcard_rule, specific_rule) for a tool call.
    These are ready-to-paste strings for permissions.allow.
    """
    if tool != "Bash":
        return (tool, tool)

    command = tool_input.get("command", "").strip()
    tokens = command.split(None, 2)
    if not tokens:
        return ("Bash(*:*)", "Bash(*:*)")

    binary = tokens[0].split("/")[-1]
    wildcard = f"Bash({binary}:*)"

    if len(tokens) == 1:
        specific = f"Bash({binary}:*)"
    elif len(tokens) == 2:
        specific = f"Bash({binary}:{tokens[1]})"
    else:
        # binary subcommand rest…  → suggest "binary:subcommand:*"
        subcmd = tokens[1]
        specific = f"Bash({binary}:{subcmd}:*)"

    return (wildcard, specific)


# ---------------------------------------------------------------------------
# Main analysis
# ---------------------------------------------------------------------------

def main() -> None:
    project = Path(os.getcwd()).resolve()
    project_str = str(project)

    log_file = Path.home() / ".claude" / "permission_log.jsonl"

    if not log_file.exists():
        print(json.dumps({
            "ok": False,
            "error": "no_log",
            "message": "Лог не найден — хук ещё не установлен или не было ни одного вызова инструментов.",
        }, ensure_ascii=False))
        return

    # Load entries for this project
    entries: list[dict] = []
    with open(log_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
                if entry.get("project") == project_str:
                    entries.append(entry)
            except Exception:
                continue

    if not entries:
        print(json.dumps({
            "ok": True,
            "project": project_str,
            "total_logged": 0,
            "uncovered": 0,
            "suggestions": [],
            "message": "Для этого проекта пока нет записей в логе.",
        }, ensure_ascii=False))
        return

    current_rules = get_allow_rules(project)

    # Find tool calls not covered by any existing rule
    suggestions: dict[str, dict] = {}

    for entry in entries:
        tool = entry.get("tool", "")
        tool_input = entry.get("input", {})

        if is_covered(tool, tool_input, current_rules):
            continue  # Already allowed — skip

        wildcard, specific = suggest_patterns(tool, tool_input)
        key = wildcard

        if key not in suggestions:
            suggestions[key] = {
                "rule": wildcard,
                "specific_rule": specific,
                "tool": tool,
                "count": 0,
                "examples": [],
            }

        suggestions[key]["count"] += 1

        # Keep up to 3 distinct example commands
        example = (
            tool_input.get("command")
            or tool_input.get("file_path")
            or tool_input.get("path")
            or ""
        )
        if example and example not in suggestions[key]["examples"]:
            if len(suggestions[key]["examples"]) < 3:
                suggestions[key]["examples"].append(example)

    sorted_suggestions = sorted(
        suggestions.values(),
        key=lambda x: x["count"],
        reverse=True,
    )

    print(json.dumps({
        "ok": True,
        "project": project_str,
        "total_logged": len(entries),
        "uncovered": sum(s["count"] for s in sorted_suggestions),
        "suggestions": sorted_suggestions,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
