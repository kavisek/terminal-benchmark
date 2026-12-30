LABEL = terminal-benchmark
TASK ?=
MODEL ?=
JUDGE_MODEL ?=
RUNS ?= 3

.DEFAULT_GOAL := help
TOPIC_RUNS = run_bash run_python run_grep run_argparse run_pandas run_git
MODEL_RUNS = run_deepseek run_glm run_glm_flash run_gpt_oss run_nemotron run_qwen run_gemma
SPEED_RUNS = run_quick run_thorough

.PHONY: help run eval clean run_macos validate_macos $(SPEED_RUNS) $(TOPIC_RUNS) $(MODEL_RUNS)

help:
	@echo "make run                      Build, run, and destroy all tasks in Docker"
	@echo "make run TASK=bash            Run one category"
	@echo "make run TASK=bash/TASK_NAME  Run one task"
	@echo "make eval                     Evaluate a model (optional: MODEL=name JUDGE_MODEL=name RUNS=3 TASK=...)"
	@echo ""
	@echo "Run configurations for make eval (you can add RUNS=, TASK=, MODEL=, JUDGE_MODEL=):"
	@echo "  Speed:  $(SPEED_RUNS)"
	@echo "  Topic:  $(TOPIC_RUNS)"
	@echo "  Model:  $(MODEL_RUNS)"
	@echo ""
	@echo "macOS tasks (run on GitHub, not on this computer):"
	@echo "  make validate_macos         Check the macOS tasks"
	@echo "  make run_macos              Evaluate a model on the macOS tasks"
	@echo ""
	@echo "make clean                    Remove leftover containers and images"

run:
	uv run benchmark/validate.py '$(TASK)'

eval:
	uv run --env-file .env benchmark/eval.py '$(TASK)' --runs $(RUNS) $(if $(MODEL),--model $(MODEL)) $(if $(JUDGE_MODEL),--judge-model $(JUDGE_MODEL))

# MACOS TASKS
# These targets start the workflow on GitHub. They never run the tasks on this computer.
BRANCH ?= $(shell git branch --show-current)

validate_macos:
	gh workflow run macos.yml --ref '$(BRANCH)' -f mode=validate -f task='$(TASK)'

run_macos:
	gh workflow run macos.yml --ref '$(BRANCH)' -f mode=eval -f task='$(TASK)' -f runs='$(RUNS)' -f model='$(MODEL)' -f judge_model='$(JUDGE_MODEL)'

# RUN CONFIGURATIONS
# Each target runs make eval with different defaults. Command-line values take priority.
$(SPEED_RUNS) $(TOPIC_RUNS) $(MODEL_RUNS): eval

run_quick: RUNS = 1
run_thorough: RUNS = 5

run_bash: TASK = bash
run_python: TASK = python3
run_grep: TASK = bash/grep-*
run_argparse: TASK = python3/argparse-*
run_pandas: TASK = python3/pandas-*
run_git: TASK = git

run_deepseek: MODEL = deepseek-ai/DeepSeek-V4.1-Flash
run_glm: MODEL = zai-org/GLM-5.4
run_glm_flash: MODEL = zai-org/GLM-5.3-Flash
run_gpt_oss: MODEL = openai/gpt-oss-120b
run_nemotron: MODEL = nvidia/Nemotron-3.5-Lightning-30B-A3B
run_qwen: MODEL = Qwen/Qwen3.8-27B
run_gemma: MODEL = google/gemma-4-31b-it

clean:
	@docker ps --all --quiet --filter label=$(LABEL) | xargs docker rm --force 2>/dev/null || true
	@docker images --quiet --filter label=$(LABEL) | sort -u | xargs docker image rm --force 2>/dev/null || true
