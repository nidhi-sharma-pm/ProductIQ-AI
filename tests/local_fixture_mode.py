"""Explicit local-fixture mode for historical EDA/regression tests.

Public clones deliberately lack these private fixtures. Portable deployment tests
in test_cloud_deployment.py run independently with synthetic data and paid AI off.
"""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

_environment=None


def setUpModule():
    global _environment
    root=Path(__file__).resolve().parents[1]
    required=['data/raw/customer_complaints.csv','data/raw/train.csv','data/processed/cfpb_cleaned.csv','data/processed/banking77_cleaned.csv']
    if any(not (root/name).is_file() for name in required):
        raise unittest.SkipTest('Private local fixture datasets are intentionally absent. Public demo deployment tests still run.')
    _environment=patch.dict(os.environ,{'PRODUCTIQ_DATA_MODE':'local','PRODUCTIQ_ENABLE_PAID_AI':'false'})
    _environment.start()


def tearDownModule():
    if _environment is not None:
        _environment.stop()
