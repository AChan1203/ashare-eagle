package com.achan.ashareeagle;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageInfo;
import android.content.res.AssetManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.ConsoleMessage;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

/**
 * 鹰眼A股看盘 安卓壳：
 * 1. 把 assets/web 前端复制到私有目录（随 APK 更新时间刷新）
 * 2. 在后台线程用 Chaquopy 启动与桌面版相同的 Python 本地服务（仅监听 127.0.0.1）
 * 3. WebView 加载本地页面；返回键交给前端的 window.eagleBack() 逐层关闭弹窗
 */
public class MainActivity extends Activity {
    private static final String TAG = "AShareEagle";
    private static int sPort = 0;

    private WebView web;
    private View loading;
    private TextView loadingText;
    private final Handler ui = new Handler(Looper.getMainLooper());

    @SuppressLint({"SetJavaScriptEnabled", "SourceLockedOrientationActivity"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // 手机锁竖屏；平板（最小宽度 ≥600dp）横竖屏随系统自由旋转
        boolean tablet = getResources().getBoolean(R.bool.is_tablet);
        setRequestedOrientation(tablet ? ActivityInfo.SCREEN_ORIENTATION_FULL_USER
                : ActivityInfo.SCREEN_ORIENTATION_USER_PORTRAIT);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#0A0F1D"));

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0A0F1D"));
        web.setVisibility(View.INVISIBLE);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setGeolocationEnabled(false);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setTextZoom(100);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest req) {
                Uri u = req.getUrl();
                if ("127.0.0.1".equals(u.getHost())) return false;
                // 外部链接交给系统浏览器，不在应用内打开
                try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignored) { }
                return true;
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                if (url.startsWith("http://127.0.0.1")) {
                    web.setVisibility(View.VISIBLE);
                    loading.setVisibility(View.GONE);
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage m) {
                Log.d(TAG, "js: " + m.message() + " @" + m.sourceId() + ":" + m.lineNumber());
                return true;
            }
        });
        root.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        loading = buildLoading();
        root.addView(loading, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // 状态栏 / 导航栏 / 刘海区域留白，避免内容被遮挡
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            int l = insets.getSystemWindowInsetLeft(), t = insets.getSystemWindowInsetTop();
            int r = insets.getSystemWindowInsetRight(), b = insets.getSystemWindowInsetBottom();
            if (insets.getDisplayCutout() != null) {
                l = Math.max(l, insets.getDisplayCutout().getSafeInsetLeft());
                r = Math.max(r, insets.getDisplayCutout().getSafeInsetRight());
                t = Math.max(t, insets.getDisplayCutout().getSafeInsetTop());
            }
            v.setPadding(l, t, r, b);
            return WindowInsets.CONSUMED;
        });
        setContentView(root);

        if (sPort > 0) {
            loadPage();
        } else {
            new Thread(this::startBackend, "eagle-boot").start();
        }
    }

    private View buildLoading() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setBackgroundColor(Color.parseColor("#0A0F1D"));
        int pad = dp(32);
        box.setPadding(pad, pad, pad, pad);

        ProgressBar pb = new ProgressBar(this);
        box.addView(pb, new LinearLayout.LayoutParams(dp(44), dp(44)));

        TextView title = new TextView(this);
        title.setText(R.string.app_name);
        title.setTextColor(Color.parseColor("#F5B041"));
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22);
        title.setGravity(Gravity.CENTER);
        title.setPadding(0, dp(18), 0, dp(6));
        box.addView(title);

        loadingText = new TextView(this);
        loadingText.setText(R.string.loading);
        loadingText.setTextColor(Color.parseColor("#9AA7C2"));
        loadingText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        loadingText.setGravity(Gravity.CENTER);
        box.addView(loadingText);

        TextView sub = new TextView(this);
        sub.setText(R.string.loading_sub);
        sub.setTextColor(Color.parseColor("#66749A"));
        sub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        sub.setGravity(Gravity.CENTER);
        sub.setPadding(0, dp(8), 0, 0);
        box.addView(sub);
        return box;
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private void startBackend() {
        try {
            File webDir = new File(getFilesDir(), "web");
            syncWebAssets(webDir);
            File dataDir = new File(getFilesDir(), "data");
            //noinspection ResultOfMethodCallIgnored
            dataDir.mkdirs();
            if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
            PyObject mod = Python.getInstance().getModule("android_main");
            int port = mod.callAttr("start", dataDir.getAbsolutePath(), webDir.getAbsolutePath()).toInt();
            sPort = port;
            ui.post(this::loadPage);
        } catch (Throwable e) {
            Log.e(TAG, "backend start failed", e);
            final String msg = getString(R.string.start_failed) + "：" + e.getClass().getSimpleName() + " " + e.getMessage();
            ui.post(() -> loadingText.setText(msg));
        }
    }

    private void loadPage() {
        if (web != null) web.loadUrl("http://127.0.0.1:" + sPort + "/");
    }

    /** 前端资源仅在 APK 安装/更新后重新复制 */
    private void syncWebAssets(File dst) throws Exception {
        PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
        String stamp = pi.versionName + "/" + pi.lastUpdateTime;
        File mark = new File(dst, ".stamp");
        if (mark.exists() && stamp.equals(readSmall(mark))) return;
        deleteTree(dst);
        copyAssetDir(getAssets(), "web", dst);
        try (OutputStream o = new FileOutputStream(mark)) { o.write(stamp.getBytes("UTF-8")); }
    }

    private static String readSmall(File f) {
        try (InputStream in = new java.io.FileInputStream(f)) {
            byte[] b = new byte[256];
            int n = in.read(b);
            return n > 0 ? new String(b, 0, n, "UTF-8") : "";
        } catch (Exception e) { return ""; }
    }

    private static void deleteTree(File f) {
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) deleteTree(k);
        //noinspection ResultOfMethodCallIgnored
        f.delete();
    }

    private static void copyAssetDir(AssetManager am, String path, File dst) throws Exception {
        String[] list = am.list(path);
        if (list == null || list.length == 0) {
            //noinspection ResultOfMethodCallIgnored
            dst.getParentFile().mkdirs();
            try (InputStream in = am.open(path); OutputStream out = new FileOutputStream(dst)) {
                byte[] buf = new byte[64 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }
            return;
        }
        //noinspection ResultOfMethodCallIgnored
        dst.mkdirs();
        for (String name : list) copyAssetDir(am, path + "/" + name, new File(dst, name));
    }

    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() {
        if (web == null || web.getVisibility() != View.VISIBLE) { super.onBackPressed(); return; }
        web.evaluateJavascript("(window.eagleBack&&window.eagleBack())?'1':'0'", v -> {
            if (v == null || !v.contains("1")) moveTaskToBack(true);
        });
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) { web.onResume(); web.resumeTimers(); }
    }

    @Override
    protected void onPause() {
        if (web != null) { web.onPause(); web.pauseTimers(); }
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            ((ViewGroup) web.getParent()).removeView(web);
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
