#!/usr/bin/env python3
"""Measure levels inside a synchronized Phase 9 CLEAN_ACTIVE window."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.io import wavfile


def dbfs(value):
    return float(20*np.log10(max(float(value),1e-15)))


def clean_bounds(report, frames, rate):
    starts=[event["seconds"] for event in report["events"] if event["phase"]==4]
    ends=[event["seconds"] for event in report["events"] if event["phase"]==5]
    if len(starts)!=1 or len(ends)!=1 or not 0<=starts[0]<ends[0]<=frames/rate:
        raise ValueError("report does not contain one bounded CLEAN_ACTIVE interval")
    return int(np.ceil(starts[0]*rate)),int(np.floor(ends[0]*rate))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture",type=Path);parser.add_argument("session_report",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    if args.output.exists():parser.error(f"refusing to overwrite {args.output}")
    report=json.loads(args.session_report.read_text())
    digest=hashlib.sha256(args.capture.read_bytes()).hexdigest()
    if digest!=report.get("capture_sha256"):raise ValueError("capture SHA-256 does not match session report")
    rate,samples=wavfile.read(args.capture)
    if rate!=48000 or samples.ndim!=2 or samples.shape[1]!=2 or samples.dtype!=np.int32:
        raise ValueError("capture is not stereo int32 48 kHz")
    start,end=clean_bounds(report,len(samples),rate)
    values=samples[start:end].astype(np.float64)/np.iinfo(np.int32).max
    channels=[]
    for index in range(2):
        channel=values[:,index];rms=np.sqrt(np.mean(channel*channel))
        channels.append({"channel":index,"rms_dbfs":dbfs(rms),
            "peak_dbfs":dbfs(np.max(np.abs(channel))),"dc":float(np.mean(channel))})
    correlation=float(np.corrcoef(values[:,0],values[:,1])[0,1]) if np.any(values) else 0.0
    result={"schema":"line6-tt-phase9-window-stats-v1","capture_sha256":digest,
        "start_frame":start,"end_frame":end,"frames":end-start,
        "duration_seconds":(end-start)/rate,"channels":channels,
        "interchannel_correlation":correlation,"clean_path_proven":False,
        "note":"Uncontrolled-input level statistics; not calibrated response or noise-floor evidence."}
    args.output.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(f"report={args.output} frames={end-start}")


if __name__=="__main__":main()
