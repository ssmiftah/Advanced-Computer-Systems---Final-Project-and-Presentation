"""tiersim: trace-driven two-tier (local DRAM / CXL) page-migration simulator.

Interfaces are documented in docs/architecture.md. Public entry points:
    trace.MissTrace, trace.load_champsim_dump
    synthetic.* generators
    memory.SystemParams
    trackers.make_tracker
    policies.make_policy
    engine.simulate
"""
__version__ = "0.2.0"
