"""
`dapytains.app.wsgi:app` served by several gunicorn workers, on a database built by `dapytains.app.init_db`.
"""
import hashlib
import os
import socket
import subprocess
import sys
import time

import requests

_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_WORKERS = 4


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _digest(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_workers_share_the_database_without_writing_to_it(tmp_path):
    """Workers used to rebuild the database on import, and failed on each other's rows (UNIQUE constraint)"""
    db_path, log_path = tmp_path / "app.db", tmp_path / "gunicorn.log"
    env = {
        **os.environ,
        "DATABASE_URI": f"sqlite:///{db_path}",
        "DTSCATALOG": os.path.join(_project_root, "tests", "catalog", "example-collection.xml"),
        "SERVER_ENV": "prod",
    }
    subprocess.run([sys.executable, "-m", "dapytains.app.init_db"], cwd=_project_root, env=env, check=True, timeout=120)
    before = _digest(db_path)

    port = _free_port()
    with open(log_path, "w") as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "gunicorn", "--workers", str(_WORKERS), "--bind", f"127.0.0.1:{port}",
             "--access-logfile", "-", "--access-logformat", "served by %(p)s", "dapytains.app.wsgi:app"],
            cwd=_project_root, env=env, stdout=log, stderr=log
        )
    try:
        served_by = set()
        deadline = time.time() + 60
        while len(served_by) < _WORKERS and time.time() < deadline:
            assert server.poll() is None, log_path.read_text()[-2000:]
            try:
                # one connection per request, so that every worker ends up answering
                response = requests.get(f"http://127.0.0.1:{port}/collection/", timeout=10)
            except requests.exceptions.ConnectionError:
                time.sleep(0.3)
                continue
            assert response.status_code == 200, log_path.read_text()[-2000:]
            assert response.json()["totalChildren"] > 0
            served_by = {line for line in log_path.read_text().splitlines() if line.startswith("served by")}
        assert served_by, log_path.read_text()[-2000:]
        assert log_path.read_text().count("Booting worker") == _WORKERS, log_path.read_text()[-2000:]
        assert _digest(db_path) == before
    finally:
        server.terminate()
        server.wait(timeout=10)
