# -*- coding: utf-8 -*-
"""Main entry point for Auto Video Editor AI Application."""

import sys
import os

# Ensure current directory is on python path
app_dir = os.path.dirname(os.path.abspath(__file__))
if app_dir not in sys.path:
    sys.path.insert(0, app_dir)

from gui.app_window import run_gui

if __name__ == "__main__":
    run_gui()
