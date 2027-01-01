using System.Diagnostics;
using System.Runtime.CompilerServices;
using System.Runtime.Intrinsics;
using System.Runtime.Intrinsics.X86;

namespace CoolerTest;

/// <summary>Keeps every CPU thread busy for a chosen share of the time and counts the work done.</summary>
public sealed class CpuLoad : IDisposable
{
    const int Loops = 20_000;
    const long FlopsPerSlice = Loops * 8L * 8 * 2; // 8 registers x 8 floats x (multiply + add)

    readonly Thread[] _threads;
    volatile bool _stop;
    double _target;
    long _flops;
    float _sink;

    public double Target { get => Volatile.Read(ref _target); set => Volatile.Write(ref _target, Math.Clamp(value, 0, 1)); }
    public long Flops => Interlocked.Read(ref _flops);

    public CpuLoad()
    {
        _threads = new Thread[Environment.ProcessorCount];
        for (int i = 0; i < _threads.Length; i++)
        {
            // Below normal, so the sensors and the GPU load still get CPU time
            _threads[i] = new Thread(Work) { IsBackground = true, Priority = ThreadPriority.BelowNormal, Name = "cpu load" };
            _threads[i].Start();
        }
    }

    void Work()
    {
        var clock = Stopwatch.StartNew();
        double target = -1, began = 0, busy = 0;
        while (!_stop)
        {
            double now = clock.Elapsed.TotalSeconds;
            if (Target != target || now - began > 5) { target = Target; began = now; busy = 0; }
            if (target > 0 && busy <= target * (now - began))
            {
                long slices = 0;
                do { _sink = Burn(Loops); slices++; } while (clock.Elapsed.TotalSeconds - now < 0.005);
                busy += clock.Elapsed.TotalSeconds - now;
                Interlocked.Add(ref _flops, slices * FlopsPerSlice);
            }
            else Thread.Sleep(target > 0 ? 5 : 50);
        }
    }

    [MethodImpl(MethodImplOptions.NoInlining | MethodImplOptions.AggressiveOptimization)]
    static float Burn(int loops)
    {
        var m = Vector256.Create(0.999f);
        var c = Vector256.Create(0.001f);
        Vector256<float> a0 = m, a1 = c, a2 = m + c, a3 = m - c, a4 = a2 + c, a5 = a3 - c, a6 = a4 + c, a7 = a5 - c;
        if (Fma.IsSupported)
            for (int i = 0; i < loops; i++)
            {
                a0 = Fma.MultiplyAdd(a0, m, c); a1 = Fma.MultiplyAdd(a1, m, c);
                a2 = Fma.MultiplyAdd(a2, m, c); a3 = Fma.MultiplyAdd(a3, m, c);
                a4 = Fma.MultiplyAdd(a4, m, c); a5 = Fma.MultiplyAdd(a5, m, c);
                a6 = Fma.MultiplyAdd(a6, m, c); a7 = Fma.MultiplyAdd(a7, m, c);
            }
        else
            for (int i = 0; i < loops; i++)
            {
                a0 = a0 * m + c; a1 = a1 * m + c; a2 = a2 * m + c; a3 = a3 * m + c;
                a4 = a4 * m + c; a5 = a5 * m + c; a6 = a6 * m + c; a7 = a7 * m + c;
            }
        return Vector256.Sum(a0 + a1 + a2 + a3 + a4 + a5 + a6 + a7);
    }

    public void Dispose()
    {
        _stop = true;
        foreach (var t in _threads) t.Join();
    }
}
