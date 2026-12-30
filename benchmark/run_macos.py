# /// script
# requires-python = ">=3.11"
# dependencies = ["colorlog", "openai", "pyyaml"]
# ///
"""Validate or evaluate the macOS tasks on a GitHub-hosted runner."""

import sys

import eval as evaluation
import macos
import validate

COMMANDS = {"validate": validate.main, "eval": evaluation.main}


def main() -> int:
    """Run a command on the macOS tasks and return the process exit code."""
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.stderr.write("usage: run_macos.py {validate,eval} [TASK] [OPTIONS]\n")
        return 2
    if not macos.is_supported():
        sys.stderr.write(
            "The macOS tasks run only on GitHub-hosted runners. Use make run_macos.\n"
        )
        return 1
    command = COMMANDS[sys.argv.pop(1)]
    return command(macos_suite=True)


if __name__ == "__main__":
    sys.exit(main())
