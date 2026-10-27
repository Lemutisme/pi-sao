Vendored from https://github.com/google-research/camel-prompt-injection at f083b6b396399d3b3c7f2ddaf613a5945eaf32d8 (Apache-2.0), unmodified.
Core: __init__.py, interpreter/, capabilities/, security_policy.py, quarantined_llm.py, conditional_cache.py.
AgentDojo support: system_prompt_generator.py, pipeline_elements/{__init__,agentdojo_function}.py,
pipeline_elements/security_policies/*.py (need the "agentdojo" extra).
pyproject.toml is ours: it makes the subset installable without upstream's LLM-SDK dependencies.
