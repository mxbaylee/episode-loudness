/** Linked 5 ms look-ahead limiter. Supply delay more zeros to emit the tail. */
final class Limiter {
    private static final double CEILING = Math.pow(10, -1.5 / 20);
    private final TruePeak left = new TruePeak();
    private final TruePeak right;
    private final double[] audio;
    private final double release;
    private final double[] attack;
    private final double[] maxima;
    private final long[] expires;
    private final int hold;
    final int delay;
    private int position;
    private int head, tail;
    private int tap;
    private long frame;
    private double sum;
    private double gain = 1;

    Limiter(int rate, int channels) {
        delay = (int) Math.round(0.005 * rate);
        audio = new double[delay * channels];
        right = channels == 2 ? new TruePeak() : null;
        release = -Math.expm1(-1 / (0.100 * rate));
        // Each detected peak covers all contributing samples. Leave enough
        // room for the 32-tap FIR between the end of attack and the delay.
        attack = new double[(int) Math.round(0.004 * rate)];
        hold = delay + TruePeak.TAPS;
        maxima = new double[hold + 2];
        expires = new long[maxima.length];
    }

    // Monotonic deque of above-threshold peaks in the look-ahead interval.
    private double reduction(double peak) {
        if (head != tail && expires[head] <= frame) head = (head + 1) % maxima.length;
        if (peak > CEILING) {
            while (head != tail) {
                int last = (tail + maxima.length - 1) % maxima.length;
                if (maxima[last] > peak) break;
                tail = last;
            }
            maxima[tail] = peak;
            expires[tail] = frame + hold;
            tail = (tail + 1) % maxima.length;
        }
        return head == tail ? 0 : 1 - CEILING / maxima[head];
    }

    // Returns the factor applied to this outgoing frame, or zero while priming.
    double step(double l, double r, byte[] output, int offset) {
        double peak = left.next(l, CEILING);
        if (right != null) peak = Math.max(peak, right.next(r, CEILING));
        double target = reduction(peak);
        sum += target - attack[tap];
        attack[tap] = target;
        tap = (tap + 1) % attack.length;
        double allowed = 1 - sum / attack.length;
        gain = Math.min(allowed, gain + (1 - gain) * release);
        if (gain > 1 - 1e-10) gain = 1;

        double oldLeft = audio[position];
        audio[position++] = l;
        double oldRight = 0;
        if (right != null) {
            oldRight = audio[position];
            audio[position++] = r;
        }
        if (position == audio.length) position = 0;
        if (frame++ < delay) return 0;
        encode(oldLeft * gain, output, offset);
        if (right != null) encode(oldRight * gain, output, offset + 2);
        return gain;
    }

    private static void encode(double sample, byte[] output, int index) {
        if (!Double.isFinite(sample) || Math.abs(sample) >= 1) {
            throw new ArithmeticException("Invalid or clipped sample after limiting");
        }
        int value = (int) Math.round(sample * 32768);
        output[index] = (byte) value;
        output[index + 1] = (byte) (value >> 8);
    }
}
