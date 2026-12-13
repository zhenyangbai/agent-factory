.PHONY: test eval web run

test:
	pytest tests/tools tests/services

eval:
	adk eval agents/factory evals/smoke.evalset.json

web:
	AGY_ADC_AUTH=true adk web agents/factory

run:
	AGY_ADC_AUTH=true adk run agents/factory
