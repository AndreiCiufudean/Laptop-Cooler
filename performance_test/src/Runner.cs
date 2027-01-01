using System.Diagnostics;

namespace CoolerTest;

public record StartRequest(string Test, string Setup, double? RoomTemp, string? PowerMode, string? Notes);

/// <summary>Reads the sensors once per second and steps the current test through its stages.</summary>
public sealed class Runner : IDisposable
{
    // Both chips slow themselves down before these. Staying here for 10 s means that something is wrong.
    const double CpuLimit = 104, GpuLimit = 95;
    const int LimitSeconds = 10, LostSensorSeconds = 10, PausedSeconds = 20;
    static readonly string[] Setups = ["desk", "lifted", "fans-off", "fans-on", "other"];

    readonly Lock _lock = new();
    readonly ISensors _sensors;
    readonly Store _store;
    readonly bool _simulated;
    readonly double _timeScale;
    readonly Stopwatch _clock = Stopwatch.StartNew();
    readonly Thread _thread;
    volatile bool _stop;

    readonly CpuLoad? _cpu;
    readonly GpuLoad? _gpu;
    public string? GpuLoadProblem { get; }

    Reading _latest = new();
    TestPlan? _test;
    RunInfo? _run;
    StreamWriter? _csv;
    List<double?[]> _rows = [];
    double _began, _hotSeconds, _lostSeconds, _gpuStallSeconds;
    (double time, long cpu, long gpu) _work;
    (double cpu, double gpu) _targets;
    DateTime? _lastEnded;

    public Runner(Store store, bool simulated, double timeScale, bool anyOpenCl, bool realLoad = false, string? fault = null)
    {
        (_store, _simulated, _timeScale) = (store, simulated, simulated ? timeScale : 1);
        if (simulated)
            _sensors = new SimulatedSensors(() => (_targets.cpu, _targets.gpu, _run?.Setup ?? ""), _timeScale, fault);
        else
            _sensors = new LaptopSensors();
        if (!simulated || realLoad)
        {
            _cpu = new CpuLoad();
            try { _gpu = new GpuLoad(anyOpenCl); }
            catch (Exception e) when (e is InvalidOperationException or DllNotFoundException or EntryPointNotFoundException) { GpuLoadProblem = e.Message; }
        }
        _lastEnded = store.List(null).Max(r => r.Ended); // so the 10 minute reminder survives a restart
        _thread = new Thread(Loop) { IsBackground = true, Priority = ThreadPriority.AboveNormal, Name = "sensors" };
        _thread.Start();
    }

    double Now => _clock.Elapsed.TotalSeconds * _timeScale;
    public string? ActiveId { get { lock (_lock) return _run?.Id; } }

    void Loop()
    {
        double next = 0;
        while (!_stop)
        {
            try { Tick(); }
            catch (Exception e) { lock (_lock) { if (_run != null) End("aborted", "Error: " + e.Message); } }
            next = Math.Max(next + 1 / _timeScale, _clock.Elapsed.TotalSeconds - 1 / _timeScale);
            double wait = next - _clock.Elapsed.TotalSeconds;
            if (wait > 0) Thread.Sleep(TimeSpan.FromSeconds(wait));
        }
    }

