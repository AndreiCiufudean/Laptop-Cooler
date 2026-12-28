"""Run every heat test and write results/summary.json plus figures.

python3 run_all.py        (under a minute on one core)
"""
import json
import time
from pathlib import Path

import body_study
import electronics_study
import flow_input
import laptop_study

OUT = Path(__file__).resolve().parent / "results"


def main():
    start = time.time()
    OUT.mkdir(exist_ok=True)
    flow = flow_input.load()
    laptop = laptop_study.run(flow, OUT)
    recirculation = flow["recirculation"] if flow["recirculation"] is not None else 0.15
    exhaust = laptop["loads"]["full_load"][f"cooler_{laptop_study.p.FAN_BASE}"]["exhaust_gpu_C"]["median"]
    body = body_study.run(recirculation, exhaust, OUT)
    summary = dict(airflow_input=flow, laptop=laptop, printed_body=body, electronics=electronics_study.run(OUT))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(f"flow input: {flow['status']}; done in {time.time() - start:.0f} s")


if __name__ == "__main__":
    main()
