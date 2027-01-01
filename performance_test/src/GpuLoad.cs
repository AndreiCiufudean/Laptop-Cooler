using System.Diagnostics;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;

namespace CoolerTest;

/// <summary>
/// Keeps the graphics card busy through OpenCL, which the NVIDIA driver already contains.
/// Work is sent in pieces of about 10 ms, so Windows never thinks the card has hung.
/// </summary>
public sealed unsafe class GpuLoad : IDisposable
{
    const string Source = """
        __kernel void burn(__global float4 *data, uint mask, uint loops, float m, float c)
        {
            uint id = (uint)get_global_id(0);
            uint at = id * 1664525u + 1013904223u;
            float4 x = data[id & mask];
            for (uint i = 0; i < loops; i++) {
                for (int k = 0; k < 16; k++) {
                    x = mad(x, m, c); x = mad(x, m, c); x = mad(x, m, c); x = mad(x, m, c);
                    x = mad(x, m, c); x = mad(x, m, c); x = mad(x, m, c); x = mad(x, m, c);
                }
                at = at * 1664525u + 1013904223u;
                x += data[(at >> 7) & mask] * 0.0001f;
            }
            data[id & mask] = x;
        }
        """;
    const uint Items = 1 << 18;
    const double FlopsPerItemLoop = 16 * 8 * 2 * 4;
    const double PieceSeconds = 0.010;
    // Work waiting in the card's queue at full load. Reading the card's sensors can hold up the driver for
    // about 0.15 s; with less than that in the queue the card ran dry once per second.
    const double QueueSeconds = 0.3;

    public string DeviceName { get; }
    /// <summary>Set if the card stopped accepting work.</summary>
    public string? Error { get; private set; }
    public double Target { get => Volatile.Read(ref _target); set => Volatile.Write(ref _target, Math.Clamp(value, 0, 1)); }
    public long Flops => Interlocked.Read(ref _flops);
    /// <summary>How long the card waited for work at full load, since the start.</summary>
    public double IdleSeconds => Interlocked.Read(ref _idleNanoseconds) / 1e9;

    readonly IntPtr _context, _queue, _program, _kernel, _buffer;
    readonly Thread _thread;
    volatile bool _stop;
    double _target;
    long _flops, _idleNanoseconds;

    public GpuLoad(bool allowCpuDevice = false)
    {
        IntPtr device = PickDevice(allowCpuDevice, out string name);
        DeviceName = name;
        _context = clCreateContext(null, 1, &device, null, null, out int err); Check(err, "clCreateContext");
        _queue = clCreateCommandQueue(_context, device, 2, out err); Check(err, "clCreateCommandQueue");
        byte[] src = Encoding.ASCII.GetBytes(Source);
        fixed (byte* p = src)
        {
            byte* text = p; nuint len = (nuint)src.Length;
            _program = clCreateProgramWithSource(_context, 1, &text, &len, out err); Check(err, "clCreateProgramWithSource");
        }
        Check(clBuildProgram(_program, 1, &device, null, null, null), "clBuildProgram");
        _kernel = clCreateKernel(_program, "burn", out err); Check(err, "clCreateKernel");

        uint cells = 1 << 22; // 4M cells x 16 bytes = 64 MB, too big for the card's cache
        _buffer = clCreateBuffer(_context, 1, (nuint)cells * 16, null, out err); Check(err, "clCreateBuffer");
        float one = 1; IntPtr filled;
        Check(clEnqueueFillBuffer(_queue, _buffer, &one, 4, 0, (nuint)cells * 16, 0, null, &filled), "clEnqueueFillBuffer");
        Check(clFinish(_queue), "clFinish");
        clReleaseEvent(filled);

        IntPtr buffer = _buffer; uint mask = cells - 1; float m = 0.999f, c = 0.001f;
        Check(clSetKernelArg(_kernel, 0, (nuint)sizeof(IntPtr), &buffer), "clSetKernelArg");
        Check(clSetKernelArg(_kernel, 1, 4, &mask), "clSetKernelArg");
        Check(clSetKernelArg(_kernel, 3, 4, &m), "clSetKernelArg");
        Check(clSetKernelArg(_kernel, 4, 4, &c), "clSetKernelArg");

        _thread = new Thread(Work) { IsBackground = true, Priority = ThreadPriority.Highest, Name = "gpu load" };
        _thread.Start();
    }

