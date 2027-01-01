using System.Runtime.InteropServices;
using System.Text;
using LibreHardwareMonitor.Hardware;
using LibreHardwareMonitor.PawnIo;

namespace CoolerTest;

/// <summary>One set of readings. Null means the sensor gave nothing.</summary>
public record Reading
{
    public double? CpuTemp, GpuTemp, GpuHotSpot, CpuPower, GpuPower;
    public double? CpuClock, CpuClockEffective, GpuClock, GpuMemoryClock, CpuLoad, GpuLoad;
}

public interface ISensors : IDisposable
{
    string CpuName { get; }
    string GpuName { get; }
    /// <summary>What the user must do before tests can run, or null.</summary>
    string? Problem { get; }
    Reading Read();
    /// <summary>Every sensor found, for troubleshooting.</summary>
    string Report();
}

/// <summary>Reads the CPU through LibreHardwareMonitor and the graphics card through its own driver.</summary>
public sealed class LaptopSensors : ISensors
{
    readonly NvidiaSensors? _nvidia = NvidiaSensors.Open();
    readonly Computer _computer;
    readonly IHardware? _cpu, _gpu;
    bool _hasCpuTemp;

    public LaptopSensors()
    {
        _computer = new Computer { IsCpuEnabled = true, IsGpuEnabled = _nvidia == null };
        _computer.Open();
        _cpu = _computer.Hardware.FirstOrDefault(h => h.HardwareType == HardwareType.Cpu);
        // The NVIDIA card, not the AMD graphics inside the CPU
        _gpu = _computer.Hardware.FirstOrDefault(h => h.HardwareType == HardwareType.GpuNvidia);
        Read();
        Thread.Sleep(300); // power and clocks are worked out from two readings
        Read();
    }

    public string CpuName => _cpu?.Name ?? "CPU not found";
    public string GpuName => _nvidia?.Name ?? _gpu?.Name ?? "NVIDIA card not found";

    public string? Problem =>
        _hasCpuTemp ? null
        : !PawnIo.IsInstalled ? "pawnio-missing"
        : "The CPU temperature cannot be read. Make sure this program runs as administrator, then restart Windows and try again.";

    public Reading Read()
    {
        _cpu?.Update();
        _gpu?.Update();
        var r = new Reading
        {
            CpuTemp = Get(_cpu, SensorType.Temperature, "Core (Tctl/Tdie)", "Core (Tdie)", "CPU Package"),
            CpuPower = Get(_cpu, SensorType.Power, "Package", "CPU Package"),
            CpuClock = Get(_cpu, SensorType.Clock, "Cores (Average)"),
            CpuClockEffective = Get(_cpu, SensorType.Clock, "Cores (Average Effective)"),
            CpuLoad = Get(_cpu, SensorType.Load, "CPU Total"),
            GpuTemp = Get(_gpu, SensorType.Temperature, "GPU Core"),
            GpuHotSpot = Get(_gpu, SensorType.Temperature, "GPU Hot Spot"),
            GpuPower = Get(_gpu, SensorType.Power, "GPU Package"),
            GpuClock = Get(_gpu, SensorType.Clock, "GPU Core"),
            GpuMemoryClock = Get(_gpu, SensorType.Clock, "GPU Memory"),
            GpuLoad = Get(_gpu, SensorType.Load, "GPU Core"),
        };
        _nvidia?.Read(r);
        _hasCpuTemp |= r.CpuTemp != null;
        return r;
    }

    static double? Get(IHardware? hardware, SensorType type, params string[] names)
    {
        if (hardware == null) return null;
        foreach (string name in names)
            foreach (var s in hardware.Sensors)
                if (s.SensorType == type && s.Name == name && s.Value is float v && float.IsFinite(v))
                    // Without its driver the library reports 0, which is not a real temperature or power
                    if (v > 0 && (type != SensorType.Temperature || v < 150) || type == SensorType.Load)
                        return Math.Round(v, 2);
        return null;
    }

    public string Report()
    {
        var text = new StringBuilder();
        text.AppendLine($"PawnIO driver: {(PawnIo.IsInstalled ? PawnIo.Version?.ToString() : "not installed")}");
        foreach (var h in _computer.Hardware)
        {
            text.AppendLine($"{h.HardwareType}: {h.Name}");
            foreach (var s in h.Sensors) text.AppendLine($"  {s.SensorType,-12} {s.Name,-32} {s.Value}");
        }
        if (_nvidia != null)
        {
            var r = new Reading();
            _nvidia.Read(r);
            text.AppendLine($"NVML: {_nvidia.Name}: {r.GpuTemp} C, {r.GpuPower} W, {r.GpuClock} MHz, memory {r.GpuMemoryClock} MHz, load {r.GpuLoad} %");
        }
        return text.ToString();
    }

