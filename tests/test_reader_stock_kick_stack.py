import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from stock_kick_stack import verified_stock_kick_stack


def test_verified_stock_kick_subtree():
    assert verified_stock_kick_stack(ROOT)==32
