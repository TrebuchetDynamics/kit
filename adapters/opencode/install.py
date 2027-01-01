#!/usr/bin/env python3
"""Install Kit's planning commands and skills for the current OpenCode user."""

import json
import os
from pathlib import Path


def frontmatter(text):
    if not text.startswith("---\n"):
        raise ValueError("missing frontmatter")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError("unterminated frontmatter")
    return text[:end + 5]


def main():
    adapters = Path(__file__).resolve().parents[1]
    # The path becomes OpenCode command and skill text, not just a JSON string.
    if any(not (c.isalnum() or c in " /\\:._-") for c in str(adapters)):
        raise SystemExit("Unsupported character in Kit checkout path for OpenCode commands and skills.")
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    # XDG base directories must be absolute; never install into the current project.
    if not config_home.is_absolute():
        raise SystemExit("XDG_CONFIG_HOME must be an absolute path (or unset).")
    config_dir = config_home / "opencode"
    commands_dir = config_dir / "commands"
    skills_dir = config_dir / "skills"
    workflows = {
        "plan-with-me": "Clarify scope with questions and plan with Kit.",
        "plan-for-me": "Investigate and plan with Kit without an interview.",
    }
    pending = {}
    for name, description in workflows.items():
        adapter = adapters / "skills" / name / "SKILL.md"
        if not adapter.is_file():
            raise SystemExit(f"Missing Kit workflow: {adapter}")
        command = commands_dir / f"{name}.md"
        path = json.dumps(str(adapter), ensure_ascii=False)
        template = (
            f"---\ndescription: {description}\n---\n\n"
            f"Run Kit's {name} workflow in the current project. Read the adapter at {path} "
            "completely and follow it, resolving references relative to the files that contain them. "
            "Use the current conversation and any text following this template as the user's request.\n"
        )
        if command.is_symlink() or command.exists():
            if not command.is_symlink() and command.is_file() and command.read_bytes() == template.encode():
                continue
            raise SystemExit(f"Existing OpenCode command differs: {command}. Move it aside before installing.")
        pending[command] = template

    skill_sources = sorted(
        source for source in (adapters / "skills").iterdir()
        if source.is_dir() and (source / "SKILL.md").is_file()
    )
    if not skill_sources:
        raise SystemExit(f"Missing Kit skills: {adapters / 'skills'}")
    skill_pending = {}
    for source in skill_sources:
        name = source.name
        adapter = source / "SKILL.md"
        try:
            header = frontmatter(adapter.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise SystemExit(f"Cannot read Kit skill {adapter}: {exc}") from exc
        path = json.dumps(str(adapter), ensure_ascii=False)
        target = skills_dir / name / "SKILL.md"
        template = (
            f"{header}\n"
            f"Run Kit's {name} workflow. Read the adapter at {path} "
            "completely and follow it, resolving references relative to the files that contain them. "
            "Use the current conversation and any text following this directive as the user's request.\n"
        )
        if target.is_file() and not target.is_symlink() and target.read_bytes() == template.encode():
            continue
        if target.is_symlink() or target.exists() or target.parent.exists():
            raise SystemExit(f"Existing OpenCode skill differs: {target}. Move it aside before installing.")
        skill_pending[target] = template

    commands_dir.mkdir(parents=True, exist_ok=True)
    for command, template in pending.items():
        with command.open("xb") as stream:
            stream.write(template.encode("utf-8"))
    for target, template in skill_pending.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(template.encode("utf-8"))
    print(f"Kit skills and planning commands are installed in {config_dir}")


if __name__ == "__main__":
    main()
