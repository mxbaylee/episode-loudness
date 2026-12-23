import android.os.Debug;
import java.io.BufferedReader;
import java.io.FileReader;
import java.io.IOException;
import java.io.InputStream;
import java.util.Arrays;
import java.util.Locale;

/** One fresh ART process for each workload. No decoder, disk I/O or playback in timed regions. */
public final class Cost implements Render.IO, Render.Sink {
    private static final int RATE = 48000;
    private static final int FRAMES = RATE / 10;
    private static final int TICKS = 300;
    private final String mode;
    private final char algorithm;
    private final int channels;
    private final double[][] source;
    private final long[] elapsed = new long[TICKS];
    private long written;
    private long checksum;

    Cost(String mode, int channels) {
        this.mode = mode;
        this.channels = channels;
        algorithm = mode.charAt(mode.length() - 1);
        source = new double[4][FRAMES * channels];
        // Repeat an identical sequence of loud and quiet harmonics, silence and peaks.
        for (int shape = 0; shape < 3; shape++) {
            for (int i = 0; i < FRAMES; i++) {
                for (int c = 0; c < channels; c++) {
                    double phase = 2 * Math.PI * (c == 0 ? 190 : 270) * i / RATE;
                    double a = shape == 0 ? 0.4 : 0.045;
                    double x = a * (Math.sin(phase) + 0.4 * Math.sin(3 * phase));
                    source[shape][i * channels + c] = Math.rint(x * 32768) / 32768;
                }
            }
        }
        source[2][FRAMES * channels / 2] = 0.999;
    }

    public InputStream open() { throw new UnsupportedOperationException(); }
    public Render.Sink output(String name) { return this; }
    public void close() {}

    public void interval(byte[] pcm, int used, double seconds, double estimate, double desired,
                         double gain, double compression, double limiter, double minimum) {
        written += used;
        checksum = 31 * checksum + pcm[used - 1] + pcm[1];
    }

    private static long heap() {
        Runtime rt = Runtime.getRuntime();
        return rt.totalMemory() - rt.freeMemory();
    }

    private static long hwm() throws IOException {
        try (BufferedReader in = new BufferedReader(new FileReader("/proc/self/status"))) {
            String line;
            while ((line = in.readLine()) != null) {
                if (line.startsWith("VmHWM:")) return Long.parseLong(line.trim().split("\\s+")[1]);
            }
        }
        return -1;
    }

    private static long allocated() {
        String stat = Debug.getRuntimeStat("art.gc.bytes-allocated");
        return stat == null ? -1 : Long.parseLong(stat);
    }

    private void trial(int run) throws IOException {
        boolean scan = mode.startsWith("scan-");
        boolean live = mode.startsWith("live-");
        boolean fixed = mode.startsWith("fixed-");
        boolean bypass = mode.equals("copy");
        if (!(scan || live || fixed || bypass)) throw new IllegalArgumentException(mode);
        written = checksum = 0;
        System.gc();
        long before = heap();
        Render engine = new Render(RATE, channels, algorithm == 'c');
        double[] input = engine.original;
        double[] compressed = engine.compressed;
        Compressor compressor = compressed == null ? null : new Compressor(RATE, channels);
        Loudness meter = scan || live ? new Loudness(RATE, channels) : null;
        TruePeak.Scan peaks = scan ? new TruePeak.Scan(channels) : null;
        Render.Activity activity = live ? engine.new Activity() : null;
        // Same precomputed correction in both fixed cases, isolating compressor cost.
        Render.Output output = live ? engine.new Output(this, mode)
                : fixed ? engine.new Output(this, mode, -13, 1.0) : null;
        long setup = heap() - before;
        long bytes = allocated();
        long start = Debug.threadCpuTimeNanos();
        for (int tick = 0; tick < TICKS; tick++) {
            int n = tick % 100;
            double[] block = source[n < 10 ? 0 : n == 85 ? 2 : n >= 90 ? 3 : 1];
            long t = System.nanoTime();
            System.arraycopy(block, 0, input, 0, input.length);
            double reduction = compressor == null ? 0 : compressor.process(input, compressed, FRAMES);
            double[] audio = compressor == null ? input : compressed;
            double estimate = Double.NaN;
            if (meter != null) {
                meter.tick(audio);
                if (live || tick == TICKS - 1) {
                    estimate = meter.integrated();
                    if (algorithm == 'b') estimate = meter.typical(estimate);
                }
            }
            if (scan) {
                peaks.measure(audio, FRAMES);
                if (tick == TICKS - 1) {
                    checksum = Double.doubleToLongBits(estimate + peaks.finish());
                }
            } else if (bypass) {
                checksum = checksum * 31 + Double.doubleToLongBits(audio[7]);
            } else {
                if (live) activity.observe(FRAMES);
                output.render(audio, FRAMES, activity, estimate, reduction);
                if (tick == TICKS - 1) output.finish();
            }
            elapsed[tick] = System.nanoTime() - t;
        }
        long cpu = Debug.threadCpuTimeNanos() - start;
        long endBytes = allocated();
        if (output != null && written != 2L * channels * TICKS * FRAMES) {
            throw new AssertionError("output frame mismatch");
        }
        if (run == 0) return;
        Arrays.sort(elapsed);
        System.out.printf(Locale.US, "COST,%s,%d,%d,%.4f,%.4f,%.4f,%d,%d,%d,%d,%d%n",
                mode, channels, run, cpu / 1e6, elapsed[284] / 1e6, elapsed[299] / 1e6,
                setup, bytes < 0 ? -1 : endBytes - bytes, Debug.getPss(), hwm(), checksum);
    }

    public static void main(String[] args) throws IOException {
        Cost probe = new Cost(args[0], Integer.parseInt(args[1]));
        for (int i = 0; i <= 3; i++) probe.trial(i);
    }
}
