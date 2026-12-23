/** Candidate C. One shared dB envelope driven by the louder 50 ms RMS. */
final class Compressor {
    private final int channels;
    private final int length;
    private final double[] squares;
    private final double[] sum = new double[2];
    private final double attack;
    private final double release;
    private int pos;
    private double reduction;

    Compressor(int rate, int channels) {
        this.channels = channels;
        length = rate / 20;
        squares = new double[length * channels];
        attack = -Math.expm1(-1 / (0.020 * rate));
        release = -Math.expm1(-1 / (0.300 * rate));
    }

    double process(double[] input, double[] output, int frames) {
        for (int i = 0; i < frames * channels; i += channels) {
            for (int c = 0; c < channels; c++) {
                double power = input[i + c] * input[i + c];
                sum[c] += power - squares[pos];
                squares[pos++] = power;
            }
            if (pos == squares.length) pos = 0;
            double power = Math.max(sum[0], sum[1]) / length;
            // 2:1 above -15 dBFS. Join to unity at -21 dBFS with matching slopes.
            double over = 10 * Math.log10(Math.max(power, 1e-12)) + 18;
            double target = over <= -3 ? 0 : over >= 3 ? over / 2 : (over + 3) * (over + 3) / 24;
            reduction += (target - reduction) * (target > reduction ? attack : release);
            if (reduction < 1e-12) reduction = 0;
            double scale = reduction == 0 ? 1 : Math.pow(10, -reduction / 20);
            for (int c = 0; c < channels; c++) output[i + c] = input[i + c] * scale;
        }
        return -reduction;
    }
}
