"""Migrate the retired Gemini model setting in an existing VPS .env file."""

from pathlib import Path

LEGACY_MODEL = "gemini-1.5-flash"
TARGET_MODEL = "gemini-3.1-flash-lite"
ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def migrate_env_text(contents: str) -> str:
    """Replace only the legacy model value and preserve all other settings."""
    lines = contents.splitlines(keepends=True)
    model_lines = [
        (index, line.rstrip("\r\n"))
        for index, line in enumerate(lines)
        if line.rstrip("\r\n").startswith("LLM_MODEL_AGENT=")
    ]

    if len(model_lines) > 1:
        raise ValueError(".env contains more than one LLM_MODEL_AGENT setting")
    if not model_lines:
        return contents

    index, setting = model_lines[0]
    _, value = setting.split("=", maxsplit=1)
    if value != LEGACY_MODEL:
        return contents

    newline = lines[index][len(setting) :]
    lines[index] = f"LLM_MODEL_AGENT={TARGET_MODEL}{newline}"
    return "".join(lines)


def migrate_env_file(path: Path = ENV_PATH) -> bool:
    """Update .env in place when it still pins the legacy model."""
    if not path.is_file():
        return False

    with path.open("r", encoding="utf-8", newline="") as env_file:
        original = env_file.read()

    updated = migrate_env_text(original)
    if updated == original:
        return False

    with path.open("w", encoding="utf-8", newline="") as env_file:
        env_file.write(updated)
    return True


def main() -> int:
    if migrate_env_file():
        print(f"Migrated VPS model to {TARGET_MODEL}.")
    else:
        print("No legacy Gemini model setting found; existing configuration was kept.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
