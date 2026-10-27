"""End-to-end benchmark harness for NLIP-Guard.

The system under test (gateway, Q worker, Pi planner) is unchanged by the harness. The harness
owns everything outside it: the environment the tools act on (served over NLIP), the episodes and
their injections, the oracles, and the metrics.
"""
