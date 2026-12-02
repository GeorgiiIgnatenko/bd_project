"""Полная изолированная проверка лабораторной 6 через Docker Compose."""
import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "mongo/lab6/compose.yaml"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["verify"])
    parser.parse_args()
    project = "bd-news-lab6-" + uuid.uuid4().hex[:8]
    artifacts = ROOT / "artifacts/lab6" / project
    artifacts.mkdir(parents=True)
    report = []
    passwords = [secrets.token_hex(24) for _ in range(3)]
    with tempfile.TemporaryDirectory(prefix="bd-lab6-") as temporary:
        directory = Path(temporary)
        keyfile = directory / "mongo-keyfile"
        key = base64.b64encode(secrets.token_bytes(512)).decode()
        keyfile.write_text(key)
        keyfile.chmod(0o600)
        environment = directory / ".env"
        environment.write_text("\n".join([
            "MONGO_REPLICA_SET=rs0", "MONGO_ROOT_USERNAME=lab6_root",
            f"MONGO_ROOT_PASSWORD={passwords[0]}", "MONGO_APP_DATABASE=lab6_check",
            "MONGO_APP_USERNAME=lab6_app", f"MONGO_APP_PASSWORD={passwords[1]}",
            "MONGO_ANALYST_USERNAME=lab6_analyst", f"MONGO_ANALYST_PASSWORD={passwords[2]}",
            f"MONGO_KEYFILE_PATH={keyfile}", f"LAB6_ARTIFACTS={artifacts}",
            f"LAB6_UID={os.getuid()}", f"LAB6_GID={os.getgid()}",
        ]) + "\n")
        environment.chmod(0o600)
        command = ["docker", "compose", "--env-file", str(environment),
                   "-f", str(COMPOSE), "-p", project]

        def run(*arguments, timeout=600):
            print("Выполняется " + " ".join(arguments), flush=True)
            result = subprocess.run(command + list(arguments), cwd=ROOT,
                                    capture_output=True, text=True, timeout=timeout)
            output = result.stdout + result.stderr
            for secret in [*passwords, key]:
                output = output.replace(secret, "[REDACTED]")
            report.append(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
                          f"$ docker compose {' '.join(arguments)}\nexit={result.returncode}\n{output}")
            (artifacts / "events.txt").write_text("\n".join(report))
            print(output, end="", flush=True)
            if result.returncode:
                raise RuntimeError(f"Команда завершилась с exit={result.returncode}")

        def client(action):
            run("run", "--rm", "--no-deps", "client", action)

        try:
            run("build", "client")
            run("up", "-d", "--wait", "--wait-timeout", "180", "mongo1", "mongo2", "mongo3")
            run("run", "--rm", "--no-deps", "rs-init")
            client("benchmark")
            run("run", "--rm", "--no-deps", "rs-init", "/scripts/root-client.sh",
                "--eval", 'if (!db.adminCommand({fsync: 1}).ok) throw new Error("fsync failed")')
            client("storage")
            client("bulk")
            client("transactions")
            client("before-failure")
            primary = json.loads((artifacts / "before-failure.json").read_text())["primary"]
            if primary not in {"mongo1", "mongo2", "mongo3"}:
                raise RuntimeError("Неизвестный primary")
            run("stop", "-t", "10", primary)
            try:
                client("after-failure")
            finally:
                run("start", primary)
            client("restored")
        finally:
            try:
                run("down", "--volumes", "--remove-orphans")
            finally:
                print(f"Журнал и измерения {artifacts}")
    (artifacts / "PASS").write_text("Все проверки лабораторной 6 и очистка завершены успешно.\n")
    print("PASS: лабораторная 6")


if __name__ == "__main__":
    main()
