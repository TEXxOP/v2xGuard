"""Test suite for the week-1 deterministic safety baseline.

Run with::

    PYTHONPATH=src python3 -m unittest discover -s tests -t . -v

Standard-library ``unittest`` rather than pytest, because the target environment for this
project is a bare Python 3.10 install with numpy and nothing else. A test suite that cannot
be executed on the machine that has to reproduce the results is not a check, it is a claim.
"""
