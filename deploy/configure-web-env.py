"""Synchroniser uniquement les variables nécessaires au catalogue web."""
from pathlib import Path
import os
import re
import secrets
import stat
import tempfile


def read_value(path, key):
    raw = path.read_text(encoding="utf-8")
    values = []
    for line in raw.splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() == key:
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            values.append(value)
    if len(values) > 1:
        raise ValueError(f"{key} est défini plusieurs fois.")
    return values[0] if values else None


def sync_web_env(bot_env, web_env):
    token = read_value(bot_env, "BOT_TOKEN")
    channel = read_value(bot_env, "CHANNEL_ID")
    if not token or not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise ValueError("BOT_TOKEN manquant ou invalide.")
    if channel is None:
        channel = "@maxxie_films"
    if not re.fullmatch(r"(?:-?[0-9]+|@[A-Za-z0-9_]+)", channel):
        raise ValueError("CHANNEL_ID invalide.")
    try:
        existing = web_env.lstat()
    except FileNotFoundError:
        session = secrets.token_hex(32)
    else:
        if not stat.S_ISREG(existing.st_mode):
            raise ValueError("Le fichier web doit être un fichier normal.")
        session = read_value(web_env, "WEB_SESSION_KEY")
        if not session or not re.fullmatch(r"[a-fA-F0-9]{64}", session):
            raise ValueError("WEB_SESSION_KEY existante invalide ; fichier laissé intact.")
    body = f"WEB_SESSION_KEY={session}\nBOT_TOKEN={token}\nCHANNEL_ID={channel}\n"
    if web_env.exists() and web_env.read_text(encoding="utf-8") == body and stat.S_IMODE(web_env.stat().st_mode) == 0o600:
        return
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix=".maxxie-films-web-",
                                     dir=web_env.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(temporary, web_env)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    if os.geteuid() != 0:
        raise SystemExit("Exécuter ce script avec sudo.")
    try:
        sync_web_env(Path("/etc/maxxie-films-bot.env"), Path("/etc/maxxie-films-web.env"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"Configuration web non modifiée : {error}") from None
    print("Configuration dédiée au catalogue vérifiée.")


if __name__ == "__main__":
    main()
