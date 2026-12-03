#!/bin/bash
cd /home/devmate/Documents/NT547/code
for e in E1 E2 E3 E4; do
  echo "=== $e start $(date -Iseconds)"
  ./.venv/bin/python bench/run.py --exp $e > results/logs/$e.log 2>&1
  echo "=== $e exit $? $(date -Iseconds)"
done
echo CHAIN_DONE
