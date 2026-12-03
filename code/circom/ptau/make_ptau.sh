#!/bin/bash
# Local (non-ceremony) BN254 powers of tau, 2^16, used as fallback. Run from the ptau/ directory.
set -e
export NODE_OPTIONS=--max-old-space-size=16384
snarkjs powersoftau new bn128 16 pot16_0000.ptau -v
snarkjs powersoftau contribute pot16_0000.ptau pot16_0001.ptau --name="NT547 local contribution 1" -e="$(head -c 64 /dev/urandom | base64)"
snarkjs powersoftau verify pot16_0001.ptau
snarkjs powersoftau prepare phase2 pot16_0001.ptau pot16_final.ptau -v
snarkjs powersoftau verify pot16_final.ptau
echo PTAU_DONE
