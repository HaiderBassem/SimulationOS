"""Simulation Core: the shared base of the SimulationOS desktop (ADR 0022).

Modules read the machine's state and return dataclasses; none of them
changes anything. The `simos` command is the stable contract for everything
else (the bar, shell scripts, Settings, the command center, CI); its JSON
fields are documented in docs/core.md and are only ever added to.
"""
API = 1          # bumped only if a JSON field is ever removed or renamed

# Exit codes of `simos`
OK, PROBLEM_FOUND, USAGE, UNAVAILABLE = 0, 1, 2, 3
