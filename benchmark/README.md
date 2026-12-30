# Tool Call Benchmark

This dataset measures how well a model uses the `bash`, `python3`, and `zsh`
tools. Each task runs in a new sandbox and is scored by the final state of the sandbox,
not by the text of the tool call. The `macos` tasks run on GitHub Actions, and all
other tasks run in Docker.

| Category | Tool | Measures |
|---|---|---|
| `bash` | `bash` | Finding files, searching text with `grep`, changing files, and writing scripts |
| `python3` | `python3` | Processing data, fixing code, writing modules, building command-line interfaces with `argparse`, and using pandas |
| `git` | `bash` | Searching history, recovering and repairing branches, resolving conflicts, and rewriting commits |
| `macos` | `zsh` | Finding files, apps, and settings on a Mac, using AppleScript, starting scripts at login, and reading memory, CPU, and GPU use |

## Before You Begin

Install [uv](https://docs.astral.sh/uv/) and Docker, and make sure that Docker is
running.

## Run the Tasks

From the repository root, run one of the following commands:

| Command | Description |
|---|---|
| `make run` | Run all Docker tasks |
| `make run TASK=bash` | Run all tasks in a category |
| `make run TASK=bash/rename-extensions` | Run one task |
| `make clean` | Remove containers and images left by a run that was killed |

`make run` builds an image for each shared environment, runs each attempt in its own
container, and then removes all containers and images. Docker keeps the build cache,
so later builds are fast.

**Note:** These commands run the scripts stored in the dataset. They don't call a
model.

For each task, the validator checks that the reference solution passes, and that
making no tool call and each known wrong solution fail.

## Evaluate a Model

`make eval` sends each prompt to a model through the Crusoe inference API, runs the
model's tool calls in the sandbox, and scores the result with the `verify` script.

1. In the `.env` file in the repository root, set `CRUSOE_API_KEY`.
2. Run the following command:

   ```bash
   make eval MODEL=MODEL_NAME
   ```

   Replace `MODEL_NAME` with the model ID. For a self-serve deployment, use the
   deployment alias. To run fewer tasks, add `TASK=CATEGORY` or `TASK=CATEGORY/NAME`.

If you omit `MODEL`, the command uses `CRUSOE_MODEL` from the `.env` file, and then
`deepseek-ai/DeepSeek-V4.1-Flash`.

**Note:** This command sends requests to a paid API.

By default, the command runs each task 3 times, because a model can give a different
answer each time. To change the number, add `RUNS=NUMBER`. At the end, the command
prints a table with the following columns for each task, each category, and the total:

| Column | Description |
|---|---|
| `Passed` | Runs that passed, out of the runs that were scored |
| `Rate` | The pass rate |
| `Judge` | The mean score from the judge model, from 1 to 5 |
| `Calls` | The mean number of tool calls per run |
| `Invalid` | The total number of invalid tool calls |
| `Time` | The mean time per run |
| `Tokens in` | The total input tokens that the model used in all runs |
| `Tokens out` | The total output tokens that the model used in all runs |
| `Errors` | Runs that weren't scored because of an error |

After the table, the command prints the total tokens for the model and for the judge.
Each request sends the whole conversation again, so input tokens grow with each tool
call. Runs with errors aren't included in the token counts.

API and container errors are reported separately and don't affect the pass rate.

### Run Configurations

The `Makefile` has a target for each common configuration of `make eval`:

| Targets | What they change |
|---|---|
| `run_quick`, `run_thorough` | Run each task 1 time or 5 times |
| `run_bash`, `run_python`, `run_grep`, `run_argparse`, `run_pandas`, `run_git` | Run only the tasks for that topic |
| `run_deepseek`, `run_glm`, `run_glm_flash`, `run_gpt_oss`, `run_nemotron`, `run_qwen`, `run_gemma` | Use a different model |

To combine configurations, add variables to one target. For example, the following
command runs the pandas tasks once with a different model:

```bash
make run_pandas RUNS=1 MODEL=zai-org/GLM-5.4
```

To add a configuration, add the target name to one of the lists in the `Makefile`, and
then set its variables. `TASK` accepts a pattern, such as `python3/pandas-*`.

## Run the macOS Tasks

The macOS tasks run only on macOS runners that GitHub hosts. `make run` and `make eval`
leave them out, and `run_macos.py` stops with an error on any other computer. To start
the `.github/workflows/macos.yml` workflow, use the following commands:

| Command | Description |
|---|---|
| `make validate_macos` | Check the tasks without calling a model |
| `make run_macos` | Evaluate a model with a paid API |

Both commands accept `TASK`, for example `TASK='macos/applescript-*'`. `make run_macos`
also accepts `RUNS`, `MODEL`, and `JUDGE_MODEL`, and needs the `CRUSOE_API_KEY`
repository secret. The workflow saves the `output` folder as an artifact of the run.

Each tool call runs with `sandbox-exec` and the profile in
`benchmark/environments/macos/sandbox.sb`. A command can read system files and a
temporary home folder, and can write only to temporary folders. It can't use the network,
control other apps, load launch agents, or read the API key. Before each run, the script
tries to break these limits, and stops if an attempt works.

The sandbox has the following effects on tasks:

- AppleScript works, but Standard Additions and commands to other apps don't.
- A task about startup checks the launch agent file and runs its command. It doesn't
  load the agent or sign in again.
- `top`, `ps`, Spotlight, and live GPU data aren't available. The GPU task and one of the
  usage tasks read saved command output instead.

## Judge Model

After each run, a judge model reads the task, the `scorer.instructions` field, and the
model's tool calls and messages, and then gives a score from 1 to 5 with a reason. The
two results measure different things:

- `verify` checks whether the final result is correct. Only `verify` affects the pass
  rate.
- The judge scores the quality of the approach. It doesn't see the `verify` result.

The default judge is `deepseek-ai/DeepSeek-V4.1-Flash`. To use a different model, add
`JUDGE_MODEL=MODEL_NAME`, or set `CRUSOE_JUDGE_MODEL` in the `.env` file. If the judge
fails, the run still counts, and its score is left out of the mean.

**Note:** A model that judges its own work can score it too high. To compare models, use
a judge that isn't one of the models that you compare.

## View the Results

Each `make run` or `make eval` run writes its results to `output/TIMESTAMP-RUN_ID/results.json` in the
repository root. Git ignores the `output` folder.

For `make run`, the file contains the model (always `null`), the run status (`completed`, `interrupted`, or `failed`), the number
of valid and invalid tasks, and the following fields for each task:

| Field | Description |
|---|---|
| `id` | The task ID |
| `valid` | Whether every attempt had the expected result |
| `errors` | The problems found |
| `attempts` | The result, duration, exit codes, and output of each attempt |

In `attempts`, `passed` is the result of the `verify` script. In a valid task, `passed`
is `true` only for the `solution` attempt. Each output is limited to 10,000 characters.

For `make eval`, the file contains the model, the pass rate, call and token counts, and
the full message history for each run of each task.

## Task Format

Each task has its own folder, which contains a `task.yaml` file:
`benchmark/CATEGORY/NAME/task.yaml`. All of the following fields are required:

| Field | Description |
|---|---|
| `id` | `CATEGORY/NAME`, which must match the folder path |
| `tool` | The name of a tool in `tools.json` |
| `environment` | The name of a folder in `benchmark/environments` |
| `difficulty` | `easy`, `medium`, or `hard` |
| `max_calls` | The maximum number of tool calls to allow the model |
| `prompt` | The user message to send to the model |
| `setup` | A bash script that creates the starting files |
| `solution` | A reference tool input that passes |
| `wrong_solutions` | Plausible tool inputs that must fail |
| `verify` | A bash script that exits with status 0 if the task passes |
| `scorer.instructions` | What the judge model rewards and penalizes for this task |

**Caution:** Send the model only `prompt` and the matching definition from
`tools.json`. The other fields reveal the answer.

## Manage Environments

Each folder in `benchmark/environments` defines one shared environment:

| Environment | Contents |
|---|---|
| `base` | Alpine Linux, Python 3.15, bash, and GNU command-line tools |
| `pandas` | The same as `base`, plus pandas, NumPy, and openpyxl |
| `git` | The same as `base`, plus Git, Perl, diff, and patch |
| `macos` | A `sandbox-exec` profile instead of a `Dockerfile`. Only for tasks in the `macos` category |

A run builds only the environments that the selected tasks use.

To add an environment, create `benchmark/environments/NAME/Dockerfile`, and then set
`environment: NAME` in each task that uses it. An environment must provide `bash`,
`timeout`, `python3`, a non-root user, and a writable `/workspace` working directory,
and it must keep the container running.

## Add a Task

1. Copy an existing task folder, and then update `id` and the other fields in
   `task.yaml`. Use literal blocks (`|`) for scripts.
2. Set `environment` to the environment that the task needs.
3. State every requirement that `verify` checks in `prompt`.
4. Add at least one mistake that a model is likely to make to `wrong_solutions`.
5. Run `make run TASK=CATEGORY/NAME`. For a macOS task, push your branch, and then run
   `make validate_macos TASK=macos/NAME`.
