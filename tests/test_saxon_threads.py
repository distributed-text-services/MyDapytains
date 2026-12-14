"""
Saxon is not safe for concurrent use, and since saxonche 12.10 it aborts the whole process (native
StackOverflowError) when a thread uses it without being attached after another thread already did.
`dapytains.processor.saxon_thread()` serializes and attaches; the web app wraps every request in it.

Each scenario runs in a subprocess: a native abort then shows up as a failed assertion (non-zero exit
code) instead of killing the pytest process.
"""
import concurrent.futures
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse

import pytest
import requests

_basedir = os.path.abspath(os.path.dirname(__file__))
_project_root = os.path.dirname(_basedir)
_catalog = os.path.join(_basedir, "catalog", "example-collection.xml")
_multiple_tree = os.path.join(_basedir, "tei", "multiple_tree.xml")
_RESOURCE = "https://example.org/resource1"  # multiple_tree.xml


def _run(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", script, _project_root, *args],
        capture_output=True, text=True, timeout=120
    )


_THREADS_SCRIPT = """\
import sys, threading
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, sys.argv[1])
from dapytains.processor import get_processor, saxon_thread
from dapytains.tei.document import Document

main_processor = get_processor()          # Saxon is initialised on the main thread, as the app does
path = sys.argv[2]

def request(args):
    with saxon_thread():
        return len(str(Document(path).get_passage(*args)))

with ThreadPoolExecutor(max_workers=8) as pool:
    results = list(pool.map(request, [("I", None), ("I", "V"), ("A", None)] * 12))
print("OK", len(results))
"""


def test_worker_threads_can_use_saxon():
    """Many threads using Saxon after the main thread did: no abort, no corruption"""
    done = _run(_THREADS_SCRIPT, _multiple_tree)
    assert done.returncode == 0, done.stdout + done.stderr[-2000:]
    assert "OK 36" in done.stdout


_REENTRANT_SCRIPT = """\
import sys
sys.path.insert(0, sys.argv[1])
from dapytains.processor import saxon_thread
from dapytains.tei.document import Document

with saxon_thread():
    with saxon_thread():                  # nested block: must not detach the thread early
        Document(sys.argv[2]).get_passage("I", None)
    Document(sys.argv[2]).get_passage("I", "V")
Document(sys.argv[2]).get_passage("A", None)   # and the thread stays usable afterwards
print("OK")
"""


def test_saxon_thread_is_reentrant():
    done = _run(_REENTRANT_SCRIPT, _multiple_tree)
    assert done.returncode == 0, done.stdout + done.stderr[-2000:]
    assert "OK" in done.stdout


_SERVER_SCRIPT = """\
import sys
import time

sys.path.insert(0, sys.argv[1])
port, db_path, catalog = int(sys.argv[2]), sys.argv[3], sys.argv[4]

from gunicorn.app.base import BaseApplication


def build_app():
    from flask import Flask
    from dapytains.app.app import create_app
    from dapytains.app.ingest import store_catalog
    from dapytains.metadata.xml_parser import parse

    app, db = create_app(Flask(__name__))
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db.init_app(app)
    with app.app_context():
        db.create_all()
        catalog_data, _ = parse(catalog)
        store_catalog(catalog_data)

    @app.route("/slow")
    def slow():
        # an application route unrelated to Saxon that takes a while (e.g. a search query)
        time.sleep(3)
        return "done"

    return app


# How the app is served in production (`make start`): gunicorn, requests handled on worker threads.
# The app is built in the worker, as `gunicorn dapytains.app.wsgi:app` does: Saxon does not survive a fork.
class Server(BaseApplication):
    def load_config(self):
        self.cfg.set("bind", f"127.0.0.1:{port}")
        self.cfg.set("workers", 1)
        self.cfg.set("threads", 4)

    def load(self):
        return build_app()


Server().run()
"""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def threaded_server():
    """The app served by gunicorn, requests handled on worker threads (how it runs in production)"""
    port = _free_port()
    db_path = os.path.join(tempfile.mkdtemp(), "threads.db")
    server = subprocess.Popen(
        [sys.executable, "-c", _SERVER_SCRIPT, _project_root, str(port), db_path, _catalog],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                requests.get(f"{base}/", timeout=1)
                break
            except requests.exceptions.ConnectionError:
                time.sleep(0.3)
        else:
            pytest.fail("Server did not start in time")
        yield base, server
    finally:
        server.terminate()
        server.wait(timeout=10)


def _url(base, path, **params):
    return f"{base}/{path}/?" + urllib.parse.urlencode({"resource": _RESOURCE, **params})


def test_threaded_server_survives_concurrent_requests(threaded_server):
    """Concurrent clients are answered without Saxon aborting the process"""
    base, server = threaded_server
    urls = [_url(base, "document", ref="I"), _url(base, "document", start="I", end="V"),
            _url(base, "navigation", down=1)] * 30
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        codes = list(pool.map(lambda u: requests.get(u, timeout=30).status_code, urls))
    assert codes == [200] * len(urls)
    assert server.poll() is None, "The server process died"


def test_slow_application_route_does_not_hold_the_saxon_lock(threaded_server):
    """A slow application route (not running Saxon) must not block document requests"""
    base, _ = threaded_server
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        slow = pool.submit(lambda: requests.get(f"{base}/slow", timeout=30).status_code)
        time.sleep(0.5)  # the slow request is under way (it lasts 3 seconds)
        start = time.monotonic()
        assert requests.get(_url(base, "document", ref="I"), timeout=30).status_code == 200
        assert time.monotonic() - start < 1.5, "the document request waited for the slow route"
        assert slow.result() == 200
