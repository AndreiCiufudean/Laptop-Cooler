using System.Globalization;
using System.IO.Compression;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace CoolerTest;

/// <summary>Averages and highest values for one stage of a run.</summary>
public record StageResult(int Index, string Name, string Kind, double Start, double End, double MeasuredFrom, double MeasuredTo,
    int Samples, Dictionary<string, double> Average, Dictionary<string, double> Max);

public class RunInfo
{
    public string Id { get; set; } = "";
    public string TestId { get; set; } = "";
    public string TestName { get; set; } = "";
    public string Setup { get; set; } = "";
    public double? RoomTemp { get; set; }
    public string PowerMode { get; set; } = "";
    public string Notes { get; set; } = "";
    public DateTime Started { get; set; }
    public DateTime? Ended { get; set; }
    /// <summary>running, finished, stopped (by the user), aborted (by a safety limit or error) or interrupted</summary>
    public string Status { get; set; } = "running";
    public string? StopReason { get; set; }
    public bool Simulated { get; set; }
    public string Cpu { get; set; } = "";
    public string Gpu { get; set; } = "";
    public string GpuLoadDevice { get; set; } = "";
    public List<string> Warnings { get; set; } = [];
    public List<StageResult> Stages { get; set; } = [];
}

/// <summary>Saves each run in its own folder as run.json and samples.csv.</summary>
public class Store(string folder)
{
    public static readonly string[] Columns =
    [
        "time_s", "stage", "under_load", "cpu_target_pct", "gpu_target_pct",
        "cpu_temp_c", "gpu_temp_c", "gpu_hotspot_c", "cpu_power_w", "gpu_power_w",
        "cpu_clock_mhz", "cpu_clock_effective_mhz", "gpu_clock_mhz", "gpu_memory_clock_mhz",
        "cpu_load_pct", "gpu_load_pct", "cpu_work_gflops", "gpu_work_gflops", "on_charger",
    ];
    public const int Time = 0, StageCol = 1, UnderLoad = 2, FirstMeasured = 5, CpuTemp = 5, GpuTemp = 6, Charger = 18;

    static readonly JsonSerializerOptions Json = new() { WriteIndented = true, PropertyNamingPolicy = JsonNamingPolicy.CamelCase, NumberHandling = JsonNumberHandling.AllowNamedFloatingPointLiterals };
    static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
    public string Folder => folder;

    string PathOf(string id, string file)
    {
        if (id.Length is 0 or > 40 || !id.All(c => char.IsAsciiLetterOrDigit(c) || c == '-')) throw new ArgumentException("Unknown run");
        return Path.Combine(folder, id, file);
    }

    public StreamWriter Create(RunInfo run)
    {
        Directory.CreateDirectory(Path.Combine(folder, run.Id));
        Save(run);
        var csv = new StreamWriter(PathOf(run.Id, "samples.csv")) { AutoFlush = true };
        csv.WriteLine(string.Join(',', Columns));
        return csv;
    }

    public static string CsvLine(double?[] row) => string.Join(',', row.Select(v => v?.ToString("0.###", Inv) ?? ""));

    public void Save(RunInfo run)
    {
        string path = PathOf(run.Id, "run.json");
        File.WriteAllText(path + ".new", JsonSerializer.Serialize(run, Json));
        File.Move(path + ".new", path, true);
    }

    public List<RunInfo> List(string? activeId)
    {
        var runs = new List<RunInfo>();
        if (!Directory.Exists(folder)) return runs;
        foreach (string dir in Directory.GetDirectories(folder))
        {
            try
            {
                var run = JsonSerializer.Deserialize<RunInfo>(File.ReadAllText(Path.Combine(dir, "run.json")), Json)!;
                run.Id = Path.GetFileName(dir); // a folder may have been copied or renamed
                PathOf(run.Id, "run.json");
                if (run.Status == "running" && run.Id != activeId)
                {
                    // The program or the laptop closed during the run. What was logged is still good.
                    run.Status = "interrupted";
                    var test = Tests.All.FirstOrDefault(t => t.Id == run.TestId);
                    if (test != null) run.Stages = Summarise(test, Load(run.Id));
                    Save(run);
                }
                if (run.Ended == null && run.Id != activeId)
                {
                    // Interrupted, or saved by the first version: the last reading tells when it ended
                    var rows = Load(run.Id);
                    run.Ended = run.Started.AddSeconds(rows.Count > 0 ? rows[^1][Time] ?? 0 : 0);
                }
                runs.Add(run);
            }
            catch (Exception e) when (e is IOException or JsonException or ArgumentException or FormatException or UnauthorizedAccessException) { } // not a run folder
        }
        return [.. runs.OrderByDescending(r => r.Started)];
    }