    void Tick()
    {
        Reading reading;
        lock (_sensors) reading = _sensors.Read(); // may take a moment, so the page is not kept waiting
        lock (_lock)
        {
            _latest = reading;
            double now = Now;
            long cpuFlops = _cpu?.Flops ?? 0, gpuFlops = _gpu?.Flops ?? 0;
            double dt = now - _work.time;
            double cpuWork = _cpu == null ? (reading.CpuClock ?? 0) * 0.12 * _targets.cpu : (cpuFlops - _work.cpu) / dt / 1e9;
            double gpuWork = _simulated && _gpu == null ? (reading.GpuClock ?? 0) * 3 * _targets.gpu : (gpuFlops - _work.gpu) / dt / 1e9;
            _work = (now, cpuFlops, gpuFlops);
            if (_run == null || _test == null) return;

            Power.StayAwake();
            double t = now - _began;
            if (_rows.Count > 0 && t - _rows[^1][Store.Time] > PausedSeconds * Math.Max(1, _timeScale / 10))
            {
                End("aborted", "The laptop was paused or asleep during the test.");
                return;
            }
            if (t >= _test.Seconds) { End("finished", null); return; }

            // The readings describe the second that just passed, so they belong to the load set before it
            var (stage, index, start) = _test.StageAt(Math.Max(0, t - Math.Min(dt, 1)));
            bool underLoad = stage.At(Math.Max(0, t - Math.Min(dt, 1)) - start).on;
            bool? charger = Power.OnCharger();
            double?[] row =
            [
                Math.Round(t, 2), index, underLoad ? 1 : 0, _targets.cpu * 100, _targets.gpu * 100,
                reading.CpuTemp, reading.GpuTemp, reading.GpuHotSpot, reading.CpuPower, reading.GpuPower,
                reading.CpuClock, reading.CpuClockEffective, reading.GpuClock, reading.GpuMemoryClock,
                reading.CpuLoad, reading.GpuLoad, Math.Round(cpuWork, 1), Math.Round(gpuWork, 1),
                charger == null ? null : charger.Value ? 1 : 0,
            ];
            _rows.Add(row);
            _csv!.WriteLine(Store.CsvLine(row));

            _hotSeconds = reading.CpuTemp >= CpuLimit || reading.GpuTemp >= GpuLimit ? _hotSeconds + dt : 0;
            _lostSeconds = reading.CpuTemp == null ? _lostSeconds + dt : 0;
            _gpuStallSeconds = _gpu != null && _targets.gpu >= 1 && gpuWork <= 0 ? _gpuStallSeconds + dt : 0;
            if (_hotSeconds >= LimitSeconds)
                End("aborted", $"Too hot for {LimitSeconds} seconds: CPU {reading.CpuTemp:0} °C, GPU {reading.GpuTemp:0} °C. The load was switched off.");
            else if (_lostSeconds >= LostSensorSeconds)
                End("aborted", "The CPU temperature sensor stopped answering, so the load was switched off.");
            else if (_gpu?.Error != null || _gpuStallSeconds >= 10)
                End("aborted", "The graphics card stopped doing the test work: " + (_gpu?.Error ?? "no progress for 10 seconds") + ". Restart this program.");
            else
            {
                var (next, _, nextStart) = _test.StageAt(t);
                var (cpu, gpu, _) = next.At(t - nextStart);
                SetLoad(cpu, gpu);
            }
        }
    }

    void SetLoad(double cpu, double gpu)
    {
        _targets = (cpu, gpu);
        if (_cpu != null) _cpu.Target = cpu;
        if (_gpu != null) _gpu.Target = gpu;
    }

    public void Start(StartRequest request)
    {
        lock (_lock)
        {
            if (_run != null) throw new ArgumentException("A test is already running");
            if (_sensors.Problem != null) throw new ArgumentException("The CPU temperature is not available yet");
            if (_gpu?.Error != null) throw new ArgumentException("The graphics card load failed. Restart this program.");
            var test = Tests.All.FirstOrDefault(t => t.Id == request.Test) ?? throw new ArgumentException("Choose a test");
            if (!Setups.Contains(request.Setup)) throw new ArgumentException("Choose how the laptop is standing");
            if (request.RoomTemp is not (null or (>= -10 and <= 50))) throw new ArgumentException("Check the room temperature");

            var now = DateTime.Now;
            string id = now.ToString("yyyyMMdd-HHmmss") + "-" + test.Id + "-" + request.Setup;
            for (int n = 2; Directory.Exists(Path.Combine(_store.Folder, id)); n++) id = $"{now:yyyyMMdd-HHmmss}-{test.Id}-{request.Setup}-{n}";
            var run = new RunInfo
            {
                Id = id, TestId = test.Id, TestName = test.Name, Setup = request.Setup, RoomTemp = request.RoomTemp,
                PowerMode = request.PowerMode is "quiet" or "balanced" or "performance" ? request.PowerMode : "",
                Notes = (request.Notes ?? "").Trim(), Started = now, Simulated = _simulated,
                Cpu = _sensors.CpuName, Gpu = _sensors.GpuName, GpuLoadDevice = _gpu?.DeviceName ?? (_simulated ? "simulated" : ""),
            };
            if (!_simulated && _gpu == null) run.Warnings.Add("The graphics card was not loaded: " + GpuLoadProblem);
            _csv = _store.Create(run);
            (_test, _run, _rows, _hotSeconds, _lostSeconds, _gpuStallSeconds) = (test, run, [], 0, 0, 0);
            _began = Now;
            SetLoad(test.Stages[0].Cpu, test.Stages[0].Gpu);
        }
    }

