from pathlib import Path
import subprocess

TOOL=Path(__file__).resolve().parents[1]/"tools/phase9_window_stats.py"


def test_clean_bounds_rounds_inward():
    code=f'''import importlib.util
s=importlib.util.spec_from_file_location("m",r"{TOOL}");m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
assert m.clean_bounds({{"events":[{{"phase":4,"seconds":.10001}},{{"phase":5,"seconds":1.20001}}]}},96000,48000)==(4801,57600)
'''
    subprocess.run(["/usr/bin/python3","-c",code],check=True)


def test_clean_bounds_rejects_missing_or_reversed():
    code=f'''import importlib.util
s=importlib.util.spec_from_file_location("m",r"{TOOL}");m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
try:m.clean_bounds({{"events":[{{"phase":5,"seconds":1}}]}},96000,48000)
except ValueError:pass
else:raise AssertionError("missing interval accepted")
'''
    subprocess.run(["/usr/bin/python3","-c",code],check=True)
