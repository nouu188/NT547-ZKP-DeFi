#!/bin/bash
cd /home/devmate/Documents/NT547/code
while ! grep -q CHAIN_DONE results/logs/run_chain.out; do sleep 20; done
echo "=== E1 rerun start $(date -Iseconds)"
./.venv/bin/python bench/run.py --exp E1 > results/logs/E1.log 2>&1
echo "=== E1 rerun exit $? $(date -Iseconds)"
echo E1_DONE
