using System.Diagnostics;
using System.Net;
using System.Reflection;
using System.Text;
using System.Text.Json;
using CoolerTest;

Console.OutputEncoding = Encoding.UTF8;
string? Option(string name) { int i = Array.IndexOf(args, name); return i >= 0 && i + 1 < args.Length ? args[i + 1] : null; }
bool simulate = args.Contains("--simulate"), anyOpenCl = args.Contains("--any-opencl");

if (args.Contains("--check-load")) return LoadCheck.Run(anyOpenCl);

using var single = new Mutex(true, "LaptopCoolerTest" + (simulate ? "Simulated" + Option("--port") : ""), out bool first);
if (!first) { Console.WriteLine("The cooler test is already open. Look for it in your browser."); Thread.Sleep(4000); return 1; }

// Results stay beside the program, on whichever drive it is
string folder = Option("--folder") ?? Path.Combine(AppContext.BaseDirectory, simulate ? "Results (simulated)" : "Results");
var store = new Store(folder);
AppDomain.CurrentDomain.UnhandledException += (_, e) =>
{
    // Keep the window open long enough to read or copy the message
    Console.WriteLine($"\nThe program had to stop:\n{e.ExceptionObject}\n\nPress Enter to close.");
    if (!Console.IsInputRedirected) Console.ReadLine();
};
Directory.CreateDirectory(folder);
Console.WriteLine("Starting the sensors...");
using var runner = new Runner(store, simulate, double.TryParse(Option("--speed"), out double speed) ? Math.Clamp(speed, 1, 200) : 1, anyOpenCl,
    args.Contains("--real-load"), Option("--fault"));

HttpListener? listener = null;
int port = int.TryParse(Option("--port"), out int p) ? p : 5015;
for (int last = port + 10; listener == null; port++)
{
    var attempt = new HttpListener();
    attempt.Prefixes.Add($"http://localhost:{port}/");
    try { attempt.Start(); listener = attempt; port--; }
    catch (HttpListenerException) when (port < last) { }
}
string address = $"http://localhost:{port}/";
Console.WriteLine($"""

    Laptop cooler test
    Page:     {address}
    Results:  {folder}

    Keep this window open. Closing it stops the test.
    """);
if (!args.Contains("--no-browser"))
    try { Process.Start(new ProcessStartInfo(address) { UseShellExecute = true }); } catch { Console.WriteLine("Open the page above in your browser."); }

Console.CancelKeyPress += (_, e) => { e.Cancel = true; listener.Stop(); };
var json = new JsonSerializerOptions { PropertyNamingPolicy = JsonNamingPolicy.CamelCase, PropertyNameCaseInsensitive = true };
while (listener.IsListening)
{
    HttpListenerContext context;
    try { context = listener.GetContext(); } catch (Exception e) when (e is HttpListenerException or ObjectDisposedException or InvalidOperationException) { break; }
    ThreadPool.QueueUserWorkItem(_ => Handle(context));
}
return 0;

