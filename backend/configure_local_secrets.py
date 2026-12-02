from getpass import getpass
import os
from pathlib import Path

from backend.security import hash_password


ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"


def _read_env():
    values = {}
    lines = ENV_PATH.read_text().splitlines()
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip()
    return lines, values


def _prompt_for_key():
    while True:
        value = getpass("Paste the new Groq API key (input hidden): ").strip()
        if value and not any(char.isspace() for char in value):
            return value
        print("Enter a non-empty API key without spaces.")


def _prompt_for_password():
    while True:
        password = getpass("Choose admin password (input hidden): ")
        if len(password) < 12:
            print("Use at least 12 characters.")
            continue
        confirmation = getpass("Enter it again (input hidden): ")
        if password != confirmation:
            print("The entries did not match; try again.")
            continue
        return hash_password(password)


def main():
    if not ENV_PATH.is_file():
        raise SystemExit("Project-root .env is missing; create it from .env.example first.")

    lines, values = _read_env()
    updates = {}
    if not values.get("GROQ_API_KEY"):
        updates["GROQ_API_KEY"] = _prompt_for_key()
    if not values.get("ADMIN_PASSWORD_HASH"):
        updates["ADMIN_PASSWORD_HASH"] = _prompt_for_password()
    if not values.get("TOKEN_SECRET"):
        raise SystemExit("TOKEN_SECRET is missing; configure it before continuing.")
    updates["ENABLE_GROQ"] = "true"

    output = []
    seen = set()
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in updates:
                output.append("{}={}".format(key, updates[key]))
                seen.add(key)
                continue
        output.append(line)
    for key, value in updates.items():
        if key not in seen:
            output.append("{}={}".format(key, value))

    os.chmod(ENV_PATH, 0o600)
    ENV_PATH.write_text("\n".join(output) + "\n")
    print("Local configuration saved. Secret values were not displayed.")


if __name__ == "__main__":
    main()
