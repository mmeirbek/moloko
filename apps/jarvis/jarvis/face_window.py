"""The floating Jarvis window: GTK 3 + WebKit2GTK 4.1 from the system (run with /usr/bin/python3).
Hyprland floats it by its title ("Jarvis"); the systemd unit adds that window rule."""

import sys

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, Gtk, WebKit2  # noqa: E402

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8792/"
win = Gtk.Window(title="Jarvis")
win.set_default_size(440, 620)
win.set_keep_above(True)
win.set_type_hint(Gdk.WindowTypeHint.DIALOG)  # Hyprland floats dialogs
screen = win.get_screen()
visual = screen.get_rgba_visual()
if visual is not None:
    win.set_visual(visual)
    win.set_app_paintable(True)
view = WebKit2.WebView()
view.set_background_color(Gdk.RGBA(0, 0, 0, 0))
view.load_uri(url)
win.add(view)
win.connect("destroy", Gtk.main_quit)
win.show_all()
Gtk.main()
