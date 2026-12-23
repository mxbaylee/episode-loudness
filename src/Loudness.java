/** BS.1770 energy measurements on complete 100 ms ticks, for mono or stereo. */
final class Loudness {
    private final Weight left;
    private final Weight right;
    private final Histogram blocks = new Histogram();
    private final Histogram passages = new Histogram();
    private final double[] ticks = new double[30];
    private long elapsed;

    Loudness(int rate, int channels) {
        left = new Weight(rate);
        right = channels == 2 ? new Weight(rate) : null;
    }

    void tick(double[] samples) {
        double energy = 0;
        if (right == null) {
            for (double sample : samples) {
                double l = left.filter(sample);
                energy += 2 * l * l; // dual-mono listening reference
            }
            energy /= samples.length;
        } else {
            for (int i = 0; i < samples.length; i += 2) {
                double l = left.filter(samples[i]);
                double r = right.filter(samples[i + 1]);
                energy += l * l + r * r;
            }
            energy /= samples.length / 2;
        }
        ticks[(int) (elapsed++ % ticks.length)] = energy;
        if (elapsed >= 4) blocks.add(mean(4));
        if (elapsed >= 30 && elapsed % 10 == 0) passages.add(mean(30));
    }

    private double mean(int n) {
        // Re-sum small windows to avoid accumulating roundoff through long silences.
        double sum = 0;
        for (int i = 1; i <= n; i++) sum += ticks[(int) ((elapsed - i) % ticks.length)];
        return sum / n;
    }

    double shortTerm() {
        return elapsed < 30 ? Double.NaN : lufs(mean(30));
    }

    double integrated() {
        return blocks.integrated();
    }

    double typical(double integrated) {
        return Double.isFinite(integrated) ? passages.median(integrated) : Double.NaN;
    }

    private static double lufs(double energy) {
        return -0.691 + 10 * Math.log10(energy);
    }

    // Bins retain energy, so no rounding of the measurement even for steady tones.
    // Only gate decisions and passage ranks within a 0.1 LU bin are approximate.
    private static final class Histogram {
        private static final double FLOOR = -70;
        private static final int SIZE = 901; // last bin holds everything >= +20 LUFS
        private final long[] count = new long[SIZE];
        private final double[] sum = new double[SIZE];
        private long total;
        private double energy;

        void add(double power) {
            if (!(power > 0) || !Double.isFinite(power)) return;
            double level = lufs(power);
            if (level <= FLOOR) return;
            int bin = Math.min(SIZE - 1, (int) ((level - FLOOR) * 10));
            count[bin]++;
            sum[bin] += power;
            total++;
            energy += power;
        }

        private int firstEligible(double gate, boolean inclusive) {
            if (gate <= FLOOR) return 0;
            int bin = Math.min(SIZE - 1, (int) ((gate - FLOOR) * 10));
            if (count[bin] == 0) return bin + 1;
            double level = lufs(sum[bin] / count[bin]);
            return (inclusive ? level >= gate : level > gate) ? bin : bin + 1;
        }

        double integrated() {
            if (total == 0) return Double.NaN;
            int start = firstEligible(lufs(energy / total) - 10, false);
            long n = 0;
            double power = 0;
            for (int i = start; i < SIZE; i++) {
                n += count[i];
                power += sum[i];
            }
            return n == 0 ? Double.NaN : lufs(power / n);
        }

        double median(double fallback) {
            int start = firstEligible(fallback - 10, true);
            long n = 0;
            for (int i = start; i < SIZE; i++) n += count[i];
            if (n < 3) return fallback;
            return (rank(start, (n - 1) / 2) + rank(start, n / 2)) / 2;
        }

        private double rank(int start, long index) {
            for (int i = start; i < SIZE; i++) {
                if (index < count[i]) return lufs(sum[i] / count[i]);
                index -= count[i];
            }
            throw new IllegalStateException("Invalid passage rank");
        }
    }

    // K weighting. ITU-R BS.1770-5 Annex 1 coefficients at 48 kHz, with
    // the shelf and RLB high-pass sections retuned for 44.1 kHz.
    private static final class Weight {
        private final double b0, b1, b2, a1, a2, h1, h2;
        private double s1, s2, p1, p2;

        Weight(int rate) {
            if (rate == 48000) {
                b0 = 1.53512485958697;
                b1 = -2.69169618940638;
                b2 = 1.19839281085285;
                a1 = -1.69065929318241;
                a2 = 0.73248077421585;
                h1 = -1.99004745483398;
                h2 = 0.99007225036621;
            } else {
                b0 = 1.530841230050348;
                b1 = -2.650979995154729;
                b2 = 1.169079079921587;
                a1 = -1.663655113256020;
                a2 = 0.712595428073225;
                h1 = -1.989169673629795;
                h2 = 0.989199035787039;
            }
        }

        double filter(double x) {
            double y = b0 * x + s1;
            s1 = b1 * x - a1 * y + s2;
            s2 = b2 * x - a2 * y;
            double z = y + p1;
            p1 = -2 * y - h1 * z + p2;
            p2 = y - h2 * z;
            if (x == 0 && Math.abs(z) < 1e-90 && Math.abs(y) < 1e-90
                    && Math.abs(p2) < 1e-90 && Math.abs(s2) < 1e-90) {
                s1 = s2 = p1 = p2 = 0; // avoid denormals on digital silence
            }
            return z;
        }
    }
}
