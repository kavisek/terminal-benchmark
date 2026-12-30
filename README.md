# Terminal Benchmark

## Purpose

Terminal Benchmark is a dataset and evaluation tool that measures how well a large language model (LLM) uses the `bash`, `python3`, and `zsh` tools. It has 39 tasks that run in Docker, such as searching files with `grep`, repairing Git repositories, building command-line interfaces with `argparse`, and transforming data with pandas. It also has 15 macOS tasks that run on GitHub Actions, such as finding files and apps, using AppleScript, and reading memory and CPU use. Each tool call runs in a sandbox without network access, and a script checks the final state of the sandbox. It is for engineers who compare models or build agents that run commands.

## QuickStart

These steps check that every Docker task in the dataset works on your computer. They don't call a model, so you don't need an API key.

Before you begin, install the following tools:

- [Docker](https://docs.docker.com/get-started/get-docker/)
- [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs Python and the packages that the scripts need
- Git and Make

To run the dataset, do the following:

1. Start Docker.

2. Clone the repository and go to its directory:

   ```sh
   git clone https://github.com/kavisek/terminal-benchmark.git
   cd terminal-benchmark
   ```

3. Run all Docker tasks:

   ```sh
   make run
   ```

   The first run also builds the sandbox images. The last line of the output is similar to the following:

   ```text
   2026-12-30 02:32:30 INFO:  39 of 39 tasks are valid
   ```

For each task, the command checks that the reference solution passes, and that known wrong solutions fail.

## Use Cases

### Evaluate a Model

To measure how well a model solves the tasks, run them through the Crusoe inference API.

> **Caution:** These commands send requests to a paid API. By default, each task runs three times, and a second model judges each run.

1. Copy the example environment file:

   ```sh
   cp env.example .env
   ```

2. In the `.env` file, set `CRUSOE_API_KEY` to your API key. To create a key, see [Getting Started with Serverless Inference](https://docs.crusoecloud.com/quickstart/getting-started-with-serverless-inference).

3. Run the four `grep` tasks:

   ```sh
   make run_grep
   ```

   The output ends with a results table that is similar to the following:

   ```text
   Task                           Passed  Rate  Judge  Calls  Invalid  Time  Tokens in  Tokens out  Errors
   -----------------------------  ------  ----  -----  -----  -------  ----  ---------  ----------  ------
   bash/grep-failed-retries          3/3  100%    5.0    2.3        0  5.2s      8,583       2,424       0
   bash/grep-function-callers        3/3  100%    4.3    4.0        0  5.1s     10,579       1,776       0
   bash/grep-leaked-tokens           3/3  100%    5.0    5.0        0  6.4s     16,626       2,977       0
   bash/grep-missing-strict-mode     3/3  100%    4.3    4.3        0  5.0s     12,510       2,255       0
   -----------------------------  ------  ----  -----  -----  -------  ----  ---------  ----------  ------
   bash (all)                      12/12  100%    4.7    3.9        0  5.5s     48,298       9,432       0
   TOTAL                           12/12  100%    4.7    3.9        0  5.5s     48,298       9,432       0

   2026-12-30 02:37:47 INFO:  Model tokens: 48,298 in, 9,432 out
   2026-12-30 02:37:47 INFO:  Judge tokens: 17,429 in, 6,083 out
   ```

4. To run every Docker task, use `make eval`.

`Rate` is the share of runs with a correct final result. `Judge` is the mean score, from 1 to 5, that the judge model gives to the approach. The token counts are totals for all runs, and the judge's tokens are listed separately. For the other columns, see [Evaluate a Model](benchmark/README.md#evaluate-a-model) in the benchmark guide.

### Compare Models

To compare models, run the same tasks with each one, and use a judge that isn't one of the models that you compare:

```sh
make eval MODEL=MODEL_NAME JUDGE_MODEL=JUDGE_MODEL_NAME
```

Replace the following:

- `MODEL_NAME`: the ID of the model to test, for example `zai-org/GLM-5.4`.
- `JUDGE_MODEL_NAME`: the ID of the model that scores each run.

The first two lines of the output show both models. Compare the `TOTAL` row of each run.

### Run the macOS Tasks

To measure how well a model finds its way around a Mac, run the macOS tasks on GitHub Actions. Docker can't run macOS, so these tasks use a macOS runner that GitHub deletes after each job. The scripts refuse to run them on your computer.

Before you begin, install the [GitHub CLI](https://cli.github.com/) and sign in. The workflow file must be on the default branch of the repository.

1. Add your Crusoe API key to the repository as a secret. The command prompts you for the value:

   ```sh
   gh secret set CRUSOE_API_KEY
   ```

2. Check the tasks without calling a model:

   ```sh
   make validate_macos
   ```

3. Evaluate a model. This command sends requests to a paid API:

   ```sh
   make run_macos RUNS=1
   ```

4. Watch the run, and then download its results:

   ```sh
   gh run watch
   gh run download
   ```

The commands use the version of your current branch that is on GitHub, so push your changes first. The workflow also checks the tasks, without calling a model, when you push a change to them.

### Review a Failed Run

To find out why a model failed a task, open the results of the run. Each run writes a file to `output/TIMESTAMP-RUN_ID/results.json`, and the output shows its path. For each run of a task, the file has the tool calls, their output, the `verify` result, and the reason for the judge score.

If `stop_reason` is `max_calls`, the model reached the limit on tool calls for that task before it finished.

### Add a Task

To measure another skill, add a task to the dataset. Each task is one `task.yaml` file with a prompt, a setup script, a reference solution, wrong solutions, a `verify` script, and instructions for the judge. For the steps, see [Add a Task](benchmark/README.md#add-a-task) in the benchmark guide.

## Architecture

The following diagram shows how `make eval` runs one Docker task. The model never has direct access to your computer: the evaluator runs each tool call in the sandbox.

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 40, "rankSpacing": 60}}}%%
flowchart LR
    user([You]):::entry -->|make eval| evaluator[Evaluator]:::service
    subgraph host [Your computer]
        tasks[(Task files)]:::data -->|prompt| evaluator
        evaluator -->|tool calls| sandbox[Docker sandbox]:::service
        evaluator -->|scores| results[(Results file)]:::data
    end
    evaluator -->|messages| model[Tested model]:::external
    evaluator -->|transcript| judge[Judge model]:::external

    classDef entry fill:#e8f0fe,stroke:#1a73e8,color:#174ea6,stroke-width:2px
    classDef service fill:#e6f4ea,stroke:#188038,color:#0d652d,stroke-width:2px
    classDef data fill:#fef7e0,stroke:#b06000,color:#6b3a00,stroke-width:2px
    classDef external fill:#f1f3f4,stroke:#5f6368,color:#202124,stroke-width:2px,stroke-dasharray:5 3
    style host fill:none,stroke:#80868b,stroke-dasharray:4 4
```

For each run of a task, the evaluator does the following:

1. It starts a new container and runs the `setup` script from the task file.
2. It sends the prompt to the tested model, runs each tool call in the container, and returns the output to the model.
3. It runs the `verify` script in the container. This result alone decides whether the run passes.
4. It removes the container, and then sends the transcript to the judge model for a score.
5. It writes the scores and the transcript to the results file.

The API key stays on your computer and is never sent to the container.

## Commands

| Command | Description |
|---|---|
| `make help` | List the commands |
| `make run` | Check the dataset without calling a model |
| `make eval` | Evaluate a model on all Docker tasks |
| `make run_quick`, `make run_thorough` | Evaluate with 1 or 5 runs per task |
| `make run_bash`, `make run_python` | Evaluate one category |
| `make run_grep`, `make run_argparse`, `make run_pandas`, `make run_git` | Evaluate one topic |
| `make run_deepseek`, `make run_glm`, `make run_glm_flash`, `make run_gpt_oss`, `make run_nemotron`, `make run_qwen`, `make run_gemma` | Evaluate a specific model |
| `make validate_macos` | Check the macOS tasks on GitHub Actions without calling a model |
| `make run_macos` | Evaluate a model on the macOS tasks on GitHub Actions |
| `make clean` | Remove containers and images that a stopped run left behind |

> **Note:** `make run` is free, but every command that starts with `run_` calls a paid API.

## Configuration

Add the following variables to a `make` command, for example `make run_pandas RUNS=1`:

| Variable | Default | Description |
|---|---|---|
| `TASK` | All tasks in the suite | A category, a task ID, or a pattern, such as `bash`, `bash/largest-file`, or `'python3/pandas-*'` |
| `RUNS` | `3` | The number of times that an evaluation runs each task |
| `MODEL` | `CRUSOE_MODEL` | The model to test |
| `JUDGE_MODEL` | `CRUSOE_JUDGE_MODEL` | The model that scores each run |

Set the following variables in the `.env` file:

| Variable | Default | Description |
|---|---|---|
| `CRUSOE_API_KEY` | Required for `make eval` | Your Crusoe API key |
| `CRUSOE_MODEL` | `deepseek-ai/DeepSeek-V4.1-Flash` | The model to test if you don't set `MODEL` |
| `CRUSOE_JUDGE_MODEL` | `deepseek-ai/DeepSeek-V4.1-Flash` | The judge model if you don't set `JUDGE_MODEL` |
| `CRUSOE_BASE_URL` | `https://api.inference.crusoecloud.com/v1` | The URL of an API that is compatible with OpenAI chat completions |

## Development

The code is in the `benchmark` directory: `validate.py` checks the dataset, `eval.py` evaluates a model, and `run_macos.py` does both for the macOS tasks on GitHub Actions. After you change the code, format it, and then check the dataset:

```sh
uvx black benchmark/*.py
uvx isort --profile black benchmark/*.py
make run
```

## Clean Up

Each run removes its own containers and images, even if you press Control+C. If a run is stopped in another way, remove what it left behind:

```sh
make clean
```

Results stay in the `output` directory until you delete them. Git ignores this directory.

## Related Links

- [Benchmark guide](benchmark/README.md): the task format, the results format, and the sandbox environments.

## License

This project is licensed under the [MIT License](LICENSE).

## References

- [Demystifying Evals for AI Agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents): how to design tasks and graders for agents.
- [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685): how well a model can judge other models, and the biases to expect.
- [Docker Engine Security](https://docs.docker.com/engine/security/): how containers isolate processes, and the limits of that isolation.
- [Running Scripts with uv](https://docs.astral.sh/uv/guides/scripts/): how the benchmark scripts declare their own dependencies.
