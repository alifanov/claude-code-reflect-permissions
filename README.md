# reflect-permissions

A [Claude Code](https://docs.anthropic.com/en/docs/claude-code) skill that learns which tool calls you manually approve in each project — then suggests adding them as permanent permission rules so you never have to click "Approve" for the same command twice.

## The Problem

When Claude Code runs commands (`git status`, `pnpm install`, `docker ps`, etc.), it may ask for manual confirmation depending on your permission settings. If you work in the same project daily, you end up approving the same commands over and over.

## How It Works

1. **A PostToolUse hook** silently logs every tool call that wasn't already covered by an existing `permissions.allow` rule — meaning the user had to manually confirm it.
2. **The analysis script** reads this log, filters by current project, and groups repeated patterns.
3. **You review** the suggested rules and choose which ones to add to `.claude/settings.json`.

```
Project: /Users/you/myproject
Logged entries: 47  |  Manual confirmations: 23

Suggested permissions:
──────────────────────────────────────────────────────
 #   Rule                   Confirmations   Examples
──────────────────────────────────────────────────────
 1   Bash(git:*)                   12       git status, git diff, git log
 2   Bash(pnpm:*)                   8       pnpm install, pnpm run dev
 3   Write                          3       src/index.ts, .env.local
──────────────────────────────────────────────────────

Add some of these rules to .claude/settings.json?
Enter numbers separated by commas (e.g: 1,3) or "all":
```

## Installation

### 1. Install the skill

Copy this repository into your Claude Code skills directory:

```bash
git clone https://github.com/alifanov/reflect-permissions ~/.claude/skills/reflect-permissions
```

### 2. Register the skill in Claude Code settings

Add the skill to `~/.claude/settings.json`:

```json
{
  "skills": [
    "~/.claude/skills/reflect-permissions"
  ]
}
```

### 3. Install the logging hook

Run `/reflect-permissions` in Claude Code. If the hook isn't installed yet, Claude will offer to set it up automatically. The hook is a PostToolUse entry in `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Bash",
        "hooks": [{
          "type": "command",
          "command": "python3 ~/.claude/skills/reflect-permissions/scripts/log_tool_use.py"
        }]
      },
      {
        "matcher": "Write",
        "hooks": [{
          "type": "command",
          "command": "python3 ~/.claude/skills/reflect-permissions/scripts/log_tool_use.py"
        }]
      },
      {
        "matcher": "Edit",
        "hooks": [{
          "type": "command",
          "command": "python3 ~/.claude/skills/reflect-permissions/scripts/log_tool_use.py"
        }]
      }
    ]
  }
}
```

## Usage

Once the hook is installed, just work normally in your projects. After a few sessions, run:

```
/reflect-permissions
```

Claude will analyze the log for the **current project**, display suggested rules, and ask which ones to add to `.claude/settings.json`.

## Files

```
reflect-permissions/
├── SKILL.md                        # Claude Code skill definition
└── scripts/
    ├── analyze_permissions.py      # Reads the log, outputs JSON with suggestions
    └── log_tool_use.py             # PostToolUse hook — silently logs uncovered calls
```

### `scripts/log_tool_use.py`

PostToolUse hook. Reads tool call data from stdin, checks if the call is already covered by any `permissions.allow` rule (global + project), and appends an entry to `~/.claude/permission_log.jsonl` only if it was a manual confirmation.

Log format (JSONL, one entry per line):
```json
{"ts": "2025-03-22T10:00:00+00:00", "project": "/Users/you/myproject", "tool": "Bash", "input": {"command": "git status"}}
```

### `scripts/analyze_permissions.py`

Run from inside a project directory. Reads `~/.claude/permission_log.jsonl`, filters entries for the current project (`cwd`), checks which calls are still uncovered by current rules, groups them by command pattern, and outputs JSON:

```json
{
  "ok": true,
  "project": "/Users/you/myproject",
  "total_logged": 47,
  "uncovered": 23,
  "suggestions": [
    {
      "rule": "Bash(git:*)",
      "specific_rule": "Bash(git:status)",
      "tool": "Bash",
      "count": 12,
      "examples": ["git status", "git diff", "git log --oneline"]
    }
  ]
}
```

## Permission Rule Format

Claude Code uses the format `Tool(pattern)` for permission rules:

| Rule | Matches |
|------|---------|
| `Bash(git:*)` | Any `git` command |
| `Bash(pnpm:*)` | Any `pnpm` command |
| `Bash(docker:ps)` | Only `docker ps` |
| `Read` | All `Read` tool calls |
| `Write` | All `Write` tool calls |

## Requirements

- Python 3.9+
- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) with skills support

## License

MIT
