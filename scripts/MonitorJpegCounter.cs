using System;
using System.Diagnostics;
using System.IO;

public sealed class OpenV821JpegCounter {
    private byte previous;
    private bool inFrame;
    private long arrival, count, coalesced;
    private double minimum = double.MaxValue, maximum, sum;
    private readonly int every;
    private byte[] sample;
    private int sampleSize, saved;
    private bool taking, ready;
    private long sampleFrame;
    public long Frames { get; private set; }
    public OpenV821JpegCounter(int sampleEvery) { every = sampleEvery; }
    public void ResetBoundary() { previous = 0; inFrame = false; arrival = 0; taking = false; }
    public void Accept(byte[] bytes, int size) {
        long now = Stopwatch.GetTimestamp();
        bool first = true;
        for (int i = 0; i < size; i++) {
            byte b = bytes[i];
            if (previous == 255 && b == 216) {
                inFrame = true;
                taking = every > 0 && saved < 100 && !ready && (Frames + 1) % every == 0;
                if (taking) {
                    if (sample == null) sample = new byte[512 * 1024];
                    sample[0] = 255;
                    sampleSize = 1;
                }
            }
            if (taking && sampleSize == sample.Length) taking = false;
            if (taking) sample[sampleSize++] = b;
            if (inFrame && previous == 255 && b == 217) {
                Frames++;
                inFrame = false;
                if (taking) { ready = true; sampleFrame = Frames; taking = false; }
                if (first && arrival != 0) {
                    double ms = (now - arrival) * 1000.0 / Stopwatch.Frequency;
                    minimum = Math.Min(minimum, ms);
                    maximum = Math.Max(maximum, ms);
                    sum += ms;
                    count++;
                } else if (!first) coalesced++;
                arrival = now;
                first = false;
            }
            previous = b;
        }
    }
    public double[] TakeTiming() {
        double[] timing = {count, count == 0 ? 0 : minimum, count == 0 ? 0 : sum / count,
                           maximum, coalesced};
        count = coalesced = 0; minimum = double.MaxValue; sum = maximum = 0;
        return timing;
    }
    public void SaveSample(string directory) {
        if (!ready) return;
        try {
            using (FileStream file = File.Open(Path.Combine(directory, "frame-" + sampleFrame + ".jpg"),
                                              FileMode.CreateNew)) {
                file.Write(sample, 0, sampleSize);
            }
        } finally {
            ready = false;
            saved++;
        }
    }
}