    public void Dispose() => _computer.Close();
}

/// <summary>
/// Made-up numbers from a simple heating model, to try the program without the laptop.
/// They say nothing about the real cooler.
/// </summary>
public sealed class SimulatedSensors(Func<(double cpu, double gpu, string setup)> state, double timeScale, string? fault = null) : ISensors
{
    readonly Random _noise = new(1);
    DateTime _last = DateTime.UtcNow;
    double _cpu = 45, _gpu = 42, _case = 30;

    public string CpuName => "Simulated CPU";
    public string GpuName => "Simulated GPU";
    public string? Problem => null;
    public string Report() => "Simulated sensors";

    public Reading Read()
    {
        var now = DateTime.UtcNow;
        double dt = Math.Min((now - _last).TotalSeconds * timeScale, 30);
        _last = now;
        var (cpuLoad, gpuLoad, setup) = state();
        double flow = setup switch { "desk" => 1, "lifted" => 0.90, "fans-off" => 0.95, _ => 0.86 };
        double cpuWatts = 6 + 48 * cpuLoad, gpuWatts = 8 + 62 * gpuLoad;
        double throttle = Math.Clamp(1 - (_cpu - 90) / 40, 0.5, 1);
        cpuWatts *= throttle;
        for (double left = dt; left > 0; left -= 1)
        {
            double step = Math.Min(left, 1);
            _case += (25 + (cpuWatts + gpuWatts) * 0.2 * flow - _case) * step / 150;
            _cpu += (_case + cpuWatts * 0.9 * flow - _cpu) * step / 8;
            _gpu += (_case + gpuWatts * 0.55 * flow - _gpu) * step / 15;
        }
        double N(double size) => (_noise.NextDouble() - 0.5) * size;
        double clock = cpuLoad > 0.5 ? 4000 * throttle : 3200;
        bool broken = fault != null && cpuLoad >= 1; // --fault, to check that the test stops itself
        return new Reading
        {
            CpuTemp = broken ? (fault == "lost" ? null : 106) : Math.Round(_cpu + N(1.5), 1), GpuTemp = Math.Round(_gpu + N(0.6), 1), GpuHotSpot = Math.Round(_gpu + 9 + N(1), 1),
            CpuPower = Math.Round(cpuWatts + N(2), 1), GpuPower = Math.Round(gpuWatts + N(2), 1),
            CpuClock = Math.Round(clock + N(60)), CpuClockEffective = Math.Round(clock * Math.Max(cpuLoad, 0.03) + N(40)),
            GpuClock = Math.Round((gpuLoad > 0.5 ? 1650 - Math.Max(0, _gpu - 70) * 8 : 900) + N(20)), GpuMemoryClock = 1500,
            CpuLoad = Math.Round(cpuLoad * 97 + 2 + N(2), 1), GpuLoad = Math.Round(gpuLoad * 98 + 1, 1),
        };
    }

    public void Dispose() { }
}

/// <summary>Small Windows helpers that do nothing elsewhere.</summary>
public static class Power
{
    [StructLayout(LayoutKind.Sequential)]
    struct Status { public byte Ac, Battery, Percent, Flag; public int Life, FullLife; }
    [DllImport("kernel32")] static extern bool GetSystemPowerStatus(out Status status);
    [DllImport("kernel32")] static extern uint SetThreadExecutionState(uint flags);

    /// <summary>True on the charger, false on battery, null if unknown.</summary>
    public static bool? OnCharger() =>
        OperatingSystem.IsWindows() && GetSystemPowerStatus(out var s) && s.Ac <= 1 ? s.Ac == 1 : null;

    [DllImport("winmm")] static extern uint timeBeginPeriod(uint ms);

    /// <summary>Makes short pauses accurate to about 1 ms instead of 16, which the load needs.</summary>
    public static void PreciseTimers()
    {
        if (OperatingSystem.IsWindows()) timeBeginPeriod(1);
    }

    /// <summary>Call once per second during a test, so the laptop and screen stay on.</summary>
    public static void StayAwake()
    {
        if (OperatingSystem.IsWindows()) SetThreadExecutionState(0x1 | 0x2);
    }
}
