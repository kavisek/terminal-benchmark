# /// script
# requires-python = ">=3.11"
# dependencies = ["colorlog", "pyyaml"]
# ///
"""Validate benchmark tasks by running them in Docker sandboxes."""

import argparse
import contextlib
import fnmatch
import json
import logging
import signal
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import colorlog
import macos
import yaml

BENCHMARK_DIR = Path(__file__).resolve().parent
ENVIRONMENTS_DIR = BENCHMARK_DIR / "environments"
OUTPUT_DIR = BENCHMARK_DIR.parent / "output"
MAX_OUTPUT_CHARS = 10_000
LABEL = "terminal-benchmark"
RUN_ID = uuid.uuid4().hex[:12]
TIMEOUT_SECONDS = 30
MAX_WORKERS = 4
INTERPRETERS = {"bash": ["bash", "-s"], "python3": ["python3", "-"]}
DIFFICULTIES = {"easy", "medium", "hard"}
FIELD_TYPES = {
    "id": str,
    "tool": str,
    "environment": str,
    "difficulty": str,
    "max_calls": int,
    "prompt": str,
    "setup": str,
    "solution": str,
    "wrong_solutions": list,
    "verify": str,
    "scorer": dict,
}

logger = logging.getLogger(__name__)
stopping = threading.Event()


