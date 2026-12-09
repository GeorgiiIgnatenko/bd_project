"""Ручной стенд и воспроизводимая проверка КТ-07."""
import argparse
import base64
import os
from pathlib import Path
import secrets
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "mongo/lab7/compose.yaml"


def environment(directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Публикуем каждый секрет атомарно, в том числе при одновременном запуске.
    key = directory / "mongo-keyfile"
    env = directory / ".env"
    for path in (key, env):
        if path.exists():
            continue
        with tempfile.NamedTemporaryFile(dir=directory, mode="w") as tmp:
            if path == key:
                tmp.write(base64.b64encode(secrets.token_bytes(512)).decode())
            else:
                tmp.write(f"MONGO_KEYFILE_PATH='{key}'\nMONGO_APP_DATABASE=lab7_news\n")
                for role in ("ROOT", "APP", "ANALYST"):
                    tmp.write(f"MONGO_{role}_USERNAME=lab7_{role.lower()}\n")
                    tmp.write(f"MONGO_{role}_PASSWORD={secrets.token_hex(24)}\n")
            tmp.flush()
            try:
                os.link(tmp.name, path)
            except FileExistsError:
                pass
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["up", "seed", "reports", "refresh", "routing", "shell", "verify", "down"])
    action = parser.parse_args().action
    env = environment(ROOT / ".secrets/lab7")
    compose = ["docker", "compose", "--env-file", str(env), "-f", str(COMPOSE), "-p", "bd-news-lab7"]

    def run(*args):
        subprocess.run([*compose, *args], cwd=ROOT, check=True)

    def shell(*args):
        run("run", "--rm", "--no-deps", *(["-T"] if args else []), "client",
            "/scripts/app-client.sh", "lab7_news", *args)

    if action in ("up", "verify"):
        run("run", "--rm", "cluster-init")
    if action == "verify":
        print("Проверка КТ-07: загрузка, отчёты, перестроение и маршрутизация", flush=True)
        for stage in ("seed", "reports", "refresh", "verify-refresh", "routing"):
            shell("--file", f"/scripts/{stage}.js")
        print("PASS КТ-07")
    elif action == "down":
        run("down")
    elif action == "shell":
        shell()
    elif action != "up":
        shell("--file", f"/scripts/{action}.js")


if __name__ == "__main__":
    main()
