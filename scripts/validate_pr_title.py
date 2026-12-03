#!/usr/bin/env python3
"""Validate that a pull request title follows Conventional Commits 1.0.0."""

from __future__ import annotations

import argparse
import re
import sys

ALLOWED_TYPES = (
    "feat",
    "fix",
    "chore",
    "docs",
    "refactor",
    "ci",
    "build",
    "perf",
    "style",
    "test",
    "revert",
)

HEADER_RE = re.compile(
    r"^(?P<type>[A-Za-z]+)"
    r"(?:\((?P<scope>[^)]*)\))?"
    r"(?P<breaking>!)?"
    r"(?P<colon>:)"
    r"(?P<space>[ \t]*)"
    r"(?P<description>.*)$"
)
SCOPE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
DESC_START_RE = re.compile(r"^[a-z0-9]")


def validate_pr_title(title: str, max_length: int = 72) -> list[str]:
    """Return a list of validation error messages for the given PR title."""
    errors: list[str] = []

    if not title or not title.strip():
        return ["PR title must not be empty or blank."]

    if "\n" in title or "\r" in title:
        errors.append("PR title must be a single line (no newline characters).")

    if title != title.strip():
        errors.append("PR title must not have leading or trailing whitespace.")

    if len(title) > max_length:
        errors.append(
            f"PR title is {len(title)} characters; maximum allowed is {max_length}."
        )

    match = HEADER_RE.match(title)
    if not match:
        errors.append(
            "PR title must match '<type>[optional (<scope>)][optional !]: <description>'."
        )
        return errors

    commit_type = match.group("type")
    scope = match.group("scope")
    space = match.group("space")
    description = match.group("description")

    if commit_type not in ALLOWED_TYPES:
        errors.append(
            f"Invalid type '{commit_type}'. Allowed types: {', '.join(ALLOWED_TYPES)}."
        )

    if scope is not None:
        if not scope:
            errors.append("Scope inside '()' must not be empty; omit '()' if unused.")
        elif not SCOPE_RE.match(scope):
            errors.append(
                f"Invalid scope '{scope}'. Scope must be lowercase and match ^[a-z0-9][a-z0-9_-]*$."
            )

    if space != " ":
        errors.append("There must be exactly one space after ':'.")

    if not description:
        errors.append("Description after ': ' must not be empty.")
    else:
        if not DESC_START_RE.match(description):
            errors.append(
                "Description must start with a lowercase letter or digit (imperative mood)."
            )
        if description.endswith("."):
            errors.append("Description must not end with a trailing period '.'.")

    return errors


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Validate a PR title against Conventional Commits 1.0.0."
    )
    parser.add_argument(
        "title",
        nargs="?",
        help="PR title string to validate.",
    )
    parser.add_argument(
        "--stdin",
        action="store_true",
        help="Read the PR title from standard input.",
    )
    parser.add_argument(
        "--max-length",
        type=int,
        default=72,
        help="Maximum allowed PR title length (default: 72).",
    )
    args = parser.parse_args(argv)
    if args.stdin and args.title is not None:
        parser.error("Provide either a positional title or --stdin, not both.")
    if not args.stdin and args.title is None:
        parser.error("Provide a positional title or --stdin.")
    return args


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = parse_args(sys.argv[1:] if argv is None else argv)

    if args.stdin:
        raw = sys.stdin.read()
        if raw.endswith("\r\n"):
            title = raw[:-2]
        elif raw.endswith("\n"):
            title = raw[:-1]
        else:
            title = raw
    else:
        title = args.title

    errors = validate_pr_title(title, max_length=args.max_length)
    if errors:
        print(f"INVALID PR TITLE: {title!r}", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"OK: {title}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
