import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.BufferedWriter;
import java.io.Closeable;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayDeque;
import java.util.Locale;

/** Two passes over the same signed 16-bit little-endian PCM. */
public final class Render {
    private final int rate;
    private final int channels;
    private final int tick;
    private final int stride;
    private final byte[] bytes;
    final double[] original;
    final double[] compressed;

    Render(int rate, int channels) {
        this(rate, channels, true);
    }

    Render(int rate, int channels, boolean needsCompression) {
        if ((rate != 44100 && rate != 48000) || (channels != 1 && channels != 2)) {
            throw new IllegalArgumentException("Expected 44100 or 48000 Hz and 1 or 2 channels");
        }
        this.rate = rate;
        this.channels = channels;
        tick = rate / 10;
        stride = channels * 2;
        bytes = new byte[tick * stride];
        original = new double[tick * channels];
        compressed = needsCompression ? new double[original.length] : null;
    }

    public static void main(String[] args) throws IOException {
        if (args.length != 4) {
            throw new IllegalArgumentException("Usage: Render input.pcm sampleRate channels outputDir");
        }
        new Render(Integer.parseInt(args[1]), Integer.parseInt(args[2]))
                .run(new FilesIO(Path.of(args[0]), Path.of(args[3])));
    }

    interface IO {
        InputStream open() throws IOException;
        Sink output(String name) throws IOException;
    }

    interface Sink extends Closeable {
        default void scan(double estimate, double peak, double gain) {}
        void interval(byte[] pcm, int used, double seconds, double estimate, double desired,
                      double gain, double compression, double limiter, double minimum) throws IOException;
    }

    private record FilesIO(Path input, Path dir) implements IO {
        public InputStream open() throws IOException {
            return new BufferedInputStream(Files.newInputStream(input));
        }

        public Sink output(String name) throws IOException {
            Files.createDirectories(dir);
            return new FileSink(dir, name);
        }
    }

    int read(InputStream in) throws IOException {
        int n = in.readNBytes(bytes, 0, bytes.length);
        if (n % stride != 0) throw new IOException("Incomplete PCM frame");
        for (int i = 0; i < n; i += 2) {
            original[i / 2] = ((bytes[i] & 255) | (bytes[i + 1] << 8)) / 32768.0;
        }
        return n / stride;
    }

    private record Estimates(double a, double b, double c) {}

    private final class Analysis {
        private final Loudness raw = new Loudness(rate, channels);
        private final Loudness processed = new Loudness(rate, channels);
        private final Compressor compressor = new Compressor(rate, channels);
        private double compression;

        void process(int frames) {
            compression = compressor.process(original, compressed, frames);
            if (frames == tick) {
                raw.tick(original);
                processed.tick(compressed);
            }
        }

        Estimates estimates() {
            double integrated = raw.integrated();
            return new Estimates(integrated, raw.typical(integrated), processed.integrated());
        }
    }

    void run(IO io) throws IOException {
        run(io, false);
    }

    void run(IO io, boolean comparePeaks) throws IOException {
        Analysis scan = new Analysis();
        TruePeak.Scan raw = new TruePeak.Scan(channels);
        TruePeak.Scan processed = new TruePeak.Scan(channels);
        long frames = 0;
        try (InputStream in = io.open()) {
            int n;
            while ((n = read(in)) > 0) {
                scan.process(n);
                raw.measure(original, n);
                processed.measure(compressed, n);
                frames += n;
            }
        }
        if (frames == 0) throw new IOException("Empty input");
        double peak = raw.finish();
        double compressedPeak = processed.finish();
        Estimates full = scan.estimates();

        // Recreate the compressor from silence and start the progressive
        // controllers with no information from the first pass.
        Analysis live = new Analysis();
        Activity clock = new Activity();
        try (InputStream in = io.open();
             Output sa = new Output(io, "scan-a", full.a, peak);
             Output plus3 = comparePeaks ? new Output(io, "scan-plus3", full.a, peak, 3) : null;
             Output plus6 = comparePeaks ? new Output(io, "scan-plus6", full.a, peak, 6) : null;
             Output sb = new Output(io, "scan-b", full.b, peak);
             Output sc = new Output(io, "scan-c", full.c, compressedPeak);
             Output la = new Output(io, "live-a");
             Output lb = new Output(io, "live-b");
             Output lc = new Output(io, "live-c")) {
            int n;
            while ((n = read(in)) > 0) {
                frames -= n;
                live.process(n);
                clock.observe(n);
                Estimates prefix = live.estimates();
                sa.render(original, n, null, full.a, 0);
                if (comparePeaks) {
                    plus3.render(original, n, null, full.a, 0);
                    plus6.render(original, n, null, full.a, 0);
                }
                sb.render(original, n, null, full.b, 0);
                sc.render(compressed, n, null, full.c, live.compression);
                la.render(original, n, clock, prefix.a, 0);
                lb.render(original, n, clock, prefix.b, 0);
                lc.render(compressed, n, clock, prefix.c, live.compression);
            }
            if (frames != 0) throw new IOException("PCM length changed between passes");
            for (Output out : new Output[]{sa, sb, sc, la, lb, lc}) out.finish();
            if (comparePeaks) {
                plus3.finish();
                plus6.finish();
            }
        }
    }