    void Work()
    {
        try
        {
            var clock = Stopwatch.StartNew();
            var pending = new Queue<(IntPtr ev, uint loops, bool follows)>();
            uint loops = 1;
            double target = -1, began = 0, busy = 0;
            ulong lastEnd = 0; // when the card finished the previous piece, by its own clock
            bool lastTimed = false;
            bool unbroken = false; // full load since the last piece was sent, so any gap before the next one is a wait
            while (!_stop)
            {
                double now = clock.Elapsed.TotalSeconds;
                if (Target != target || now - began > 5) { unbroken &= Target == target; target = Target; began = now; busy = 0; }
                while (pending.Count > 0 && IsDone()) Finish();
                if (target >= 1)
                    while (pending.Count < QueueSeconds / PieceSeconds) Send(true);
                else if (target > 0)
                    while (pending.Count < 3 && busy + pending.Count * PieceSeconds <= target * (now - began)) Send(false);
                Thread.Sleep(pending.Count > 0 || target > 0 ? 2 : 50);
            }
            while (pending.Count > 0) { if (IsDone()) Finish(); else Thread.Sleep(2); }

            void Send(bool full)
            {
                uint n = loops; nuint items = Items; IntPtr ev;
                Check(clSetKernelArg(_kernel, 2, 4, &n), "clSetKernelArg");
                Check(clEnqueueNDRangeKernel(_queue, _kernel, 1, null, &items, null, 0, null, &ev), "clEnqueueNDRangeKernel");
                Check(clFlush(_queue), "clFlush");
                pending.Enqueue((ev, n, full && unbroken));
                unbroken = full;
            }

            // Asking and sleeping in between; clFinish would keep a whole CPU core busy
            bool IsDone()
            {
                int status;
                Check(clGetEventInfo(pending.Peek().ev, 0x11D3, 4, &status, null), "clGetEventInfo");
                Check(Math.Min(status, 0), "GPU work");
                return status == 0;
            }

            void Finish()
            {
                var (ev, n, follows) = pending.Dequeue();
                ulong start = 0, end = 0;
                bool timed = clGetEventProfilingInfo(ev, 0x1282, 8, &start, null) == 0 && clGetEventProfilingInfo(ev, 0x1283, 8, &end, null) == 0 && end > start;
                clReleaseEvent(ev);
                Interlocked.Add(ref _flops, (long)(n * FlopsPerItemLoop * Items));
                double took = timed ? (end - start) / 1e9 : PieceSeconds;
                busy += took;
                if (timed && lastTimed && follows && start > lastEnd) Interlocked.Add(ref _idleNanoseconds, (long)(start - lastEnd));
                (lastEnd, lastTimed) = (end, timed);
                // Set the size of the pieces once, then leave it alone unless the time is clearly off
                if (n == loops && (took < 0.6 * PieceSeconds || took > 1.5 * PieceSeconds))
                    loops = (uint)Math.Clamp(n * Math.Clamp(PieceSeconds / took, 0.25, 4), 1, 1_000_000);
            }
        }
        catch (Exception e) { Error = e.Message; }
    }

    static IntPtr PickDevice(bool allowCpu, out string name)
    {
        uint count;
        int err = clGetPlatformIDs(0, null, &count);
        if (err != 0 || count == 0) throw new InvalidOperationException("No OpenCL graphics driver found");
        var platforms = new IntPtr[count];
        fixed (IntPtr* p = platforms) Check(clGetPlatformIDs(count, p, null), "clGetPlatformIDs");
        var found = new List<(IntPtr id, string name, string vendor)>();
        foreach (var platform in platforms)
        {
            ulong type = allowCpu ? 0xFFFFFFFF : 4ul; // 4 = GPU
            uint n;
            if (clGetDeviceIDs(platform, type, 0, null, &n) != 0 || n == 0) continue;
            var devices = new IntPtr[n];
            fixed (IntPtr* d = devices) Check(clGetDeviceIDs(platform, type, n, d, null), "clGetDeviceIDs");
            foreach (var d in devices) found.Add((d, Info(d, 0x102B), Info(d, 0x102C)));
        }
        if (found.Count == 0) throw new InvalidOperationException("No graphics card with OpenCL found");
        // The laptop also has AMD graphics inside the CPU; the cooler is for the NVIDIA card
        var best = found.Find(d => d.vendor.Contains("NVIDIA", StringComparison.OrdinalIgnoreCase));
        if (best.id == IntPtr.Zero) best = found[0];
        name = best.name;
        return best.id;
    }

