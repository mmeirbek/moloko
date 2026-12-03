package kz.moloko.app;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertThrows;

import kz.moloko.app.ShellRules.LinkKind;
import kz.moloko.app.ShellRules.Nav;
import org.junit.Test;

/** Same cases as ios/tests/ShellRulesTests.swift. */
public class ShellRulesTest {

    private static final String SERVER = "https://moloko.ts.net";
    private static final String LOCAL = "https://localhost";

    private static Nav at(String url) {
        return ShellRules.decide(url, SERVER, LOCAL);
    }

    @Test
    public void normalizesTheServerAddress() {
        assertEquals("https://moloko.ts.net", ShellRules.normalizeServer("  moloko.ts.net "));
        assertEquals("https://moloko.ts.net", ShellRules.normalizeServer("HTTPS://Moloko.TS.net/chat?x=1#y"));
        assertEquals("https://moloko.ts.net", ShellRules.normalizeServer("https://moloko.ts.net:443/"));
        assertEquals("http://192.168.1.5:3000", ShellRules.normalizeServer("http://192.168.1.5:3000/login"));
        assertEquals("https://moloko.ts.net", ShellRules.normalizeServer("https://me:secret@moloko.ts.net"));
        assertEquals(ShellRules.DEFAULT_SERVER, ShellRules.normalizeServer(ShellRules.DEFAULT_SERVER));
    }

    @Test
    public void rejectsWhatIsNotAServer() {
        assertThrows(IllegalArgumentException.class, () -> ShellRules.normalizeServer(""));
        assertThrows(IllegalArgumentException.class, () -> ShellRules.normalizeServer("   "));
        assertThrows(IllegalArgumentException.class, () -> ShellRules.normalizeServer(null));
        assertThrows(IllegalArgumentException.class, () -> ShellRules.normalizeServer("ftp://moloko.ts.net"));
        assertThrows(IllegalArgumentException.class, () -> ShellRules.normalizeServer("javascript://x"));
        assertThrows(IllegalArgumentException.class, () -> ShellRules.normalizeServer("https://"));
        assertThrows(IllegalArgumentException.class, () -> ShellRules.normalizeServer("moloko ts net"));
    }

    @Test
    public void pagesOfTheServerAndTheAppStay() {
        assertEquals(Nav.STAY, at("https://moloko.ts.net/"));
        assertEquals(Nav.STAY, at("https://moloko.ts.net/chat/42?x=1#end"));
        assertEquals(Nav.STAY, at("https://MOLOKO.ts.net:443/login"));
        assertEquals(Nav.STAY, at("https://localhost/index.html?setup=1"));
        assertEquals(Nav.STAY, at("https://localhost/offline.html"));
    }

    @Test
    public void otherSitesGoToTheSystem() {
        assertEquals(Nav.BROWSER, at("http://moloko.ts.net/"));
        assertEquals(Nav.BROWSER, at("https://moloko.ts.net:8443/"));
        assertEquals(Nav.BROWSER, at("https://moloko.ts.net.evil.example/"));
        assertEquals(Nav.BROWSER, at("https://github.com/mmeirbek/moloko"));
        assertEquals(Nav.BROWSER, at("http://localhost/"));
        assertEquals(Nav.BROWSER, at("mailto:me@example.com"));
        assertEquals(Nav.BROWSER, at("tel:+77010000000"));
    }

    @Test
    public void otherSchemesAreDropped() {
        assertEquals(Nav.BLOCK, at("file:///etc/passwd"));
        assertEquals(Nav.BLOCK, at("javascript:alert(1)"));
        assertEquals(Nav.BLOCK, at("data:text/html,hi"));
        assertEquals(Nav.BLOCK, at("intent://scan#Intent;end"));
        assertEquals(Nav.BLOCK, at("about:blank"));
        assertEquals(Nav.BLOCK, at("not a url"));
        assertEquals(Nav.BLOCK, at(null));
    }

    @Test
    public void withoutAServerOnlyTheAppPagesStay() {
        assertEquals(Nav.BROWSER, ShellRules.decide("https://moloko.ts.net/", null, LOCAL));
        assertEquals(Nav.STAY, ShellRules.decide("https://localhost/", null, LOCAL));
    }

    @Test
    public void sharedTextOpensANewChat() {
        assertEquals("https://moloko.ts.net/chat/new?title=Hi%20there&text=a%20%26%20b%3D%D1%8F",
            ShellRules.shareUrl(SERVER, " Hi there ", "a & b=я"));
        assertEquals("https://moloko.ts.net/chat/new?text=https%3A%2F%2Fx.org%2F%3Fq%3D1",
            ShellRules.shareUrl(SERVER, "", "https://x.org/?q=1"));
        assertEquals("https://moloko.ts.net/chat/new", ShellRules.shareUrl(SERVER, null, "  "));
        String longText = new String(new char[ShellRules.SHARE_LIMIT + 50]).replace('\0', 'a');
        String url = ShellRules.shareUrl(SERVER, null, longText);
        assertEquals("https://moloko.ts.net/chat/new?text=".length() + ShellRules.SHARE_LIMIT, url.length());
    }

    @Test
    public void readsMolokoLinks() {
        ShellRules.DeepLink share = ShellRules.deepLink("moloko://share?title=T&text=a%20b%26c+d");
        assertEquals(LinkKind.SHARE, share.kind);
        assertEquals("T", share.title);
        assertEquals("a b&c+d", share.text);
        assertEquals(LinkKind.SETUP, ShellRules.deepLink("moloko://setup").kind);
        assertEquals(LinkKind.OPEN, ShellRules.deepLink("moloko://open").kind);
        assertEquals(LinkKind.OPEN, ShellRules.deepLink("MOLOKO://chat").kind);
        assertNull(ShellRules.deepLink("moloko://share").text);
        assertNull(ShellRules.deepLink("https://moloko.ts.net/"));
        assertNull(ShellRules.deepLink(null));
    }
}
