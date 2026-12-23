/**
 * Fourfold reconstruction per channel. The original sample is phase zero.
 * Three fractional-delay FIRs interpolate the quarter points. The window is
 * centered 16 samples behind the current input, with zeros outside the track.
 */
final class TruePeak {
    static final int TAPS = 32;
    private static final double[] QUARTER = phase(0.25);
    private static final double[] HALF = phase(0.5);
    private static final double BOUND = Math.max(norm(QUARTER), norm(HALF));
    private final double[] ring = new double[2 * TAPS];
    private int cursor;
    private int remaining;

    private static double[] phase(double fraction) {
        double[] taps = new double[TAPS];
        double sum = 0;
        for (int i = 0; i < TAPS; i++) {
            double x = Math.PI * (i - (TAPS / 2 - 1) - fraction);
            double theta = x * 2 / TAPS;
            double blackman = 0.42 + 0.5 * Math.cos(theta) + 0.08 * Math.cos(2 * theta);
            taps[i] = blackman * Math.sin(x) / x;
            sum += taps[i];
        }
        for (int i = 0; i < TAPS; i++) taps[i] /= sum;
        return taps;
    }

    private static double norm(double[] taps) {
        double sum = 0;
        for (double tap : taps) sum += Math.abs(tap);
        return sum;
    }

    // The caller's floor must never decrease. The absolute coefficient sum
    // bounds all three FIRs, so sufficiently quiet spans need no convolutions.
    double next(double sample, double floor) {
        ring[cursor] = ring[cursor + TAPS] = sample;
        cursor = (cursor + 1) % TAPS;
        double peak = Math.abs(sample);
        if (peak * BOUND >= floor && peak > 0) remaining = TAPS;
        if (remaining == 0) return peak;
        remaining--;
        double q = 0;
        double h = 0;
        double t = 0;
        for (int i = 0; i < TAPS; i++) {
            double x = ring[cursor + i];
            q += x * QUARTER[i];
            h += x * HALF[i];
            t += x * QUARTER[TAPS - 1 - i];
        }
        return Math.max(Math.max(peak, Math.abs(q)), Math.max(Math.abs(h), Math.abs(t)));
    }

    static final class Scan {
        private final TruePeak[] filters;
        private double max;

        Scan(int channels) {
            filters = channels == 1 ? new TruePeak[]{new TruePeak()} :
                    new TruePeak[]{new TruePeak(), new TruePeak()};
        }

        void measure(double[] samples, int frames) {
            int index = 0;
            for (int i = 0; i < frames; i++) {
                for (TruePeak filter : filters) max = Math.max(max, filter.next(samples[index++], max));
            }
        }

        double finish() {
            for (TruePeak filter : filters) {
                for (int i = 1; i < TAPS; i++) max = Math.max(max, filter.next(0, max));
            }
            return max;
        }
    }
}
