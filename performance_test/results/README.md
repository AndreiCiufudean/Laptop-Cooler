# Test results

Exported from `CoolerTest.exe` on the real laptop, 1 and 2 January 2027. `summary.csv` has one line per run
and stage. Each folder has the run's settings and its second-by-second samples. What they mean is in
[the results page](../../docs/results.md).

| Run | Setup | Use |
|---|---|---|
| `20270101-230156-full-desk` | Flat on the desk | **Main comparison** |
| `20270102-002329-full-fans-on` | Cooler at 10 V, rubber seal | **Main comparison** |
| `20270101-220526-quick-desk` | Flat on the desk | Older test load. Compare only with the next two |
| `20270101-221923-quick-fans-off` | Cooler, fans off | Same |
| `20270101-223311-quick-fans-on` | Cooler at 7.25 V, no rubber | Same |
| `20270102-000038-quick-fans-on` | Cooler at 10 V, rubber seal | 2-minute check. Its warning about the graphics card waiting was an error in the program |

`python3 plot.py` redraws the two charts on the results page.
