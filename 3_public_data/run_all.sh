#!/usr/bin/env bash
# 테스트 → 전체 변환 → 결과 검증을 차례로 돌린다. 하나라도 실패하면 거기서 멈춘다.
# 사용: ./run_all.sh            전부
#       ./run_all.sh --only meld   run_all.py에 넘길 옵션을 그대로 적는다(검증은 항상 전체)
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"

echo "== 1/3 테스트"
"$PYTHON" -m unittest discover -s tests
echo "== 2/3 변환"
"$PYTHON" run_all.py "$@"
echo "== 3/3 검증"
"$PYTHON" verify_outputs.py
