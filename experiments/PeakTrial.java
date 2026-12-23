import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.Locale;

/** Offline sweep of scan A. Count the reduction actually applied to outgoing frames. */
public final class PeakTrial {
    private static final double TENTH = Math.pow(10, -0.1 / 20);
    private static final double ONE = Math.pow(10, -1.0 / 20);
    private final int rate, channels;
    private final Path source;
    private final Render reader;

    private PeakTrial(Path source, int rate, int channels) {
        this.source = source;
        this.rate = rate;
        this.channels = channels;
        reader = new Render(rate, channels, false);
    }

    public static void main(String[] args) throws IOException {
        new PeakTrial(Path.of(args[0]), Integer.parseInt(args[1]), Integer.parseInt(args[2])).run();
    }

    private void run() throws IOException {
        Loudness meter = new Loudness(rate, channels);
        TruePeak.Scan scan = new TruePeak.Scan(channels);
        try (var in = new BufferedInputStream(Files.newInputStream(source))) {
            int n;
            while ((n = reader.read(in)) > 0) {
                if (n == rate / 10) meter.tick(reader.original);
                scan.measure(reader.original, n);
            }
        }
        double target = Render.correction(meter.integrated());
        double cap = -2 - 20 * Math.log10(scan.finish());
        System.out.println("policy,gain,frames,tenth,one,longest_one,max_reduction");
        render("cap", Math.min(target, cap));
        render("plus3", Math.min(target, cap + 3));
        render("plus6", Math.min(target, cap + 6));
        render("target", target);
    }

    private void render(String name, double gain) throws IOException {
        Limiter limiter = new Limiter(rate, channels);
        double scale = Math.pow(10, gain / 20);
        byte[] frame = new byte[2 * channels];
        double minimum = 1;
        long frames = 0, tenth = 0, one = 0, longest = 0, run = 0;
        try (var in = new BufferedInputStream(Files.newInputStream(source));
             var out = new BufferedOutputStream(Files.newOutputStream(
                     source.resolveSibling(name + ".pcm"), StandardOpenOption.CREATE_NEW))) {
            int n;
            do {
                n = reader.read(in);
                // Drain the look-ahead delay exactly once, including partial final blocks.
                int length = n == 0 ? limiter.delay : n;
                for (int i = 0; i < length; i++) {
                    double l = n == 0 ? 0 : reader.original[i * channels] * scale;
                    double r = n == 0 || channels == 1 ? 0 : reader.original[2 * i + 1] * scale;
                    double factor = limiter.step(l, r, frame, 0);
                    if (factor == 0) continue;
                    out.write(frame);
                    frames++;
                    minimum = Math.min(minimum, factor);
                    if (factor <= TENTH) tenth++;
                    if (factor <= ONE) {
                        one++;
                        longest = Math.max(longest, ++run);
                    } else {
                        run = 0;
                    }
                }
            } while (n != 0);
        }
        System.out.printf(Locale.ROOT, "%s,%.9f,%d,%d,%d,%d,%.9f%n",
                name, gain, frames, tenth, one, longest, -20 * Math.log10(minimum));
    }
}
