using System.Runtime.InteropServices;

namespace CoolerTest;

/// <summary>
/// Reads the NVIDIA card through NVML, the small monitoring library in its driver. Only the five values the
/// tests need are asked for, because each question to the driver can interrupt the card's work.
/// </summary>
public sealed class NvidiaSensors
{
    readonly IntPtr _device;
    public string Name { get; }

    NvidiaSensors(IntPtr device, string name) => (_device, Name) = (device, name);

    /// <summary>Null when there is no NVIDIA card or its driver does not answer.</summary>
    public static NvidiaSensors? Open()
    {
        try
        {
            if (nvmlInit_v2() != 0 || nvmlDeviceGetHandleByIndex_v2(0, out IntPtr device) != 0) return null;
            var name = new byte[96];
            string text = nvmlDeviceGetName(device, name, (uint)name.Length) == 0
                ? System.Text.Encoding.ASCII.GetString(name, 0, Math.Max(0, Array.IndexOf(name, (byte)0))) : "NVIDIA card";
            return nvmlDeviceGetTemperature(device, 0, out _) == 0 ? new NvidiaSensors(device, text) : null;
        }
        catch (Exception e) when (e is DllNotFoundException or EntryPointNotFoundException) { return null; }
    }

    public void Read(Reading r)
    {
        if (nvmlDeviceGetTemperature(_device, 0, out uint celsius) == 0 && celsius is > 0 and < 150) r.GpuTemp = celsius;
        if (nvmlDeviceGetPowerUsage(_device, out uint milliwatts) == 0 && milliwatts > 0) r.GpuPower = milliwatts / 1000.0;
        if (nvmlDeviceGetClockInfo(_device, 0, out uint core) == 0) r.GpuClock = core;
        if (nvmlDeviceGetClockInfo(_device, 2, out uint memory) == 0) r.GpuMemoryClock = memory;
        if (nvmlDeviceGetUtilizationRates(_device, out var use) == 0) r.GpuLoad = use.Gpu;
    }

    [StructLayout(LayoutKind.Sequential)] struct Utilization { public uint Gpu, Memory; }

    const string Nvml = "nvml.dll";
    [DllImport(Nvml)] static extern int nvmlInit_v2();
    [DllImport(Nvml)] static extern int nvmlDeviceGetHandleByIndex_v2(uint index, out IntPtr device);
    [DllImport(Nvml)] static extern int nvmlDeviceGetName(IntPtr device, byte[] name, uint length);
    [DllImport(Nvml)] static extern int nvmlDeviceGetTemperature(IntPtr device, uint sensor, out uint celsius);
    [DllImport(Nvml)] static extern int nvmlDeviceGetPowerUsage(IntPtr device, out uint milliwatts);
    [DllImport(Nvml)] static extern int nvmlDeviceGetClockInfo(IntPtr device, uint type, out uint mhz);
    [DllImport(Nvml)] static extern int nvmlDeviceGetUtilizationRates(IntPtr device, out Utilization use);
}
