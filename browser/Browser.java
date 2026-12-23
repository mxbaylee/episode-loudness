import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import org.teavm.jso.JSBody;
import org.teavm.jso.JSByRef;

/** Worker adapter. The JVM and browser share Render, Loudness, Compressor and Limiter. */
public final class Browser implements Render.IO {
    @JSBody(script = "return self.job.rate;")
    private static native int rate();
    @JSBody(script = "return self.job.channels;")
    private static native int channels();
    @JSBody(script = "return self.job.hostStart;")
    private static native double hostStart();
    @JSBody(script = "return new Int8Array(self.job.pcm);")
    @JSByRef
    private static native byte[] data();
    @JSBody(params = {"name","block","used","time","estimate","desired","gain","compression",
                      "limiter","minimum","level"},
            script = "self.interval(name,block,used,time,estimate,desired,gain,compression,limiter,minimum,level);")
    private static native void emit(String name, @JSByRef byte[] block, int used, double time,
            double estimate, double desired, double gain, double compression, double limiter,
            double minimum, double level);
    @JSBody(params = {"name","lufs","peak","host"}, script = "self.finish(name,lufs,peak,host);")
    private static native void done(String name, double lufs, double peak, double host);

    private final byte[] input = data();
    private final int rate = rate();
    private final int channels = channels();
    private final double start = hostStart();

    public static void main(String[] args) throws IOException {
        Browser io = new Browser();
        new Render(io.rate, io.channels).run(io, true);
        io.original();
    }

    public InputStream open() {
        return new ByteArrayInputStream(input);
    }

    public Render.Sink output(String name) {
        return new Meter(name);
    }

    private void original() {
        Meter meter = new Meter("original");
        byte[] buf = new byte[rate / 10 * channels * 2];
        for (int i = 0; i < input.length; i += buf.length) {
            int size = Math.min(buf.length, input.length - i);
            System.arraycopy(input, i, buf, 0, size);
            meter.interval(buf, size, (i + size) / (2.0 * channels * rate),
                    Double.NaN, Double.NaN, 0, 0, 0, 0);
        }
        meter.close();
    }

    private final class Meter implements Render.Sink {
        final String name;
        final Loudness overall = new Loudness(rate, channels);
        final Loudness host = new Loudness(rate, channels);
        final TruePeak.Scan peak = new TruePeak.Scan(channels);
        final double[] samples = new double[rate / 10 * channels];

        Meter(String name) {
            this.name = name;
        }

        public void interval(byte[] pcm, int used, double time, double estimate, double desired,
                             double gain, double compression, double limiter, double minimum) {
            for (int i = 0; i < used; i += 2) {
                samples[i/2] = ((pcm[i] & 255) | (pcm[i+1] << 8)) / 32768.0;
            }
            peak.measure(samples, used / (2 * channels));
            boolean complete = used == samples.length * 2;
            if (complete) {
                overall.tick(samples);
                // The built-in examples have continuous host speech from the first host label to EOF.
                if (start >= 0 && time > start) host.tick(samples);
            }
            emit(name, pcm, used, time, estimate, desired, gain, compression, limiter,
                    minimum, complete ? overall.shortTerm() : Double.NaN);
        }

        public void close() {
            done(name, overall.integrated(), 20 * Math.log10(peak.finish()), host.integrated());
        }
    }
}
