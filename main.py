#!/usr/bin/env python
"""Convenience root entrypoint for LinkedIn Lead Generation System."""
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)

from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from src.cli import main

if __name__ == "__main__":
    main()
