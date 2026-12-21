# Harbor Pre-Canary Benchmarks for Agent Factory

This directory packages sanitized historical SSM issues as [Harbor](https://docs.harborframework.com/)
benchmark tasks paired with `AgentFactoryEgmHarborAgent` (`capabilities.atif = true`).

## Usage

Run the Agent Factory EGM pipeline against the benchmark suite (against `zy-af-factory-dev`):

```bash
export AGENT_ENGINE_RESOURCE="projects/941930897449/locations/us-central1/reasoningEngines/1312808912105242624"
make bench-harbor
```

Inspect resulting ATIF v2.0 trajectories and pass/fail verdicts:

```bash
harbor view
# or
make ui
```
