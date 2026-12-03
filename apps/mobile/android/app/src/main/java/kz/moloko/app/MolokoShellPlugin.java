package kz.moloko.app;

import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.view.Window;
import android.webkit.WebView;
import androidx.activity.OnBackPressedCallback;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsControllerCompat;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import com.getcapacitor.JSObject;
import com.getcapacitor.Logger;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.util.Collections;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * The app's only native part: the saved server address, which pages stay in the window
 * ({@link ShellRules}), the Android back button, shares from other apps, and the one message
 * channel {@code molokoShell} that the server's page may use (theme, open the address screen).
 */
@CapacitorPlugin(name = "MolokoShell")
public class MolokoShellPlugin extends Plugin {

    private static final String PREFS = "moloko_shell";
    private static final String KEY_SERVER = "server";
    private static final String CHANNEL = "molokoShell";
    private static final int LIGHT_BACKGROUND = Color.rgb(0xfa, 0xf9, 0xf7);
    private static final int DARK_BACKGROUND = Color.rgb(0x14, 0x14, 0x14);

    private volatile String server;
    /** A share or link that came with the launch; the first page goes there instead of home. */
    private String pendingStart;
    private boolean channelAdded;

    @Override
    public void load() {
        server = prefs().getString(KEY_SERVER, null);
        addChannel();
        pendingStart = startFor(getActivity().getIntent());
        getActivity()
            .getOnBackPressedDispatcher()
            .addCallback(
                getActivity(),
                new OnBackPressedCallback(true) {
                    @Override
                    public void handleOnBackPressed() {
                        WebView webView = getBridge().getWebView();
                        if (webView.canGoBack()) {
                            webView.goBack();
                        } else {
                            getActivity().moveTaskToBack(true);
                        }
                    }
                }
            );
    }

    @PluginMethod
    public void getServer(PluginCall call) {
        JSObject ret = new JSObject();
        ret.put("server", server);
        ret.put("suggested", ShellRules.DEFAULT_SERVER);
        ret.put("start", pendingStart != null ? pendingStart : server);
        pendingStart = null;
        call.resolve(ret);
    }

    @PluginMethod
    public void saveServer(PluginCall call) {
        String origin;
        try {
            origin = ShellRules.normalizeServer(call.getString("url"));
        } catch (IllegalArgumentException e) {
            call.reject(e.getMessage());
            return;
        }
        prefs().edit().putString(KEY_SERVER, origin).apply();
        server = origin;
        getActivity().runOnUiThread(this::addChannel);
        JSObject ret = new JSObject();
        ret.put("server", origin);
        ret.put("start", origin);
        call.resolve(ret);
    }

    @Override
    public Boolean shouldOverrideLoad(Uri url) {
        switch (ShellRules.decide(url.toString(), server, getBridge().getLocalUrl())) {
            case STAY:
                return false;
            case BROWSER:
                try {
                    getActivity().startActivity(new Intent(Intent.ACTION_VIEW, url).addCategory(Intent.CATEGORY_BROWSABLE));
                } catch (ActivityNotFoundException e) {
                    Logger.warn("No app opens " + url.getScheme());
                }
                return true;
            default:
                return true;
        }
    }

    @Override
    protected void handleOnNewIntent(Intent intent) {
        super.handleOnNewIntent(intent);
        String start = startFor(intent);
        if (start != null) {
            getBridge().getWebView().loadUrl(start);
        }
    }

    /** Where a share or a moloko:// link should open, or null to stay where the app is. */
    private String startFor(Intent intent) {
        if (intent == null) {
            return null;
        }
        if (Intent.ACTION_SEND.equals(intent.getAction())) {
            if (server == null) {
                return null; // the address screen comes first; the share is lost
            }
            return ShellRules.shareUrl(server, intent.getStringExtra(Intent.EXTRA_SUBJECT), intent.getStringExtra(Intent.EXTRA_TEXT));
        }
        if (Intent.ACTION_VIEW.equals(intent.getAction()) && intent.getData() != null) {
            ShellRules.DeepLink link = ShellRules.deepLink(intent.getData().toString());
            if (link == null) {
                return null;
            }
            if (link.kind == ShellRules.LinkKind.SETUP || server == null) {
                return setupUrl();
            }
            if (link.kind == ShellRules.LinkKind.SHARE) {
                return ShellRules.shareUrl(server, link.title, link.text);
            }
        }
        return null;
    }

    private String setupUrl() {
        return getBridge().getLocalUrl() + "/index.html?setup=1";
    }

    /** The server's page (main frame, the saved origin only) may post {"type": "theme" | "setup"}. */
    private void addChannel() {
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            return;
        }
        WebView webView = getBridge().getWebView();
        if (channelAdded) {
            WebViewCompat.removeWebMessageListener(webView, CHANNEL);
            channelAdded = false;
        }
        if (server == null) {
            return;
        }
        final String origin = server;
        try {
            WebViewCompat.addWebMessageListener(
                webView,
                CHANNEL,
                Collections.singleton(origin),
                (view, message, sourceOrigin, isMainFrame, replyProxy) -> {
                    if (isMainFrame && origin.equals(ShellRules.originOf(sourceOrigin.toString()))) {
                        onMessage(message.getData());
                    }
                }
            );
            channelAdded = true;
        } catch (IllegalArgumentException e) {
            Logger.warn("molokoShell channel not added: " + e.getMessage());
        }
    }

    private void onMessage(String data) {
        JSONObject message;
        try {
            message = new JSONObject(data == null ? "" : data);
        } catch (JSONException e) {
            return;
        }
        String type = message.optString("type");
        if ("theme".equals(type)) {
            boolean dark = message.optBoolean("dark", false);
            getActivity().runOnUiThread(() -> applyTheme(dark));
        } else if ("setup".equals(type)) {
            getActivity().runOnUiThread(() -> getBridge().getWebView().loadUrl(setupUrl()));
        }
    }

    private void applyTheme(boolean dark) {
        Window window = getActivity().getWindow();
        WindowInsetsControllerCompat bars = WindowCompat.getInsetsController(window, window.getDecorView());
        bars.setAppearanceLightStatusBars(!dark);
        bars.setAppearanceLightNavigationBars(!dark);
        getBridge().getWebView().setBackgroundColor(dark ? DARK_BACKGROUND : LIGHT_BACKGROUND);
    }

    private SharedPreferences prefs() {
        return getContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }
}
