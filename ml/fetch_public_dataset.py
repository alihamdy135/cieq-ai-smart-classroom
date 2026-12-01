#!/usr/bin/env python3
"""Download the public KU Leuven classroom file when network access is available."""
from pathlib import Path
import hashlib
import urllib.request

URL = "https://rdr.kuleuven.be/api/access/datafile/263483"
EXPECTED_MD5 = "8ea1fa66a93b20195b24b31eb6864235"
DESTINATION = Path(__file__).resolve().parent / "data" / "FullDataset_CombinedSimple.csv"

request = urllib.request.Request(URL, headers={"User-Agent": "CIEQ-AI educational research prototype"})
with urllib.request.urlopen(request, timeout=60) as response:
    data = response.read()
digest = hashlib.md5(data).hexdigest()
if digest != EXPECTED_MD5:
    raise SystemExit(f"File checksum mismatch: expected {EXPECTED_MD5}, received {digest}")
DESTINATION.write_bytes(data)
print(f"Downloaded {len(data):,} bytes to {DESTINATION}")

