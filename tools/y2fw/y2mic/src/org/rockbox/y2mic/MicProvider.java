/*
 * Rockbox microphone helper (rockbox-player, Innioasis Y2): see
 * AndroidManifest.xml. openFile() returns the read end of a pipe; a thread
 * records from the microphone into the write end until the reader closes it.
 * getType() of .../input says which microphone that would be.
 */
package org.rockbox.y2mic;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Intent;
import android.content.IntentFilter;
import android.database.Cursor;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.net.Uri;
import android.os.Binder;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.util.Log;

import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.OutputStream;

public class MicProvider extends ContentProvider
{
    private static final String TAG = "RockboxMic";
    private static final Object lock = new Object();
    private static Recorder current;

    @Override public boolean onCreate() { return true; }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode)
            throws FileNotFoundException
    {
        if (!callerAllowed())
            throw new SecurityException("microphone: only Rockbox may open it");
        int rate = 16000;
        try
        {
            String r = uri.getQueryParameter("rate");
            if (r != null)
                rate = Math.max(8000, Math.min(48000, Integer.parseInt(r)));
        }
        catch (NumberFormatException ignored) { }

        ParcelFileDescriptor[] pipe;
        try
        {
            pipe = ParcelFileDescriptor.createPipe();
        }
        catch (IOException e)
        {
            throw new FileNotFoundException("pipe: " + e);
        }
        synchronized (lock)
        {
            /* one recording at a time: a new reader takes over */
            if (current != null)
                current.finish();
            current = new Recorder(rate, pipe[1]);
            current.start();
        }
        return pipe[0];
    }

    private boolean callerAllowed()
    {
        int uid = Binder.getCallingUid();
        if (uid == Process.myUid() || uid == 0 || uid == 2000 /* adb */)
            return true;
        String[] pkgs = getContext().getPackageManager().getPackagesForUid(uid);
        if (pkgs != null)
            for (String p : pkgs)
                if ("org.rockbox".equals(p))
                    return true;
        Log.w(TAG, "refused uid " + uid);
        return false;
    }

    private static class Recorder extends Thread
    {
        private final int rate;
        private final ParcelFileDescriptor out;
        private volatile boolean quit;

        Recorder(int rate, ParcelFileDescriptor out)
        {
            super("rockbox mic");
            this.rate = rate;
            this.out = out;
        }

        void finish() { quit = true; }

        @Override
        public void run()
        {
            AudioRecord rec = null;
            OutputStream os = new ParcelFileDescriptor.AutoCloseOutputStream(out);
            try
            {
                int min = AudioRecord.getMinBufferSize(rate,
                        AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
                rec = new AudioRecord(MediaRecorder.AudioSource.MIC, rate,
                        AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
                        Math.max(min * 4, rate));
                if (rec.getState() != AudioRecord.STATE_INITIALIZED)
                {
                    Log.w(TAG, "AudioRecord didn't initialise at " + rate + " Hz");
                    return;
                }
                rec.startRecording();
                Log.i(TAG, "recording at " + rate + " Hz");
                short[] s = new short[rate / 50];        /* 20 ms */
                byte[] b = new byte[s.length * 2];
                while (!quit)
                {
                    int n = rec.read(s, 0, s.length);
                    if (n <= 0)
                        break;
                    for (int i = 0; i < n; i++)
                    {
                        b[2 * i] = (byte) s[i];
                        b[2 * i + 1] = (byte) (s[i] >> 8);
                    }
                    os.write(b, 0, n * 2);   /* throws once the reader closes */
                }
            }
            catch (IOException e)
            {
                /* the reader went away: done */
            }
            catch (RuntimeException e)
            {
                Log.w(TAG, "recording failed", e);
            }
            finally
            {
                if (rec != null)
                {
                    try { rec.stop(); } catch (IllegalStateException ignored) { }
                    rec.release();
                }
                try { os.close(); } catch (IOException ignored) { }
                synchronized (lock)
                {
                    if (current == this)
                        current = null;
                }
                Log.i(TAG, "stopped");
            }
        }
    }

    @Override public Cursor query(Uri u, String[] p, String s, String[] a, String o) { return null; }
    /* content://org.rockbox.y2mic/input: which microphone a recording would
     * use, "headset" (a wired headset with a microphone is plugged in:
     * Android records from it) or "builtin" */
    @Override
    public String getType(Uri uri)
    {
        if ("/input".equals(uri.getPath()))
        {
            Intent plug = getContext().registerReceiver(null,
                    new IntentFilter(Intent.ACTION_HEADSET_PLUG));
            boolean headsetMic = plug != null
                    && plug.getIntExtra("state", 0) == 1
                    && plug.getIntExtra("microphone", 0) == 1;
            return headsetMic ? "headset" : "builtin";
        }
        return "audio/l16";
    }
    @Override public Uri insert(Uri uri, ContentValues v) { return null; }
    @Override public int delete(Uri uri, String s, String[] a) { return 0; }
    @Override public int update(Uri uri, ContentValues v, String s, String[] a) { return 0; }
}