    public List<double?[]> Load(string id)
    {
        var rows = new List<double?[]>();
        using var file = new StreamReader(new FileStream(PathOf(id, "samples.csv"), FileMode.Open, FileAccess.Read, FileShare.ReadWrite));
        file.ReadLine();
        while (file.ReadLine() is string line)
        {
            var parts = line.Split(',');
            if (parts.Length != Columns.Length) continue; // last line cut off by a power loss
            rows.Add([.. parts.Select(p => double.TryParse(p, NumberStyles.Float, Inv, out double v) ? v : (double?)null)]);
        }
        return rows;
    }

    /// <summary>
    /// Averages the end of each stage, when temperatures have settled: the last 5 minutes, or the last
    /// half of a shorter stage. For spikes only the moments at full load are counted.
    /// </summary>
    public static List<StageResult> Summarise(TestPlan test, List<double?[]> rows)
    {
        var results = new List<StageResult>();
        double start = 0;
        for (int i = 0; i < test.Stages.Length; i++)
        {
            var stage = test.Stages[i];
            double end = start + stage.Seconds;
            double from = end - Math.Min(300, stage.Seconds / 2.0);
            // Skip a stage that was cut short: its average would not be comparable
            if (rows.Count > 0 && rows[^1][Time] >= end - 5)
            {
                var used = rows.Where(r => r[StageCol] == i && r[Time] >= from && r[Time] < end && r[UnderLoad] == 1).ToList();
                var average = new Dictionary<string, double>();
                var max = new Dictionary<string, double>();
                for (int c = FirstMeasured; c < Charger; c++)
                {
                    var values = used.Where(r => r[c] != null).Select(r => r[c]!.Value).ToList();
                    if (values.Count == 0) continue;
                    average[Columns[c]] = Math.Round(values.Average(), 2);
                    max[Columns[c]] = Math.Round(values.Max(), 2);
                }
                if (used.Count > 0) results.Add(new(i, stage.Name, stage.Kind, start, end, from, end, used.Count, average, max));
            }
            start = end;
        }
        return results;
    }

    /// <summary>One line per stage of every run, for a spreadsheet or the heat model.</summary>
    public string SummaryCsv(string? activeId)
    {
        var text = new StringBuilder("run,started,ended,test,setup,room_temp_c,power_mode,status,simulated,stage,measured_from_s,measured_to_s");
        string[] measured = Columns[FirstMeasured..Charger];
        foreach (string c in measured) text.Append($",{c}_avg,{c}_max");
        text.AppendLine();
        foreach (var run in List(activeId))
            foreach (var s in run.Stages)
            {
                text.Append(Inv, $"{run.Id},{run.Started:yyyy-MM-dd HH:mm:ss},{run.Ended:yyyy-MM-dd HH:mm:ss},{run.TestId},{run.Setup},{run.RoomTemp},{run.PowerMode},{run.Status},{(run.Simulated ? 1 : 0)},{s.Name},{s.MeasuredFrom},{s.MeasuredTo}");
                foreach (string c in measured)
                    text.Append(Inv, $",{(s.Average.TryGetValue(c, out double a) ? a : null)},{(s.Max.TryGetValue(c, out double m) ? m : null)}");
                text.AppendLine();
            }
        return text.ToString();
    }

    /// <summary>All runs, the summary and the sensor list in one zip.</summary>
    public byte[] Zip(string? activeId, string sensorReport)
    {
        using var memory = new MemoryStream();
        using (var zip = new ZipArchive(memory, ZipArchiveMode.Create, true))
        {
            Add("summary.csv", SummaryCsv(activeId));
            Add("sensors.txt", sensorReport);
            foreach (var run in List(activeId))
                foreach (string file in new[] { "run.json", "samples.csv" })
                    if (File.Exists(PathOf(run.Id, file)))
                    {
                        using var reader = new StreamReader(new FileStream(PathOf(run.Id, file), FileMode.Open, FileAccess.Read, FileShare.ReadWrite));
                        Add($"{run.Id}/{file}", reader.ReadToEnd());
                    }

            void Add(string name, string content)
            {
                using var writer = new StreamWriter(zip.CreateEntry(name).Open());
                writer.Write(content);
            }
        }
        return memory.ToArray();
    }
}
