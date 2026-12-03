package kz.moloko.app;

import java.io.UnsupportedEncodingException;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.URLDecoder;
import java.net.URLEncoder;
import java.util.Locale;

/**
 * What the app window may show, and how addresses are read. Pure Java (no Android types) so the
 * JVM unit tests cover it; ios/App/App/ShellRules.swift is the same rule set for iPhone.
 */
public final class ShellRules {

    public static final String DEFAULT_SERVER = "https://manjaro-server.tailcccf0b.ts.net";

    /** The longest shared text passed on to the chat (the rest is cut). */
    static final int SHARE_LIMIT = 8000;

    public enum Nav {
        /** Load it in the app window. */
        STAY,
        /** Hand it to the system: browser, mail, phone. */
        BROWSER,
        /** Drop it (file:, javascript:, data:, unknown schemes). */
        BLOCK
    }

    public enum LinkKind {
        OPEN,
        SHARE,
        SETUP
    }

    /** A {@code moloko://…} link from another app or an iOS Shortcut. */
    public static final class DeepLink {

        public final LinkKind kind;
        public final String title;
        public final String text;

        DeepLink(LinkKind kind, String title, String text) {
            this.kind = kind;
            this.title = title;
            this.text = text;
        }
    }

    private ShellRules() {}

    /**
     * The server address the owner typed, as an origin ({@code https://host[:port]}). No scheme means
     * https; path, query and user info are dropped.
     *
     * @throws IllegalArgumentException with a message for the owner (Russian, like the setup page)
     */
    public static String normalizeServer(String input) {
        String value = input == null ? "" : input.trim();
        if (value.isEmpty()) {
            throw new IllegalArgumentException("Введите адрес сервера");
        }
        if (!value.contains("://")) {
            value = "https://" + value;
        }
        URI uri;
        try {
            uri = new URI(value);
        } catch (URISyntaxException e) {
            throw new IllegalArgumentException("Это не похоже на адрес");
        }
        String scheme = lower(uri.getScheme());
        if (!"https".equals(scheme) && !"http".equals(scheme)) {
            throw new IllegalArgumentException("Адрес должен начинаться с https:// или http://");
        }
        String origin = originOf(uri);
        if (origin == null) {
            throw new IllegalArgumentException("Это не похоже на адрес");
        }
        return origin;
    }

    /** The origin of a URL string, or null when it has none. */
    public static String originOf(String url) {
        try {
            return originOf(new URI(url));
        } catch (URISyntaxException | NullPointerException e) {
            return null;
        }
    }

    /** {@code scheme://host[:port]} with the default port left out, or null without a host. */
    static String originOf(URI uri) {
        String scheme = lower(uri.getScheme());
        String host = lower(uri.getHost());
        if (scheme == null || host == null || host.isEmpty()) {
            return null;
        }
        int port = uri.getPort();
        boolean defaultPort = port == -1 || ("https".equals(scheme) && port == 443) || ("http".equals(scheme) && port == 80);
        return scheme + "://" + host + (defaultPort ? "" : ":" + port);
    }

    /**
     * Where a main-frame navigation goes.
     *
     * @param server the saved origin, or null before the first run finished
     * @param localOrigin the origin of the app's bundled pages ({@code https://localhost})
     */
    public static Nav decide(String url, String server, String localOrigin) {
        URI uri;
        try {
            uri = new URI(url);
        } catch (URISyntaxException | NullPointerException e) {
            return Nav.BLOCK;
        }
        String scheme = lower(uri.getScheme());
        if (scheme == null) {
            return Nav.BLOCK;
        }
        String origin = originOf(uri);
        if (origin != null && origin.equals(localOrigin)) {
            return Nav.STAY;
        }
        switch (scheme) {
            case "http":
            case "https":
                return server != null && server.equals(origin) ? Nav.STAY : Nav.BROWSER;
            case "mailto":
            case "tel":
            case "sms":
                return Nav.BROWSER;
            default:
                return Nav.BLOCK;
        }
    }

    /** The new-chat page with shared text in the composer: {@code /chat/new?title=…&text=…}. */
    public static String shareUrl(String server, String title, String text) {
        StringBuilder url = new StringBuilder(server).append("/chat/new");
        String sep = "?";
        if (title != null && !title.trim().isEmpty()) {
            url.append(sep).append("title=").append(encode(cut(title.trim())));
            sep = "&";
        }
        if (text != null && !text.trim().isEmpty()) {
            url.append(sep).append("text=").append(encode(cut(text.trim())));
        }
        return url.toString();
    }

    /** Reads {@code moloko://share?text=…&title=…}, {@code moloko://setup}, other {@code moloko://} = open. */
    public static DeepLink deepLink(String url) {
        URI uri;
        try {
            uri = new URI(url);
        } catch (URISyntaxException | NullPointerException e) {
            return null;
        }
        if (!"moloko".equals(lower(uri.getScheme()))) {
            return null;
        }
        String host = lower(uri.getHost());
        if ("setup".equals(host)) {
            return new DeepLink(LinkKind.SETUP, null, null);
        }
        if ("share".equals(host)) {
            return new DeepLink(LinkKind.SHARE, param(uri, "title"), param(uri, "text"));
        }
        return new DeepLink(LinkKind.OPEN, null, null);
    }

    private static String param(URI uri, String name) {
        String query = uri.getRawQuery();
        if (query == null) {
            return null;
        }
        for (String pair : query.split("&")) {
            int eq = pair.indexOf('=');
            String key = eq < 0 ? pair : pair.substring(0, eq);
            if (key.equals(name)) {
                return eq < 0 ? "" : decode(pair.substring(eq + 1));
            }
        }
        return null;
    }

    private static String cut(String value) {
        return value.length() <= SHARE_LIMIT ? value : value.substring(0, SHARE_LIMIT);
    }

    private static String encode(String value) {
        try {
            return URLEncoder.encode(value, "UTF-8").replace("+", "%20");
        } catch (UnsupportedEncodingException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String decode(String value) {
        try {
            return URLDecoder.decode(value.replace("+", "%2B"), "UTF-8");
        } catch (UnsupportedEncodingException | IllegalArgumentException e) {
            return value;
        }
    }

    private static String lower(String value) {
        return value == null ? null : value.toLowerCase(Locale.ROOT);
    }
}