    public void StopRun()
    {
        lock (_lock) if (_run != null) End("stopped", "Stopped by you.");
    }

    void End(string status, string? reason)
    {
        SetLoad(0, 0);
        var (run, test, csv) = (_run!, _test!, _csv!);
        (_run, _test, _csv, _lastEnded) = (null, null, null, DateTime.Now);
        csv.Dispose();
        run.Ended = _lastEnded;
        run.Status = status;
        run.StopReason = reason;
        run.Stages = Store.Summarise(test, _rows);
        if (_rows.Any(r => r[Store.Charger] == 0)) run.Warnings.Add("The laptop ran on battery for at least part of the test, which limits its speed.");
        // The graphics card cools slowly, so a clear fall while idle means heat left from earlier use
        var idle = _rows.Where(r => r[Store.StageCol] == 0 && r[Store.GpuTemp] != null).Select(r => r[Store.GpuTemp]!.Value).ToList();
        if (idle.Count >= 20 && idle.Take(10).Average() - idle.TakeLast(10).Average() > 4)
            run.Warnings.Add("The laptop was still warm from earlier use when the test started.");
        _store.Save(run);
        _rows = [];
    }

    /// <summary>What the page shows while it is open. Samples after the given row number only.</summary>
    public object State(string? runId, int after)
    {
        lock (_lock)
        {
            object? progress = null;
            if (_run != null && _test != null)
            {
                double t = Now - _began;
                var (stage, index, start) = _test.StageAt(t);
                if (runId != _run.Id) after = 0;
                progress = new
                {
                    id = _run.Id, test = _test.Id, name = _test.Name, setup = _run.Setup, elapsed = t, total = _test.Seconds,
                    stage = stage.Name, stageIndex = index, stageLeft = Math.Max(0, start + stage.Seconds - t),
                    after, rows = _rows.Skip(after).ToArray(),
                };
            }
            return new
            {
                simulated = _simulated, cpu = _sensors.CpuName, gpu = _sensors.GpuName, problem = _sensors.Problem,
                gpuLoadProblem = GpuLoadProblem, onCharger = Power.OnCharger(),
                minutesSinceLast = _lastEnded == null ? (double?)null : (DateTime.Now - _lastEnded.Value).TotalMinutes,
                now = new
                {
                    cpuTemp = _latest.CpuTemp, gpuTemp = _latest.GpuTemp, cpuPower = _latest.CpuPower, gpuPower = _latest.GpuPower,
                    cpuClock = _latest.CpuClock, gpuClock = _latest.GpuClock, cpuLoad = _latest.CpuLoad, gpuLoad = _latest.GpuLoad,
                },
                run = progress,
            };
        }
    }

    public string SensorReport() { lock (_sensors) return _sensors.Report(); }

    public void Dispose()
    {
        StopRun();
        _stop = true;
        _thread.Join();
        _cpu?.Dispose(); _gpu?.Dispose(); _sensors.Dispose();
    }
}
