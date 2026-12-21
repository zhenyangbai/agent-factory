.PHONY: test eval eval-smoke eval-full ui run validate-atif bench-harbor

test:
	pytest tests/tools tests/services

eval: eval-smoke

eval-smoke:
	adk eval agents/factory evals/smoke.evalset.json \
		--config_file_path evals/eval_config.json \
		--print_detailed_results

eval-full:
	adk eval agents/factory evals/smoke.evalset.json \
		--config_file_path evals/eval_config.json \
		--num_runs 3 \
		--parallelism 4 \
		--print_detailed_results

ui:
	AGY_ADC_AUTH=true agents-cli ui

run:
	AGY_ADC_AUTH=true adk run agents/factory

validate-atif:
	python -m harbor.utils.trajectory_validator $(TRAJECTORY)

bench-harbor:
	harbor run \
		--agent-import-path evals.harbor.egm_agent:AgentFactoryEgmHarborAgent \
		--dataset evals/harbor/tasks \
		--n-concurrent 2
