package ke.makao.receipts;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.media.MediaScannerConnection;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.os.Environment;
import android.os.ParcelFileDescriptor;
import android.print.PageRange;
import android.print.PrintAttributes;
import android.print.PrintDocumentAdapter;
import android.print.PrintDocumentInfo;
import android.print.PrintManager;
import android.provider.MediaStore;
import android.util.AtomicFile;
import android.util.Base64;
import android.view.View;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import org.json.JSONObject;

/** Shows the offline app in assets/ and gives it the few things a page can't do: keep, save, share and print files. */
public class MainActivity extends Activity {
    private static final int PICK = 1, STORAGE = 2;
    private static final String FOLDER = "Makao Receipts";
    private WebView web;
    private ValueCallback<Uri[]> picking;
    private Runnable afterPermission;
    private int waitingId;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        web.setBackgroundColor(0xff0a2c30);
        web.setOverScrollMode(WebView.OVER_SCROLL_NEVER);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true); // assets, and the file chosen in the picker
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setTextZoom(100);
        web.addJavascriptInterface(new Bridge(), "Native");
        web.setWebViewClient(new WebViewClient() {
            // Added in Android 7, so no @Override when building against the Android 6 platform. Never leave the app.
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return true; }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (picking != null) picking.onReceiveValue(null);
                picking = cb;
                String[] types = p.getAcceptTypes();
                Intent i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE);
                i.setType(types.length > 0 && types[0].startsWith("image/") ? "image/*" : "*/*");
                try {
                    startActivityForResult(i, PICK);
                } catch (ActivityNotFoundException e) {
                    picking = null;
                    return false;
                }
                return true;
            }
        });
        setContentView(web);
        web.loadUrl("file:///android_asset/index.html");
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code == PICK && picking != null) {
            picking.onReceiveValue(result == RESULT_OK && data != null && data.getData() != null ? new Uri[] {data.getData()} : null);
            picking = null;
        }
    }

    @Override public void onBackPressed() {
        web.evaluateJavascript("window.onBack?onBack():false", new ValueCallback<String>() {
            @Override public void onReceiveValue(String handled) {
                if (!"true".equals(handled)) moveTaskToBack(true);
            }
        });
    }

    @Override public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        web.evaluateJavascript("window.onNight&&onNight(" + dark(c) + ")", null);
    }

    private static boolean dark(Configuration c) {
        return (c.uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
    }

    @Override protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        if (code != STORAGE || afterPermission == null) return;
        Runnable job = afterPermission;
        afterPermission = null;
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) new Thread(job).start();
        else done(waitingId, false, "Allow storage so the receipt can be saved");
    }

    private void done(final int id, final boolean ok, final String message) {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                web.evaluateJavascript("nativeDone(" + id + "," + ok + "," + JSONObject.quote(message) + ")", null);
            }
        });
    }

    private static String where(String mime) {
        return mime.startsWith("image/") ? Environment.DIRECTORY_PICTURES : Environment.DIRECTORY_DOWNLOADS;
    }

    private void write(int id, String name, String mime, byte[] bytes) {
        String base = where(mime);
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                Uri into = mime.startsWith("image/") ? MediaStore.Images.Media.EXTERNAL_CONTENT_URI : Uri.parse("content://media/external/downloads");
                ContentValues v = new ContentValues();
                v.put("_display_name", name);
                v.put("mime_type", mime);
                v.put("relative_path", base + "/" + FOLDER);
                v.put("is_pending", 1);
                Uri item = getContentResolver().insert(into, v);
                if (item == null) throw new IOException("No storage");
                try {
                    OutputStream out = getContentResolver().openOutputStream(item);
                    if (out == null) throw new IOException("No storage");
                    try { out.write(bytes); } finally { out.close(); }
                    ContentValues ready = new ContentValues();
                    ready.put("is_pending", 0);
                    getContentResolver().update(item, ready, null, null);
                } catch (IOException e) {
                    getContentResolver().delete(item, null, null);
                    throw e;
                }
            } else {
                File dir = new File(Environment.getExternalStoragePublicDirectory(base), FOLDER);
                if (!dir.isDirectory() && !dir.mkdirs()) throw new IOException("No folder");
                int dot = name.lastIndexOf('.');
                File f = new File(dir, name);
                for (int n = 1; f.exists(); n++) f = new File(dir, name.substring(0, dot) + " (" + n + ")" + name.substring(dot));
                put(f, bytes);
                MediaScannerConnection.scanFile(this, new String[] {f.getPath()}, new String[] {mime}, null);
            }
            done(id, true, "Saved in " + (base.equals(Environment.DIRECTORY_PICTURES) ? "Pictures" : "Downloads") + ", " + FOLDER);
        } catch (Exception e) {
            done(id, false, "Could not save. Check the space left on this phone.");
        }
    }

    private static void put(File f, byte[] bytes) throws IOException {
        FileOutputStream out = new FileOutputStream(f);
        try { out.write(bytes); } finally { out.close(); }
    }

    /** Called from app.js. These run on a background thread. */
    private class Bridge {
        @JavascriptInterface public boolean night() { return dark(getResources().getConfiguration()); }

        /** Matches the phone's own bars to light or dark mode. */
        @JavascriptInterface public void bars(final boolean day) {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    getWindow().setStatusBarColor(day ? 0xffbfe3e6 : 0xff0a2c30);
                    getWindow().setNavigationBarColor(day ? 0xffe9d9bd : 0xff0a1f1d);
                    web.setBackgroundColor(day ? 0xffbfe3e6 : 0xff0a2c30);
                    // 0x10: dark icons on the navigation bar, Android 8 and newer
                    getWindow().getDecorView().setSystemUiVisibility(day ? View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | 0x10 : 0);
                }
            });
        }

        private AtomicFile records() { return new AtomicFile(new File(getFilesDir(), "makao.json")); }

        @JavascriptInterface public synchronized String load() {
            try {
                return new String(records().readFully(), "UTF-8");
            } catch (IOException e) {
                return "";
            }
        }

        @JavascriptInterface public synchronized boolean store(String json) {
            AtomicFile f = records();
            FileOutputStream out = null;
            try {
                out = f.startWrite();
                out.write(json.getBytes("UTF-8"));
                f.finishWrite(out);
                return true;
            } catch (IOException e) {
                if (out != null) f.failWrite(out);
                return false;
            }
        }

        @JavascriptInterface public void saveFile(final int id, final String name, final String mime, String base64) {
            final byte[] bytes = Base64.decode(base64, Base64.DEFAULT);
            Runnable job = new Runnable() {
                @Override public void run() { write(id, new File(name).getName(), mime, bytes); }
            };
            if (Build.VERSION.SDK_INT < 29 && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
                afterPermission = job;
                waitingId = id;
                requestPermissions(new String[] {Manifest.permission.WRITE_EXTERNAL_STORAGE}, STORAGE);
            } else {
                job.run();
            }
        }

        @JavascriptInterface public void share(final int id, String name, final String mime, String base64, final String app) {
            try {
                File dir = new File(getCacheDir(), "shared");
                dir.mkdirs();
                File[] old = dir.listFiles();
                if (old != null) for (File o : old) if (System.currentTimeMillis() - o.lastModified() > 86400000L) o.delete();
                File f = new File(dir, new File(name).getName());
                put(f, Base64.decode(base64, Base64.DEFAULT));
                Uri uri = new Uri.Builder().scheme("content").authority("ke.makao.receipts.share").appendPath(f.getName()).build();
                final Intent send = new Intent(Intent.ACTION_SEND).setType(mime).putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                send.setClipData(ClipData.newRawUri("", uri));
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        String[] tries = app.isEmpty() ? new String[0] : new String[] {app, app + ".w4b"}; // WhatsApp, then WhatsApp Business
                        for (String t : tries) {
                            try {
                                startActivity(new Intent(send).setPackage(t));
                                done(id, true, "Opening WhatsApp");
                                return;
                            } catch (ActivityNotFoundException e) { /* not installed, try the next */ }
                        }
                        startActivity(Intent.createChooser(send, "Send receipt").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
                        done(id, true, "Choose where to send it");
                    }
                });
            } catch (IOException e) {
                done(id, false, "Could not prepare the receipt. Check the space left on this phone.");
            }
        }

        @JavascriptInterface public void print(final int id, final String name, String mime, String base64) {
            final byte[] bytes = Base64.decode(base64, Base64.DEFAULT);
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    try {
                        PrintManager pm = (PrintManager) getSystemService(Context.PRINT_SERVICE);
                        pm.print(name, new Pages(name, bytes), new PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4).build());
                        done(id, true, "Choose a printer");
                    } catch (RuntimeException e) {
                        done(id, false, "This phone has no printing service. Save the PDF instead.");
                    }
                }
            });
        }
    }

    /** Gives the finished PDF to Android's print screen. */
    private static class Pages extends PrintDocumentAdapter {
        private final String name;
        private final byte[] pdf;

        Pages(String name, byte[] pdf) { this.name = name; this.pdf = pdf; }

        @Override public void onLayout(PrintAttributes was, PrintAttributes now, CancellationSignal stop, LayoutResultCallback cb, Bundle extras) {
            if (stop.isCanceled()) { cb.onLayoutCancelled(); return; }
            cb.onLayoutFinished(new PrintDocumentInfo.Builder(name).setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT).setPageCount(1).build(), !now.equals(was));
        }

        @Override public void onWrite(PageRange[] pages, ParcelFileDescriptor to, CancellationSignal stop, WriteResultCallback cb) {
            FileOutputStream out = new FileOutputStream(to.getFileDescriptor());
            try {
                out.write(pdf);
                cb.onWriteFinished(new PageRange[] {PageRange.ALL_PAGES});
            } catch (IOException e) {
                cb.onWriteFailed("Could not read the receipt");
            } finally {
                try { out.close(); } catch (IOException e) { /* the printer already has its copy */ }
            }
        }
    }
}