    static string Info(IntPtr device, uint what)
    {
        byte* text = stackalloc byte[512];
        nuint size;
        if (clGetDeviceInfo(device, what, 511, text, &size) != 0) return "";
        return Encoding.UTF8.GetString(text, (int)size).TrimEnd('\0').Trim();
    }

    static void Check(int err, string what)
    {
        if (err != 0) throw new InvalidOperationException($"{what} failed (OpenCL error {err})");
    }

    public void Dispose()
    {
        _stop = true;
        _thread.Join();
        clReleaseMemObject(_buffer); clReleaseKernel(_kernel); clReleaseProgram(_program);
        clReleaseCommandQueue(_queue); clReleaseContext(_context);
    }

    static GpuLoad()
    {
        NativeLibrary.SetDllImportResolver(Assembly.GetExecutingAssembly(), (lib, asm, path) =>
            lib == "OpenCL" && !OperatingSystem.IsWindows() ? NativeLibrary.Load("libOpenCL.so.1") : IntPtr.Zero);
    }

    const string Cl = "OpenCL";
    [DllImport(Cl)] static extern int clGetPlatformIDs(uint n, IntPtr* ids, uint* count);
    [DllImport(Cl)] static extern int clGetDeviceIDs(IntPtr platform, ulong type, uint n, IntPtr* ids, uint* count);
    [DllImport(Cl)] static extern int clGetDeviceInfo(IntPtr device, uint what, nuint size, void* value, nuint* used);
    [DllImport(Cl)] static extern IntPtr clCreateContext(void* props, uint n, IntPtr* devices, void* notify, void* user, out int err);
    [DllImport(Cl)] static extern IntPtr clCreateCommandQueue(IntPtr context, IntPtr device, ulong props, out int err);
    [DllImport(Cl)] static extern IntPtr clCreateProgramWithSource(IntPtr context, uint n, byte** text, nuint* lengths, out int err);
    [DllImport(Cl)] static extern int clBuildProgram(IntPtr program, uint n, IntPtr* devices, byte* options, void* notify, void* user);
    [DllImport(Cl)] static extern IntPtr clCreateKernel(IntPtr program, [MarshalAs(UnmanagedType.LPStr)] string name, out int err);
    [DllImport(Cl)] static extern IntPtr clCreateBuffer(IntPtr context, ulong flags, nuint size, void* host, out int err);
    [DllImport(Cl)] static extern int clEnqueueFillBuffer(IntPtr queue, IntPtr buffer, void* pattern, nuint patternSize, nuint offset, nuint size, uint n, IntPtr* wait, IntPtr* ev);
    [DllImport(Cl)] static extern int clSetKernelArg(IntPtr kernel, uint index, nuint size, void* value);
    [DllImport(Cl)] static extern int clEnqueueNDRangeKernel(IntPtr queue, IntPtr kernel, uint dims, nuint* offset, nuint* global, nuint* local, uint n, IntPtr* wait, IntPtr* ev);
    [DllImport(Cl)] static extern int clGetEventInfo(IntPtr ev, uint what, nuint size, void* value, nuint* used);
    [DllImport(Cl)] static extern int clGetEventProfilingInfo(IntPtr ev, uint what, nuint size, void* value, nuint* used);
    [DllImport(Cl)] static extern int clFlush(IntPtr queue);
    [DllImport(Cl)] static extern int clFinish(IntPtr queue);
    [DllImport(Cl)] static extern int clReleaseEvent(IntPtr ev);
    [DllImport(Cl)] static extern int clReleaseMemObject(IntPtr mem);
    [DllImport(Cl)] static extern int clReleaseKernel(IntPtr kernel);
    [DllImport(Cl)] static extern int clReleaseProgram(IntPtr program);
    [DllImport(Cl)] static extern int clReleaseCommandQueue(IntPtr queue);
    [DllImport(Cl)] static extern int clReleaseContext(IntPtr context);
}
