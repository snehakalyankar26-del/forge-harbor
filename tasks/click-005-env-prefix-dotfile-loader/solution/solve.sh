#!/bin/bash
set -euo pipefail

cd /app
git apply --check /solution/feature.patch
git apply /solution/feature.patch
pip install --no-cache-dir --no-deps --no-build-isolation -e .