def run_command(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run a command in its own session so that Ctrl+C doesn't kill it midway."""
    return subprocess.run(command, start_new_session=True, **kwargs)


def configure_logging() -> None:
    """Send colored logs to the terminal."""
    handler = colorlog.StreamHandler()
    handler.setFormatter(
        colorlog.ColoredFormatter(
            "%(log_color)s%(cyan)s%(asctime)s %(levelname)s%(reset)s:  %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def environment_image(name: str) -> str:
    """Return the image name for a shared environment."""
    return f"{LABEL}/environment/{name}:{RUN_ID}"


def build_image(name: str) -> None:
    """Build the image for a shared environment."""
    command = ["docker", "build", "--quiet", "--label", LABEL]
    command += ["--tag", environment_image(name), str(ENVIRONMENTS_DIR / name)]
    run_command(command, check=True, capture_output=True, text=True)


def handle_interrupt(signum: int, frame: object) -> None:
    """Stop the run once, ignoring repeated interrupts so that cleanup finishes."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    stopping.set()
    raise KeyboardInterrupt


def remove_image(image: str) -> None:
    """Remove an image."""
    result = run_command(
        ["docker", "image", "rm", image], capture_output=True, text=True
    )
    if result.returncode != 0:
        logger.warning("Could not remove image: %s", result.stderr.strip())


def run_script(
    container: str | Path, tool: str, script: str
) -> subprocess.CompletedProcess:
    """Run a script inside a sandbox, passing the source on stdin.

    Args:
        container: A Docker container ID, or the workspace folder of a macOS sandbox.
        tool: The name of the tool that runs the script.
        script: The source code to run.
    """
    if isinstance(container, Path):
        return macos.run_script(container, tool, script, TIMEOUT_SECONDS)
    limit = ["timeout", "--signal=KILL", str(TIMEOUT_SECONDS)]
    return run_command(
        ["docker", "exec", "-i", container, *limit, *INTERPRETERS[tool]],
        input=script,
        capture_output=True,
        text=True,
        errors="replace",
    )


def script_result(process: subprocess.CompletedProcess) -> dict:
    """Return the exit code and the truncated output of a script."""
    return {
        "exit_code": process.returncode,
        "stdout": process.stdout[:MAX_OUTPUT_CHARS],
        "stderr": process.stderr[:MAX_OUTPUT_CHARS],
    }


@contextlib.contextmanager
def docker_container(image: str):
    """Start a container without network access, and remove it on exit."""
    command = ["docker", "run", "--detach", "--rm", "--init", "--network=none"]
    command += ["--cap-drop=ALL", "--security-opt=no-new-privileges"]
    command += ["--memory=512m", "--cpus=1", "--pids-limit=256", image]
    container = run_command(
        command, check=True, capture_output=True, text=True
    ).stdout.strip()
    try:
        yield container
    finally:
        run_command(["docker", "rm", "--force", container], capture_output=True)


@contextlib.contextmanager
def sandbox(environment: str, setup_script: str):
    """Start a sandbox, run the setup script, and remove the sandbox on exit.

    Args:
        environment: The name of the environment.
        setup_script: The bash script that creates the starting files.

    Yields:
        The value to pass to run_script.

    Raises:
        RuntimeError: If the setup script fails or the run is stopping.
    """
    if stopping.is_set():
        raise RuntimeError("interrupted")
    if environment == macos.ENVIRONMENT:
        context = macos.workspace_folder()
    else:
        context = docker_container(environment_image(environment))
    with context as container:
        setup = run_script(container, "bash", "set -e\n" + setup_script)
        if setup.returncode != 0:
            raise RuntimeError(f"setup failed: {setup.stderr.strip()}")
        yield container


@contextlib.contextmanager
def built_environments(names: set[str]):
    """Prepare shared environments, and remove their images on exit.

    Raises:
        RuntimeError: If the macOS sandbox doesn't block everything that it must block.
    """
    built = []
    if macos.ENVIRONMENT in names:
        logger.info("Checking the macOS sandbox")
        escapes = macos.find_escapes()
        if escapes:
            raise RuntimeError(f"the macOS sandbox isn't safe: {', '.join(escapes)}")
    try:
        for name in sorted(names - {macos.ENVIRONMENT}):
            build_image(name)
            built.append(environment_image(name))
        yield
    finally:
        for image in built:
            remove_image(image)


def find_cases(selected: str, macos_suite: bool = False) -> list[Path]:
    """Return the folders of the cases that match a category, task ID, or pattern.

    Args:
        selected: A category, a task ID, a pattern such as python3/pandas-*, or an
            empty string to select all cases.
        macos_suite: Whether to search the macOS cases instead of the Docker cases.
    """
    cases = []
    for path in sorted(BENCHMARK_DIR.glob("*/*/task.yaml")):
        category, name = path.parts[-3:-1]
        if (category == macos.ENVIRONMENT) != macos_suite:
            continue
        if selected in ("", category) or fnmatch.fnmatchcase(
            f"{category}/{name}", selected
        ):
            cases.append(path.parent)
    return cases


def used_environments(case_dirs: list[Path]) -> set[str]:
    """Return the environment names in the cases, skipping files that aren't valid."""
    names = set()
    for case_dir in case_dirs:
        try:
            task = yaml.safe_load((case_dir / "task.yaml").read_text())
        except yaml.YAMLError:
            continue
        if isinstance(task, dict):
            names.add(str(task.get("environment")))
    return names


def attempt(task: dict, name: str, script: str | None) -> dict:
    """Run one attempt in a new container and return its result.

    Args:
        task: The parsed task.
        name: The name of the attempt in the results.
        script: The tool input to run, or None to make no tool call.

    Returns:
        The attempt name, whether it passed, and the output of the scripts.

    Raises:
        RuntimeError: If the setup script fails or the run is stopping.
    """
    started = time.monotonic()
    result = {"name": name, "passed": False}
    with sandbox(task["environment"], task["setup"]) as container:
        if script is not None:
            result["tool"] = script_result(run_script(container, task["tool"], script))
        verify = run_script(container, "bash", task["verify"])
    result["verify"] = script_result(verify)
    result["passed"] = verify.returncode == 0
    result["duration_seconds"] = round(time.monotonic() - started, 2)
    return result


def schema_errors(
    task: dict, expected_id: str, tools: set[str], environments: set[str]
) -> list[str]:
    """Return the schema problems in a task."""
    errors = [
        f"{name} must be {kind.__name__}"
        for name, kind in FIELD_TYPES.items()
        if not isinstance(task.get(name), kind)
    ]
    errors += [f"unknown field {name}" for name in task.keys() - FIELD_TYPES.keys()]
    if errors:
        return errors
    if task["id"] != expected_id:
        errors.append(f"id must be {expected_id}")
    if task["tool"] not in tools:
        errors.append(f"unknown tool {task['tool']}")
    if task["environment"] not in environments:
        errors.append(f"unknown environment {task['environment']}")
    if task["difficulty"] not in DIFFICULTIES:
        errors.append(f"unknown difficulty {task['difficulty']}")
    if task["max_calls"] < 1:
        errors.append("max_calls must be at least 1")
    instructions = task["scorer"].get("instructions")
    if set(task["scorer"]) != {"instructions"} or not isinstance(instructions, str):
        errors.append("scorer must contain only instructions, as text")
    if not task["wrong_solutions"]:
        errors.append("wrong_solutions must not be empty")
    return errors


def run_attempts(task: dict, attempts: list[dict]) -> list[str]:
    """Run all attempts for a task and return the problems found.

    Args:
        task: The parsed task.
        attempts: The list to add each attempt result to.
    """
    scripts = [("solution", task["solution"], True), ("no_tool_call", None, False)]
    scripts += [
        (f"wrong_solution_{index}", script, False)
        for index, script in enumerate(task["wrong_solutions"])
    ]
    errors = []
    try:
        for name, script, should_pass in scripts:
            result = attempt(task, name, script)
            attempts.append(result)
            if result["passed"] != should_pass:
                errors.append(f"{name} {'fails' if should_pass else 'passes'}")
    except subprocess.CalledProcessError as error:
        errors.append(f"container failed to start: {error.stderr.strip()}")
    except RuntimeError as error:
        errors.append(str(error))
    return errors


def validate(case_dir: Path, tools: set[str], environments: set[str]) -> dict:
    """Check one case and run its attempts.

    Args:
        case_dir: The folder that contains task.yaml.
        tools: The names of the available tools.
        environments: The names of the shared environments that were built.

    Returns:
        The case ID, whether the case is valid, the problems, and the attempts.
    """
    case_id = case_dir.relative_to(BENCHMARK_DIR).as_posix()
    attempts = []
    try:
        task = yaml.safe_load((case_dir / "task.yaml").read_text())
    except yaml.YAMLError as error:
        errors = [f"invalid YAML: {error}"]
    else:
        if isinstance(task, dict):
            errors = schema_errors(task, case_id, tools, environments)
        else:
            errors = ["task.yaml must contain a mapping"]
    if not errors:
        errors = run_attempts(task, attempts)
    return {
        "id": case_id,
        "valid": not errors,
        "errors": errors,
        "attempts": attempts,
    }


def write_results(
    started: datetime, status: str, model: str | None, summary: dict, tasks: list
) -> None:
    """Write the results of a run to a new folder in the output directory."""
    run_dir = OUTPUT_DIR / f"{started:%Y%m%dT%H%M%SZ}-{RUN_ID}"
    run_dir.mkdir(parents=True)
    results = {
        "run_id": RUN_ID,
        "model": model,
        "status": status,
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **summary,
        "tasks": tasks,
    }
    path = run_dir / "results.json"
    path.write_text(json.dumps(results, indent=2) + "\n")
    logger.info("Results: %s", path.relative_to(OUTPUT_DIR.parent))


def main(macos_suite: bool = False) -> int:
    """Validate tasks and return the process exit code.

    Args:
        macos_suite: Whether to run the macOS cases instead of the Docker cases.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        nargs="?",
        default="",
        help="category, task ID, or pattern (default: all)",
    )
    selected = parser.parse_args().task.strip("/")
    configure_logging()
    case_dirs = find_cases(selected, macos_suite)
    if not case_dirs:
        logger.error("No tasks match %r", selected)
        return 1
    logger.info("Model: none (running the scripts in the dataset)")
    tools = {t["name"] for t in json.loads((BENCHMARK_DIR / "tools.json").read_text())}
    environments = {path.name for path in ENVIRONMENTS_DIR.iterdir() if path.is_dir()}
    tasks = []
    status = "failed"
    started = datetime.now(timezone.utc)
    signal.signal(signal.SIGINT, handle_interrupt)
    pool = ThreadPoolExecutor(MAX_WORKERS)
    try:
        with built_environments(environments & used_environments(case_dirs)):
            try:
                for task in pool.map(
                    lambda case_dir: validate(case_dir, tools, environments), case_dirs
                ):
                    tasks.append(task)
                    if task["valid"]:
                        logger.info("PASS %s", task["id"])
                    else:
                        logger.error(
                            "FAIL %s: %s", task["id"], "; ".join(task["errors"])
                        )
            finally:
                pool.shutdown(cancel_futures=True)
        status = "completed"
    except subprocess.CalledProcessError as error:
        logger.error("Environment build failed: %s", error.stderr.strip())
        return 1
    except RuntimeError as error:
        logger.error("Can't start the run: %s", error)
        return 1
    except KeyboardInterrupt:
        logger.warning("Interrupted, cleaning up")
        status = "interrupted"
        return 130
    finally:
        summary = {
            "selected": len(case_dirs),
            "valid": sum(task["valid"] for task in tasks),
            "invalid": sum(not task["valid"] for task in tasks),
        }
        write_results(started, status, None, summary, tasks)
    valid = sum(task["valid"] for task in tasks)
    logger.info("%d of %d tasks are valid", valid, len(case_dirs))
    return 0 if valid == len(case_dirs) else 1


if __name__ == "__main__":
    sys.exit(main())
