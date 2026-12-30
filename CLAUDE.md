# Claude Code Guidelines

## Project Overview

Python CLI application template focused on best practices, testing, and maintainability.

## Technology Stack

- **Language**: Python 3.11+
- **Package Manager**: uv
- **Testing**: pytest with coverage
- **Code Formatting**: black, isort
- **API Framework**: FastAPI + uvicorn (when building APIs)

## Project Structure

```
template-python-app/
├── .cursor/rules/              # Cursor rules (source of truth for shared guidelines)
├── app/                        # Application directory
│   ├── app/                    # Source code package
│   ├── tests/                  # Test files
│   ├── Dockerfile
│   ├── main.py
│   ├── Makefile
│   ├── pyproject.toml
│   └── requirements.txt
└── CLAUDE.md
```

## Coding Style

- No multi-line comments in code
- No emojis in print statements or log output
- Use `logger.info()` / `logger.error()` etc. instead of `print()`
- Functions: `snake_case`, Classes: `PascalCase`, Constants: `UPPER_SNAKE_CASE`
- Use Google-style docstrings

## UV Commands

```bash
uv build                  # Build package
uv export --format requirements-txt --no-hashes > requirements.txt
uv run black .            # Format code
uv run pytest --cov=./tests --black -rAP -s -vvv  # Run tests
```

## Testing

- Framework: **pytest** with coverage
- Test files: `test_*.py` or `*_test.py`
- Aim for 80%+ coverage; 95%+ on critical paths
- Test both success and failure paths
- Mock external services in unit tests; don't make real network calls
- Use `conftest.py` for shared fixtures
- Run tests via Docker for consistency: `make test`

## Benchmark Test Cases

The `benchmark/` folder contains a dataset that measures how well a model uses the
`bash`, `python3`, and `zsh` tools. See `benchmark/README.md` for the full `task.yaml` format.

### Layout

- `benchmark/CATEGORY/NAME/task.yaml`: one case per folder. Prefix related cases with
  their topic, such as `grep-`, `argparse-`, or `pandas-`.
- `benchmark/environments/NAME/Dockerfile`: a shared sandbox image. Never put a
  `Dockerfile` in a case folder.
- `benchmark/macos/NAME/task.yaml`: macOS cases, which use the `zsh` tool and the `macos`
  environment. They run only on GitHub-hosted runners, through `benchmark/run_macos.py` and
  `.github/workflows/macos.yml`. Never run them on a local Mac.
- `output/`: run results. Git ignores this folder.

### Create a Case

1. Pick one skill to test, and one or more traps that a careless solution falls into,
   such as names with spaces, leading zeros, missing months, or duplicate rows.
2. Copy an existing case folder, and set `id` to `CATEGORY/NAME`.
3. Set `environment` to an existing environment. Create a new environment only if the
   case needs packages that no environment has.
4. Write `setup` so that it creates small, fixed input files that contain the traps.
5. Write `prompt` so that it states every rule that `verify` checks: exact paths,
   column names, order, rounding, and how to handle missing values. Name any package
   that isn't in the standard library. Don't hint at the traps or the solution.
6. Write `verify` so that it checks the final files, not the commands that were used,
   and accepts every correct answer. Compare parsed values instead of raw text, and
   allow for rounding. For scripts and functions, also test inputs that aren't in
   `setup`.
7. Write `solution`, and add at least one `wrong_solutions` entry for each trap. Each
   entry must be a realistic mistake, not broken code.
8. Write `scorer.instructions` for the LLM judge. Say what to reward and what to lower
   the score for in this case. Cover the quality of the approach, which `verify` can't
   check, such as robustness, efficiency, and readability. `verify` alone decides
   whether a run passes.
9. Set `max_calls` high enough to explore, solve, and check the work. Use 10 for a
   typical case.

### Check a Case

1. Run `make run TASK=CATEGORY/NAME`. The reference solution must pass, and making no
   tool call and every wrong solution must fail.
2. Run `make eval TASK=CATEGORY/NAME`. This calls a paid API.
3. If the model fails, read its messages in `output/`. Fix the case if the prompt is
   unclear, `verify` rejects a correct answer, or the model ran out of calls. Don't
   change a case only to make a model pass.

For a macOS case, push the branch, and then use `make validate_macos TASK=macos/NAME` and
`make run_macos TASK=macos/NAME` instead.

### Rules

- Sandboxes have no network access. Install packages in the environment `Dockerfile`.
- Don't use random or time-dependent input, unless it has a fixed seed.
- Never put real secrets or personal data in a case.
- After you change an environment, run `make run` for all cases.

## Docker

- Use official Python base images; multi-stage builds for smaller images
- Do NOT run as root user
- Do NOT include `version:` field in `docker-compose.yaml` (deprecated in Compose v2+)
- After `make start` with docker compose, output port mappings in this format:

```
==========================================
Services Started Successfully!
==========================================

Service Ports:
  • <service>: http://localhost:<port>

Useful Commands:
  • View logs:    make logs
  • Stop:         make stop
```

## Preferred Tools

- **API**: FastAPI + uvicorn (default unless told otherwise)
- **Testing**: pytest + curl for manual API testing
- **Formatting**: black (88 char line length) + isort
- **`make start`**: should start docker compose services (if applicable) and output port mappings

## Logging

Use `colorlog` for colored output in all Python applications.

### Setup

```python
import logging
import colorlog

handler = colorlog.StreamHandler()
handler.setFormatter(colorlog.ColoredFormatter(
    '%(log_color)s%(cyan)s%(asctime)s %(levelname)s%(reset)s:  %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    log_colors={
        'DEBUG': 'white',
        'INFO': 'cyan',
        'WARNING': 'yellow',
        'ERROR': 'red',
        'CRITICAL': 'bold_red',
    }
))
logger = logging.getLogger()
logger.addHandler(handler)
logger.setLevel(logging.INFO)
```

### Uvicorn (`logging.yaml`)

```yaml
version: 1
disable_existing_loggers: false
formatters:
  color:
    (): colorlog.ColoredFormatter
    format: "%(log_color)s%(cyan)s%(asctime)s %(levelname)s%(reset)s:  %(message)s"
    datefmt: "%Y-%m-%d %H:%M:%S"
    log_colors:
      DEBUG: white
      INFO: cyan
      WARNING: yellow
      ERROR: red
      CRITICAL: bold_red
handlers:
  default:
    class: logging.StreamHandler
    formatter: color
    stream: ext://sys.stdout
loggers:
  uvicorn:
    handlers: [default]
    level: INFO
  uvicorn.error:
    handlers: [default]
    level: INFO
    propagate: true
  uvicorn.access:
    handlers: [default]
    level: INFO
    propagate: true
root:
  handlers: [default]
  level: INFO
```

Run uvicorn with: `uvicorn --port 4002 --host 0.0.0.0 main:app --reload --log-config logging.yaml`

## Security

- Never commit API keys or secrets — use environment variables
- Keep dependencies updated
- Use `.gitignore` to exclude sensitive files
