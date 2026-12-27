"""Tests must never touch the game that is saved on this computer."""

import os

os.environ["MANDATE_AUTOSAVE"] = "off"