void Handle(HttpListenerContext context)
{
    var (request, response) = (context.Request, context.Response);
    try
    {
        // Only this page may use the program, not other websites open in the browser
        if (request.Url?.Host != "localhost" || request.Headers["Host"] != $"localhost:{port}") { response.StatusCode = 403; return; }
        bool post = request.HttpMethod == "POST";
        if (post && request.Headers["X-Cooler-Test"] != "1") { response.StatusCode = 403; return; }
        string path = request.Url.AbsolutePath;
        response.Headers["Cache-Control"] = "no-store";
        switch (path)
        {
            case "/api/state":
                _ = int.TryParse(request.QueryString["after"], out int after);
                Json(runner.State(request.QueryString["run"], Math.Max(0, after)));
                break;
            case "/api/tests":
                Json(Tests.All.Select(t => new { t.Id, t.Name, t.Description, t.Seconds, t.Stages }));
                break;
            case "/api/runs":
                Json(new { folder, columns = Store.Columns, runs = store.List(runner.ActiveId) });
                break;
            case "/api/samples":
                Json(store.Load(request.QueryString["id"] ?? ""));
                break;
            case "/api/start" when post:
                using (var body = new StreamReader(request.InputStream, Encoding.UTF8))
                    runner.Start(JsonSerializer.Deserialize<StartRequest>(body.ReadToEnd(), json) ?? throw new ArgumentException("Empty request"));
                Json(new { ok = true });
                break;
            case "/api/stop" when post:
                runner.StopRun();
                Json(new { ok = true });
                break;
            case "/api/open-folder" when post:
                Directory.CreateDirectory(folder);
                if (OperatingSystem.IsWindows()) Process.Start("explorer.exe", $"\"{folder}\"");
                Json(new { ok = true });
                break;
            case "/api/export":
                response.Headers["Content-Disposition"] = $"attachment; filename=\"cooler-tests-{DateTime.Now:yyyyMMdd-HHmm}.zip\"";
                Send(store.Zip(runner.ActiveId, runner.SensorReport()), "application/zip");
                break;
            default:
                Page(path == "/" ? "index.html" : path.TrimStart('/'));
                break;
        }
    }
    catch (Exception e) when (e is ArgumentException or JsonException or FileNotFoundException or DirectoryNotFoundException)
    {
        response.StatusCode = 400;
        Json(new { error = e is ArgumentException ? e.Message : "That did not work: " + e.Message });
    }
    catch (HttpListenerException) { } // the page was closed
    catch (Exception e) { Console.WriteLine(e); try { response.StatusCode = 500; } catch { } }
    finally { try { response.Close(); } catch { } }

    void Json(object value) => Send(JsonSerializer.SerializeToUtf8Bytes(value, json), "application/json");
    void Send(byte[] data, string type)
    {
        response.ContentType = type;
        response.ContentLength64 = data.Length;
        response.OutputStream.Write(data);
    }
    void Page(string name)
    {
        using var file = Assembly.GetExecutingAssembly().GetManifestResourceStream("web/" + name);
        if (file == null) { response.StatusCode = 404; return; }
        using var memory = new MemoryStream();
        file.CopyTo(memory);
        Send(memory.ToArray(), Path.GetExtension(name) switch { ".html" => "text/html; charset=utf-8", ".css" => "text/css", ".js" => "text/javascript; charset=utf-8", _ => "text/plain; charset=utf-8" });
    }
}

/// <summary>CoolerTest --check-load: runs each load for a few seconds and prints how busy it got.</summary>
static class LoadCheck
{
    public static int Run(bool anyOpenCl)
    {
        Power.PreciseTimers();
        using (var cpu = new CpuLoad())
            foreach (double target in new[] { 0, 0.15, 0.5, 1 })
                Measure("CPU", target, t => cpu.Target = t, () => cpu.Flops);
        try
        {
            using var gpu = new GpuLoad(anyOpenCl);
            Console.WriteLine(gpu.DeviceName);
            foreach (double target in new[] { 0, 0.10, 0.5, 1 })
                Measure("GPU", target, t => gpu.Target = t, () => gpu.Flops);
            Console.WriteLine($"GPU waited for work: {gpu.IdleSeconds * 1000:0} ms in total at full load");
            if (gpu.Error != null) { Console.WriteLine(gpu.Error); return 1; }
        }
        catch (Exception e) { Console.WriteLine("GPU load: " + e.Message); return 1; }
        return 0;
    }

    static void Measure(string name, double target, Action<double> set, Func<long> flops)
    {
        set(target);
        Thread.Sleep(1500);
        var process = Process.GetCurrentProcess();
        var (clock, used, work) = (Stopwatch.StartNew(), process.TotalProcessorTime, flops());
        Thread.Sleep(3000);
        process.Refresh();
        double seconds = clock.Elapsed.TotalSeconds;
        Console.WriteLine($"{name} target {target,4:P0}: {(flops() - work) / seconds / 1e9,8:0.0} GFLOPS, process used {(process.TotalProcessorTime - used).TotalSeconds / seconds / Environment.ProcessorCount:P0} of the CPU");
    }
}
