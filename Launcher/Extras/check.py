"""Loads each package named, so that an extra which cannot work here says so at once."""
import importlib
import sys

for name in sys.argv[1:]:
    importlib.import_module(name)
