"""Shared pytest setup: the suite must stay deterministic and offline."""

import os

# Never call a live LLM from tests, even if an API key is present in the shell.
os.environ["DMASTER_FORCE_OFFLINE"] = "1"
