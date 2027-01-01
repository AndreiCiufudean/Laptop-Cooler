namespace CoolerTest;

/// <summary>One part of a test. Cpu and Gpu are load levels from 0 to 1.</summary>
/// <param name="Kind">idle, low, spikes, high, cpu, gpu or cooldown</param>
/// <param name="BurstOn">For spikes: seconds at Cpu/Gpu, then BurstOff seconds at RestCpu/RestGpu, repeated.</param>
public record Stage(string Name, string Kind, int Seconds, double Cpu, double Gpu,
    int BurstOn = 0, int BurstOff = 0, double RestCpu = 0, double RestGpu = 0)
{
    /// <summary>Load at a moment inside the stage, and whether it counts as "under load".</summary>
    public (double cpu, double gpu, bool on) At(double t)
    {
        if (BurstOn == 0) return (Cpu, Gpu, true);
        bool on = t % (BurstOn + BurstOff) < BurstOn;
        return on ? (Cpu, Gpu, true) : (RestCpu, RestGpu, false);
    }
}

public record TestPlan(string Id, string Name, string Description, Stage[] Stages)
{
    public int Seconds => Stages.Sum(s => s.Seconds);

    public (Stage stage, int index, double start) StageAt(double t)
    {
        double start = 0;
        for (int i = 0; i < Stages.Length; i++)
        {
            if (t < start + Stages[i].Seconds || i == Stages.Length - 1) return (Stages[i], i, start);
            start += Stages[i].Seconds;
        }
        throw new InvalidOperationException("A test needs at least one stage");
    }
}

/// <summary>The preprogrammed tests. Change or add tests here.</summary>
public static class Tests
{
    static Stage Idle(int s) => new("Idle", "idle", s, 0, 0);
    static Stage Cool(int s) => new("Cool-down", "cooldown", s, 0, 0);
    static Stage Low(int s) => new("Low load", "low", s, 0.15, 0.10);
    static Stage High(int s) => new("High load", "high", s, 1, 1);
    // 30 s at full load, 30 s at low load, over and over
    static Stage Spikes(int s) => new("Load spikes", "spikes", s, 1, 1, 30, 30, 0.10, 0.05);

    public static readonly TestPlan[] All =
    [
        new("quick", "Quick check", "Two minutes of full load, to see that everything works. Too short for comparing setups.",
            [Idle(30), High(120), Cool(30)]),
        new("low", "Low load", "Light work such as browsing or writing: CPU at 15 %, GPU at 10 %.",
            [Idle(120), Low(600)]),
        new("spikes", "Load spikes", "Full load for 30 seconds, then light load for 30 seconds, 12 times.",
            [Idle(120), Spikes(720), Cool(120)]),
        new("high", "High load", "CPU and GPU at full load for 15 minutes. The best single test of the cooler.",
            [Idle(120), High(900), Cool(180)]),
        new("sides", "One side at a time", "CPU alone, then GPU alone. Shows what each pair of fans does.",
            [Idle(120), new("CPU only", "cpu", 480, 1, 0), Cool(240), new("GPU only", "gpu", 480, 0, 1), Cool(120)]),
        new("full", "Full session", "Low load, spikes and high load in one run. Start it and leave the laptop alone.",
            [Idle(120), Low(480), Spikes(480), Cool(120), High(900), Cool(180)]),
    ];
}
