"""V2X-Guard: reproducible simulation and evaluation platform for V2X misbehavior detection.

Week-1 scope (deterministic safety study, no generative model in the loop):

    Module 1  simulation      -- blind-intersection digital twin
    Module 2  msglab          -- CAM-like message laboratory (noise, loss, attacks)
    Module 3  detect + safety -- baseline detectors and deterministic safety policy
              experiment      -- frozen factorial protocol and metric aggregation

The agent layer (evidence store, typed tools, guardrails) is intentionally NOT part of
this package yet: the synopsis requires a complete non-agentic safety baseline first.
"""

__version__ = "0.1.0"

# Software-version string recorded in every run manifest for provenance.
SOFTWARE_VERSION = f"v2xguard-{__version__}"

__all__ = ["__version__", "SOFTWARE_VERSION"]
