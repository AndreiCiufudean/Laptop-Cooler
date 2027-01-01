# Cooler performance test

A Windows program that puts the same load on the laptop every time, records the sensors once per
second, and shows how the cooler changes temperature, speed and power.

![The results page comparing three setups, with made-up numbers](../docs/performance_test.png)

*The numbers in this picture are made up by the program's simulation mode. They are not measurements.*

## Set up, once

1. Install the PawnIO driver. Windows needs it before a program can read the Ryzen's temperature and
   power. In PowerShell: `winget install --id namazso.PawnIO -e --source winget`, or use the
   [installer](https://github.com/namazso/PawnIO.Setup/releases).
2. Get `CoolerTest.exe` (see [Build](#build)). It needs nothing else installed.

The program asks for administrator rights, because the sensors need them. Windows may warn about an
unknown publisher, because the file is not signed: choose **More info**, then **Run anyway**.
FACEIT's anti-cheat is [reported to block PawnIO](https://github.com/Rem0o/FanControl.Releases/issues/3516).
If you use it, uninstall PawnIO after testing.

## Run a test

1. Plug in the charger and let the battery fill up. Charging adds heat.
2. Close games, browsers and other sensor programs such as iCUE or HWiNFO.
3. Open `CoolerTest.exe`. Its page opens in the browser.
4. Run **Quick check** first and see that CPU and GPU both show temperature, power and clock speed.
5. Choose the real test, how the laptop is standing, the room temperature and the Fn+Q mode. Press **Start the test**.
6. Leave the laptop alone until it ends. Then let it idle for 10 minutes before the next setup.

| Test | Load | Time |
|---|---|---|
| Quick check | 2 min full load | 3 min |
| Low load | 10 min with CPU at 15 %, GPU at 10 % | 12 min |
| Load spikes | 30 s full and 30 s light load, 12 times | 16 min |
| High load | 15 min CPU and GPU at full load | 20 min |
| One side at a time | 8 min CPU only, then 8 min GPU only | 24 min |
| Full session | 8 min low, 8 min spikes, 15 min high | 38 min |

To judge the cooler, run **High load** in each setup: desk, lifted about 3 cm, on the cooler with
fans off, and with fans on. Repeat the desk run at the end. If it differs by more than 2 °C from the
first one, the conditions changed and the comparison is weaker.

The tests are defined in [`src/Tests.cs`](src/Tests.cs).

## Read the results

- The table averages the last 5 minutes of a part, or its last half if it is shorter than 10 minutes.
  For spikes it only counts the full-load moments.
- **Work done** is the best measure of speed. It counts the calculations finished per second, so it
  drops when the laptop slows itself down.
- At full load the laptop may stay at the same temperature and run faster instead. That is also a win.
- A note appears when a run is hard to compare: battery power, a warm start, a CPU held at low power, or a
  graphics card that waited for work.
- Temperature differences are corrected for the room temperature when both runs have one.
- **Power** is what the CPU and GPU report. It leaves out the screen, the cooler and charger losses.
- Laptop fan speed is not shown, because this program does not read Lenovo's fan controller.

The load is heavier and steadier than most games, so temperatures can be higher than in a game.
Compare setups with each other, not with a game.

Runs are saved in a `Results` folder beside `CoolerTest.exe`, one folder each, with `samples.csv` (every second)
and `run.json` (averages, notes, start and end time). The first version
saved in `Documents\Laptop Cooler Tests`. Move those folders into `Results` to see them in the program. **Download all results** makes one zip with everything and a
`summary.csv`.

## Safety

The CPU and GPU slow down by themselves when they get too hot. The program also ends the test and
removes the load if the CPU stays at 104 °C or the GPU at 95 °C for 10 seconds, or if the CPU
temperature stops being readable. You can stop at any time with the button or by closing the window.

## Build

Every change is built and smoke-tested on Windows by GitHub Actions, which keeps the program as a
download on the run's page. To build it yourself, install the
[.NET 10 SDK](https://dotnet.microsoft.com/download) and run this here:

```
dotnet publish -c Release -r win-x64 -o out
```

To try the page without the laptop: `dotnet run -- --simulate --speed 60`.

| File | Content |
|---|---|
| `src/Tests.cs` | The preset tests |
| `src/Runner.cs` | Steps through a test, records, stops when too hot |
| `src/NvidiaSensors.cs` | Reads the graphics card through its driver (NVML) |
| `src/Sensors.cs` | Reads the CPU through [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) (MPL-2.0) |
| `src/CpuLoad.cs`, `src/GpuLoad.cs` | Create the load. The GPU part uses OpenCL, which comes with the NVIDIA driver |
| `src/Store.cs` | Saves runs and works out the averages |
| `src/Program.cs` | Starts everything and serves the page on `localhost` only |
| `web/` | The page. Charts are drawn by [uPlot](https://github.com/leeoniya/uPlot) 1.6.32 (MIT) |