    final class Activity {
        private static final double MIN_POWER = 3.162277660168379e-6; // -55 dBFS
        private final boolean[] canMove = new boolean[10];
        private int active;
        private boolean previous;

        void observe(int frames) {
            int length = tick / 10;
            for (int start = 0; start < frames; start += length) {
                canMove[start / length] = previous && active >= 100;
                if (start + length > frames) break;
                double l = 0;
                double r = 0;
                for (int i = start * channels; i < (start + length) * channels; i += channels) {
                    l += original[i] * original[i];
                    if (channels == 2) r += original[i + 1] * original[i + 1];
                }
                previous = Math.max(l, r) > length * MIN_POWER;
                if (previous && active < 100) active++;
            }
        }
    }

    static double correction(double estimate) {
        return Double.isFinite(estimate) ? Math.min(12, -16 - estimate) : 0;
    }

    private static String number(double value) {
        return Double.isFinite(value) ? String.format(Locale.ROOT, "%.9f", value) : "";
    }

    private record Snapshot(double estimate, double desired, double gain, double compression) {}

    final class Output implements Closeable {
        private final Sink sink;
        private final Limiter limiter = new Limiter(rate, channels);
        private final byte[] pcm = new byte[bytes.length];
        // At most a full tick and a final partial tick waiting on the delay line.
        private final ArrayDeque<Snapshot> pending = new ArrayDeque<>(2);
        private long written;
        private int used;
        private double minimum = 1;
        private double lastFactor = 1;
        private double desired;
        private double gain;

        Output(IO io, String name) throws IOException {
            sink = io.output(name);
        }

        Output(IO io, String name, double estimate, double peak) throws IOException {
            this(io, name, estimate, peak, 0);
        }

        Output(IO io, String name, double estimate, double peak, double allowance) throws IOException {
            this(io, name);
            double peakDb = peak > 0 ? 20 * Math.log10(peak) : Double.NEGATIVE_INFINITY;
            gain = desired = Math.min(correction(estimate), -2 - peakDb + allowance);
            sink.scan(estimate, peakDb, gain);
        }

        void render(double[] samples, int frames, Activity clock, double estimate,
                    double compression) throws IOException {
            int length = tick / 10;
            for (int start = 0; start < frames; start += length) {
                int n = Math.min(length, frames - start);
                double delta = 0;
                if (clock != null && clock.canMove[start / length]) {
                    double seconds = (double) n / rate;
                    delta = Math.max(-3 * seconds, Math.min(seconds, desired - gain));
                }
                double scale = Math.pow(10, gain / 20);
                double step = delta == 0 ? 1 : Math.pow(10, delta / (20 * n));
                for (int i = start * channels; i < (start + n) * channels; i += channels) {
                    scale *= step;
                    emit(samples[i] * scale, channels == 2 ? samples[i + 1] * scale : 0);
                }
                gain += delta;
            }
            // The new prefix can only influence samples after this tick.
            if (clock != null && Double.isFinite(estimate)) desired = correction(estimate);
            pending.addLast(new Snapshot(estimate, desired, gain, compression));
        }

        private void emit(double left, double right) throws IOException {
            double factor = limiter.step(left, right, pcm, used);
            if (factor == 0) return;
            lastFactor = factor;
            minimum = Math.min(minimum, factor);
            used += stride;
            if (used == pcm.length) writeInterval();
        }

        private void writeInterval() throws IOException {
            Snapshot row = pending.removeFirst();
            written += used / stride;
            sink.interval(pcm, used, (double) written / rate, row.estimate, row.desired,
                    row.gain, row.compression, 20 * Math.log10(lastFactor), 20 * Math.log10(minimum));
            minimum = 1;
            used = 0;
        }

        void finish() throws IOException {
            for (int i = 0; i < limiter.delay; i++) emit(0, 0);
            if (used > 0) writeInterval();
            if (!pending.isEmpty()) throw new IOException("Unwritten output interval");
        }

        @Override public void close() throws IOException {
            sink.close();
        }
    }

    private static final class FileSink implements Sink {
        private final String name;
        private final OutputStream audio;
        private final BufferedWriter trace;

        FileSink(Path dir, String name) throws IOException {
            this.name = name;
            audio = new BufferedOutputStream(Files.newOutputStream(dir.resolve(name + ".pcm"),
                    StandardOpenOption.CREATE_NEW));
            try {
                trace = Files.newBufferedWriter(dir.resolve(name + ".csv"), StandardOpenOption.CREATE_NEW);
                trace.write("time,estimate,desired,gain,compression,limiter,limiter_min\n");
            } catch (IOException error) {
                audio.close();
                throw error;
            }
        }

        public void scan(double estimate, double peakDb, double gain) {
            System.out.printf(Locale.ROOT, "%s estimate=%s peak=%s gain=%s%n",
                    name, number(estimate), number(peakDb), number(gain));
        }

        public void interval(byte[] pcm, int used, double seconds, double estimate, double desired,
                             double gain, double compression, double limiter, double minimum) throws IOException {
            audio.write(pcm, 0, used);
            trace.write(number(seconds) + "," + number(estimate) + "," + number(desired)
                    + "," + number(gain) + "," + number(compression) + "," + number(limiter)
                    + "," + number(minimum) + "\n");
        }

        @Override public void close() throws IOException {
            try (audio; trace) {
                // Both resources must close even when a flush fails.
            }
        }
    }
}
