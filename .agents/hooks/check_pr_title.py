#!/usr/bin/env python3
"""PreToolUse hook to enforce Conventional Commit PR titles on `gh pr` commands."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shlex
import sys

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from validate_pr_title import validate_pr_title  # noqa: E402

ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
CONTROL_OPERATORS = {";", "&", "&&", "|", "||", "\n"}
FILL_FLAGS = {"--fill", "-f", "--fill-first", "--fill-verbose"}
EXPECTED_FORMAT = "<type>[optional (<scope>)][optional !]: <description>"


def passthrough(bypass_sandbox: bool) -> dict[str, str]:
    """Return a non-blocking PreToolUse decision preserving sandbox/approval behavior."""
    return {"decision": "ask" if bypass_sandbox else "allow"}


def deny(reason: str) -> dict[str, str]:
    """Return a PreToolUse deny decision with a clear reason."""
    return {"decision": "deny", "reason": reason}


def split_segments(command_line: str) -> list[list[str]]:
    """Split a shell command string into individual command token lists."""
    lexer = shlex.shlex(command_line, posix=True, punctuation_chars=";&|\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True

    segments: list[list[str]] = []
    current: list[str] = []
    for token in lexer:
        if token in CONTROL_OPERATORS or (token and all(ch == "\n" for ch in token)):
            if current:
                segments.append(current)
                current = []
        else:
            current.append(token)
    if current:
        segments.append(current)
    return segments


def strip_leading_env(tokens: list[str]) -> list[str]:
    """Strip leading KEY=VALUE assignments and `env` wrappers from a segment."""
    idx = 0
    while idx < len(tokens):
        if ENV_ASSIGN_RE.match(tokens[idx]):
            idx += 1
            continue
        if os.path.basename(tokens[idx]) == "env":
            idx += 1
            while idx < len(tokens):
                tok = tokens[idx]
                if tok == "--":
                    idx += 1
                    break
                if (
                    ENV_ASSIGN_RE.match(tok)
                    or tok in ("-i", "--ignore-environment")
                    or tok.startswith("--unset=")
                    or (tok.startswith("-u") and len(tok) > 2)
                ):
                    idx += 1
                    continue
                if tok in ("-u", "--unset"):
                    idx += 2 if idx + 1 < len(tokens) else 1
                    continue
                break
            continue
        break
    return tokens[idx:]


def check_segment(tokens: list[str]) -> str | None:
    """Return an error reason if a command segment violates PR title rules, else None."""
    cmd_tokens = strip_leading_env(tokens)
    if not cmd_tokens or os.path.basename(cmd_tokens[0]) != "gh":
        return None

    idx = 1
    while idx < len(cmd_tokens):
        tok = cmd_tokens[idx]
        if tok in ("-R", "--repo"):
            idx += 2
            continue
        if tok.startswith(("--repo=", "-R=")) or (
            tok.startswith("-R") and len(tok) > 2
        ):
            idx += 1
            continue
        break

    if idx + 1 >= len(cmd_tokens):
        return None
    if cmd_tokens[idx] != "pr" or cmd_tokens[idx + 1] not in ("create", "edit"):
        return None

    subcommand = cmd_tokens[idx + 1]
    rest = cmd_tokens[idx + 2 :]

    flag_tokens: list[str] = []
    for tok in rest:
        if tok == "--":
            break
        flag_tokens.append(tok)

    if "--help" in flag_tokens or "-h" in flag_tokens:
        return None

    titles: list[str] = []
    missing_title_value = False
    used_fill = False

    i = 0
    while i < len(flag_tokens):
        tok = flag_tokens[i]
        if tok in ("--title", "-t"):
            if i + 1 < len(flag_tokens):
                titles.append(flag_tokens[i + 1])
                i += 2
                continue
            missing_title_value = True
        elif tok.startswith("--title="):
            titles.append(tok.split("=", 1)[1])
        elif tok.startswith("-t="):
            titles.append(tok.split("=", 1)[1])
        elif tok.startswith("-t") and len(tok) > 2:
            titles.append(tok[2:])
        elif tok in FILL_FLAGS:
            used_fill = True
        i += 1

    if missing_title_value:
        return (
            f"Blocked `gh pr {subcommand}`: `--title` / `-t` was provided without a value. "
            f"Pass a valid Conventional Commit title matching `{EXPECTED_FORMAT}`."
        )

    if subcommand == "create" and not titles:
        detail = " rather than `--fill`" if used_fill else ""
        return (
            f"Blocked `gh pr create`: pass an explicit Conventional Commit title via "
            f"`--title` (`-t`){detail}. Format: `{EXPECTED_FORMAT}`."
        )

    if not titles:
        return None

    for title in titles:
        errors = validate_pr_title(title)
        if errors:
            joined = "; ".join(errors)
            return (
                f"Blocked `gh pr {subcommand}`: PR title {title!r} is not a valid "
                f"Conventional Commit ({joined}). Expected format: `{EXPECTED_FORMAT}`."
            )

    return None


def evaluate_payload(payload: object) -> dict[str, str]:
    """Evaluate a PreToolUse hook payload and return the decision dict."""
    if not isinstance(payload, dict):
        return {"decision": "ask"}

    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {"decision": "ask"}

    args = tool_call.get("args")
    if not isinstance(args, dict):
        return {"decision": "ask"}

    command_line = args.get("CommandLine")
    bypass_sandbox = bool(args.get("BypassSandbox", False))
    if not isinstance(command_line, str):
        return passthrough(bypass_sandbox)

    try:
        segments = split_segments(command_line)
    except ValueError as exc:
        if re.search(r"\bgh\b", command_line) and re.search(r"\bpr\b", command_line):
            return deny(
                f"Blocked `gh pr` command due to shell quoting error ({exc}). "
                "Fix quoting and retry."
            )
        return passthrough(bypass_sandbox)

    for segment in segments:
        reason = check_segment(segment)
        if reason is not None:
            return deny(reason)

    return passthrough(bypass_sandbox)


def main() -> int:
    """Hook entry point."""
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print(json.dumps({"decision": "ask"}))
        return 0

    result = evaluate_payload(payload)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
