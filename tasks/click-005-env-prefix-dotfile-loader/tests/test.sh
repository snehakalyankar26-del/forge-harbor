#!/bin/bash
set -u

mkdir -p /logs/verifier
cd /app

pytest \
  -o addopts="-m 'not stress'" \
  -q \
  --junitxml=/logs/verifier/junit.xml \
  /tests/test_feature_env_prefix_dotfile_loader.py \
  /app/tests || true

python /tests/grade.py /tests /logs/verifier/junit.xml /logs/verifier
