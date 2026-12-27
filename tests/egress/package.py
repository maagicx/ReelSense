"""Produce a standalone Windows PowerShell 5.1 transfer file."""
from pathlib import Path
import sys

here = Path(__file__).parent
source = (here / "pilot.ps1").read_text().replace("__PROGRAM__", (here / "probe.py").read_text())
Path(sys.argv[1]).write_bytes(source.replace("\n", "\r\n").encode("ascii"))
