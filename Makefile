.PHONY: test eval eval-smoke eval-full web run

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

web:
	AGY_ADC_AUTH=true adk web agents/factory

run:
	AGY_ADC_AUTH=true adk run agents/factory
