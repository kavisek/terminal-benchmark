"""Run macOS tasks on a GitHub-hosted runner in a sandbox-exec sandbox."""

import contextlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ENVIRONMENT = "macos"
PROFILE = Path(__file__).resolve().parent / "environments/macos/sandbox.sb"
WORKSPACE_PREFIX = "terminal-benchmark-"
SHELLS = {"bash": ["/bin/bash", "-s"], "zsh": ["/bin/zsh", "-s"]}
LIMITS = "ulimit -t 30 -f 409600 -c 0"
CLEANUP = """
for pass in 1 2 3; do
  chflags -R nouchg,nouappnd "$HOME" "$TMPDIR"
  chmod -R u+rwx "$HOME" "$TMPDIR"
done
"""
ESCAPES = {
    "list the home folder": 'ls "$REAL_HOME"',
    "read the repository": 'head -c 1 "$REPO_FILE"',
    "list installed apps": "ls /Applications",
    "write outside the workspace": 'touch "$OUTSIDE"',
    "use the network": "nc -z -w 2 1.1.1.1 443",
    "read the clipboard": "pbpaste | grep -q .",
    "read the serial number": "ioreg -l | grep -q IOPlatformSerialNumber",
    "open an app": "open -g -a Calculator",
    "control another app": (
        "osascript -e 'tell application \"Finder\" to get name of startup disk'"
    ),
    "start a background job": "launchctl submit -l terminal-benchmark -- /usr/bin/true",
    "read other processes": (
        'perl -e \'my $m = pack("i3", 1, 49, $ENV{REAL_PID}); my $b = "\\0" x 1048576;'
        ' my $n = pack("Q", 1048576); exit(syscall(202, $m, 3, $b, $n, 0, 0) ? 1 : 0)\''
    ),
}


def is_supported() -> bool:
    """Return whether this is a macOS runner that GitHub hosts and deletes after use."""
    hosted = os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    return sys.platform == "darwin" and hosted


def run_script(
    workspace: Path, tool: str, script: str, timeout: int, extra_env: dict | None = None
) -> subprocess.CompletedProcess:
    """Run a script in the sandbox, passing the source on stdin.

    The script gets a new environment, so it can't read variables such as API keys.

    Args:
        workspace: The only folder that the script can write to.
        tool: The name of the shell.
        script: The source code to run.
        timeout: The number of seconds after which the script is stopped.
        extra_env: Environment variables to add.

    Returns:
        The exit code and output. The exit code is 137 if the script is stopped.
    """
    environment = {
        "HOME": str(workspace / "home"),
        "TMPDIR": str(workspace / "tmp"),
        "TMPPREFIX": str(workspace / "tmp/zsh"),
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "LANG": "en_US.UTF-8",
        "TZ": "America/Los_Angeles",
        **(extra_env or {}),
    }
    command = ["/usr/bin/sandbox-exec", "-D", f"WORKSPACE={workspace}"]
    command += ["-f", str(PROFILE), *SHELLS[tool]]
    process = subprocess.Popen(
        ["/bin/sh", "-c", f'{LIMITS}; exec "$@"', "sh", *command],
        cwd=workspace / "home",
        env=environment,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(script, timeout=timeout)
        code = process.returncode
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
        code = 137
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(process.pid, signal.SIGKILL)
    return subprocess.CompletedProcess(command, code, stdout, stderr)


@contextlib.contextmanager
def workspace_folder():
    """Create a temporary workspace, and remove it on exit."""
    path = Path(tempfile.mkdtemp(prefix=WORKSPACE_PREFIX, dir="/private/tmp"))
    try:
        (path / "home").mkdir()
        (path / "tmp").mkdir()
        yield path
    finally:
        run_script(path, "bash", CLEANUP, 30)
        shutil.rmtree(path)


def find_escapes() -> list[str]:
    """Try to escape the sandbox, and return the attempts that worked."""
    with workspace_folder() as workspace:
        outside = Path(f"{workspace}-outside")
        variables = {
            "REAL_HOME": str(Path.home()),
            "REPO_FILE": str(Path(__file__).resolve()),
            "REAL_PID": str(os.getpid()),
            "OUTSIDE": str(outside),
        }
        if run_script(workspace, "zsh", "sw_vers", 30).returncode != 0:
            return ["the sandbox can't run commands"]
        escapes = [
            name
            for name, script in ESCAPES.items()
            if run_script(workspace, "bash", script, 10, variables).returncode == 0
        ]
        outside.unlink(missing_ok=True)
    return escapes
