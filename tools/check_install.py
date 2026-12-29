"""Installs the published packages from nothing and uses them.

Needs uv and Google Chrome: python tools/check_install.py
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SERVER = ["--from", "humanhands[mcp]", "humanhands-mcp"]
CATALOG = Path(__file__).parent.parent / "site" / "ai-catalog.json"
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PAGE = """<title>new</title><input id="name">
<button onclick="document.title = 'Hello ' + document.querySelector('input').value">
Go</button>"""


def run(*command, env, fails=False):
    done = subprocess.run(
        command, check=False, env=env, capture_output=True, text=True, timeout=300
    )
    if (done.returncode != 0) != fails:
        sys.exit(f"{command} ended with {done.returncode}:\n{done.stdout}{done.stderr}")
    return done.stdout + done.stderr


def check_pip(home, env, python, package):
    folder = home / f"{python}-{package}"
    run("uv", "venv", "--seed", "--python", python, str(folder), env=env)
    own = str(folder / "bin" / "python")
    run(own, "-m", "pip", "install", "--no-cache-dir", package, env=env)
    run(own, "-W", "error", "-c", f"import {package.partition('[')[0]}", env=env)
    return f"pip install {package} on {python}"


class Client:
    """The least that can talk to an MCP server."""

    def __init__(self, command, env):
        self._process = subprocess.Popen(
            command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        )
        self._asked = 0
        self.ask(
            "initialize",
            protocolVersion="2025-06-18",
            capabilities={},
            clientInfo={"name": "check", "version": "1"},
        )
        self._send(method="notifications/initialized")

    def _send(self, **message):
        self._process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        self._process.stdin.flush()

    def ask(self, method, **params):
        self._asked += 1
        self._send(id=self._asked, method=method, params=params)
        for line in self._process.stdout:
            answer = json.loads(line)
            if answer.get("id") == self._asked:
                return answer["result"]
        sys.exit("The MCP server ended.")

    def use(self, tool, **arguments):
        result = self.ask("tools/call", name=tool, arguments=arguments)
        text = " ".join(part.get("text", "") for part in result["content"])
        return bool(result.get("isError")), text

    def close(self):
        self._process.terminate()
        self._process.wait()


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def titles(port):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list") as answer:
        return [tab["title"] for tab in json.load(answer)]


def start_chrome(home, env, port):
    page = home / "page.html"
    page.write_text(PAGE)
    chrome = shutil.which("google-chrome") or MAC_CHROME
    process = subprocess.Popen(
        [
            chrome,
            "--headless=new",
            "--no-first-run",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={home / 'chrome'}",
            page.as_uri(),
        ],
        env=env,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(120):
        try:
            if "new" in titles(port):
                return process
        except OSError:
            pass
        time.sleep(0.25)
    process.kill()
    sys.exit("Chrome did not start.")


def from_registry(url):
    """The command that apps make from our entry in the MCP registry."""
    package = json.loads(CATALOG.read_text())["entries"][0]["data"]["packages"][0]
    command = [package["runtimeHint"]]
    for argument in package["runtimeArguments"]:
        command += [argument["name"], argument["value"]]
    command.append(f"{package['identifier']}@latest")
    for argument in package["packageArguments"]:
        assert argument["name"] == "--cdp-url"
        command += [argument["name"], url]
    return command


def check_server(home, env):
    uvx = ["uvx", *SERVER]
    for start in ("first", "next"):
        began = time.monotonic()
        assert "--cdp-url" in run(*uvx, "--help", env=env)
        print(f"{start} --help: {time.monotonic() - began:.1f} s")
    error = run("uvx", "--python", "3.10", *SERVER, env=env, fails=True)
    assert "needs Python 3.11 or later" in error, error
    print("clear message on 3.10")

    port = free_port()
    chrome = start_chrome(home, env, port)
    try:
        url = f"http://127.0.0.1:{port}"
        for name, command in (
            ("Ada", [*uvx, "--cdp-url", url]),
            ("Grace", from_registry(url)),
        ):
            client = Client(command, env)
            for tool, arguments in (
                ("fill", {"target": "#name", "text": name}),
                ("click", {"target": "button"}),
            ):
                failed, text = client.use(tool, **arguments)
                assert not failed, text
            client.close()
            assert f"Hello {name}" in titles(port), titles(port)
    finally:
        chrome.terminate()
        chrome.wait()
    print("fills and clicks in Chrome, also as started from the MCP registry")


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home = Path(folder)
        env = {"HOME": folder, "PATH": os.environ["PATH"], "LANG": "C.UTF-8"}
        env["UV_PYTHON_PREFERENCE"] = "only-managed"
        check_server(home, env)
        run("uv", "python", "install", "3.10", "3.14", env=env)
        packages = ("humanpath", "humankeys", "humanhands", "humanhands[mcp]")
        with ThreadPoolExecutor(4) as pool:
            jobs = [
                pool.submit(check_pip, home, env, python, package)
                for python in ("3.10", "3.14")
                for package in packages
            ]
            for job in jobs:
                print(job.result())


if __name__ == "__main__":
    main()
