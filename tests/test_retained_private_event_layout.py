"""Private completion record cleanup in the actual retained layout."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_retained_lifecycle_layout import verify_retained

def test_private_event_layout():
    one=combined('--with-live-diagnostics-private-event')
    two=combined('--with-live-diagnostics-private-event')
    verify_retained(one,two,private=True)
    assert (one/'task-tail-route.bin').stat().st_size==60
    assert (one/'task-loop-route.bin').stat().st_size==94
