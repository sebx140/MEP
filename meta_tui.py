import sys, urllib.error

from rich.table import Table
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import DataTable, Footer, Input, Static, TabbedContent, TabPane

import common as c
import settings
from sources import SOURCES, detect

VERSION = "0.2.0"
HIDE_COLUMNS = {"DISCNUMBER", "TRACK", "TITLE", "COPYRIGHT", "LINK", "COVER", "RECORDING_ID"}
# Long-text columns get a fixed width so they don't push the rest off screen.
# The full value is still copied with "c" and shown with Enter.
WIDE_COLUMNS = {"ARTIST": 28, "COMPOSER": 32, "PRODUCER": 32}


def copy_to_windows_clipboard(text):
    import ctypes
    from ctypes import wintypes
    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k32.GlobalAlloc.restype = wintypes.HGLOBAL
    k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalLock.restype = wintypes.LPVOID
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    u32.SetClipboardData.restype = wintypes.HANDLE
    data = text.encode("utf-16-le") + b"\x00\x00"
    handle = k32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
    ptr = k32.GlobalLock(handle)
    ctypes.memmove(ptr, data, len(data))
    k32.GlobalUnlock(handle)
    if not u32.OpenClipboard(None):
        raise OSError("clipboard is busy")
    try:
        u32.EmptyClipboard()
        if not u32.SetClipboardData(13, handle):  # CF_UNICODETEXT
            raise OSError("couldn't set clipboard data")
    finally:
        u32.CloseClipboard()


def grid(rows):
    g = Table.grid(padding=(0, 2))
    g.add_column(style="bold cyan", no_wrap=True)
    g.add_column(overflow="fold")
    for k, v in rows:
        g.add_row(k, Text("n/a", style="dim") if c.is_empty(v) else Text(str(v)))
    return g


class TracksTable(DataTable):
    BINDINGS = [
        Binding("c", "copy_cell", "Copy cell"),
        Binding("y", "copy_all", "Copy all"),
    ]

    def action_copy_cell(self):
        if self.row_count == 0:
            return
        value = self.get_cell_at(self.cursor_coordinate)
        self.app.copy_text("" if value in (None, "–") else str(value), "cell")

    def action_copy_all(self):
        self.app.action_copy_all()


class TokenScreen(ModalScreen[str]):
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, message, label):
        super().__init__()
        self.message, self.label = message, label

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(Text(self.message, style="bold red"))
            yield Static(Text(f"Paste the new {self.label}.\nEnter to save, Esc to cancel. The input is hidden."))
            yield Input(password=True, id="token")

    def on_mount(self):
        self.query_one("#dialog").border_title = "Token needed"
        self.query_one("#token").focus()

    @on(Input.Submitted)
    def submitted(self, event):
        self.dismiss(event.value.strip())

    def action_cancel(self):
        self.dismiss("")


class DetailScreen(ModalScreen[None]):
    BINDINGS = [Binding("escape,enter,q", "close", "Close")]

    def __init__(self, title, rows):
        super().__init__()
        self.title_text, self.rows = title, rows

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="detail"):
            yield Static(grid(self.rows))

    def on_mount(self):
        self.query_one("#detail").border_title = self.title_text
        self.query_one("#detail").border_subtitle = "Esc to close"

    def action_close(self):
        self.dismiss(None)


class SettingsScreen(ModalScreen[list]):
    """Lists every option from settings.OPTIONS. Enter/Space changes the highlighted one."""
    BINDINGS = [
        Binding("escape,q", "close", "Close"),
        Binding("space", "change", "Change"),
    ]

    def __init__(self):
        super().__init__()
        self.changed = []

    def compose(self) -> ComposeResult:
        with Vertical(id="settings"):
            yield DataTable(id="opts", cursor_type="row", show_header=False)
            yield Static(id="opt-help")

    def on_mount(self):
        box = self.query_one("#settings")
        box.border_title = "Settings"
        box.border_subtitle = "Enter / Space: change   Esc: close"
        table = self.query_one("#opts", DataTable)
        table.add_column("Setting", key="label")
        table.add_column("Value", key="value")
        for opt in settings.OPTIONS:
            table.add_row(opt["label"], self.value_text(opt), key=opt["key"])
        table.focus()
        self.show_help()

    @staticmethod
    def value_text(opt):
        value = settings.get(opt["key"])
        if opt["type"] == "bool":
            return Text("On", style="bold green") if value else Text("Off", style="dim")
        return Text(str(value), style="bold cyan")

    def current_option(self):
        table = self.query_one("#opts", DataTable)
        if table.row_count == 0:
            return None
        key = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        return next((o for o in settings.OPTIONS if o["key"] == key), None)

    def show_help(self):
        opt = self.current_option()
        self.query_one("#opt-help", Static).update(Text(opt["help"] if opt else "", style="dim"))

    @on(DataTable.RowHighlighted)
    def highlighted(self, event):
        self.show_help()

    @on(DataTable.RowSelected)
    def selected(self, event):
        self.action_change()

    def action_change(self):
        opt = self.current_option()
        if opt is None:
            return
        try:
            settings.save(opt["key"], settings.next_value(opt["key"]))
        except (ValueError, OSError) as e:
            self.app.notify(f"Couldn't save the setting: {e}", severity="error")
            return
        self.query_one("#opts", DataTable).update_cell(opt["key"], "value", self.value_text(opt))
        if opt["key"] not in self.changed:
            self.changed.append(opt["key"])

    def action_close(self):
        self.dismiss(self.changed)


class ServicePane(Vertical):
    def __init__(self, source):
        super().__init__()
        self.source = source
        self.data = None

    def compose(self) -> ComposeResult:
        yield Input(placeholder=f"Paste a {self.source.NAME} album link and press Enter", id="link")
        yield Static(Text.from_markup(
            f"\n[b]No album loaded.[/b]\nPaste a {self.source.NAME} album link above and press Enter.\n"
            "[dim]Tip: paste a link from another service and it jumps to the right tab.[/dim]"), id="empty")
        with VerticalScroll(id="album-box"):
            yield Static(id="album")
        yield TracksTable(id="tracks", cursor_type="cell", zebra_stripes=True)
        yield Static("Ready.", id="status")

    def on_mount(self):
        self.query_one("#link").border_title = f"{self.source.NAME} link"
        self.query_one("#album-box").border_title = "Album"
        self.query_one("#tracks").border_title = "Tracks"
        self.query_one("#album-box").display = False
        self.query_one("#tracks").display = False

    def set_status(self, message, kind="info"):
        style = {"info": "dim", "busy": "yellow", "ok": "green", "error": "bold red", "warn": "yellow"}[kind]
        self.query_one("#status", Static).update(Text(message, style=style))

    def lookup(self, url):
        self.set_status("Fetching...", "busy")
        self.run_lookup(url)

    @work(thread=True, exclusive=True)
    def run_lookup(self, url):
        app = self.app
        progress = lambda m: app.call_from_thread(self.set_status, m, "busy")
        try:
            data = self.source.get_data(url, progress=progress)
        except c.AuthError as e:
            app.call_from_thread(app.ask_token, self, url, str(e))
            return
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")[:200]
            app.call_from_thread(self.set_status, f"HTTP error {e.code}: {body}", "error")
            return
        except urllib.error.URLError as e:
            app.call_from_thread(self.set_status, f"Network error: {e.reason}", "error")
            return
        except Exception as e:
            app.call_from_thread(self.set_status, f"Error: {e}", "error")
            return
        app.call_from_thread(self.show_data, data)

    def show_data(self, data):
        self.data = data
        self.query_one("#empty").display = False
        box, table = self.query_one("#album-box"), self.query_one("#tracks", TracksTable)
        box.display = True
        table.display = True
        self.query_one("#album", Static).update(grid(data["album"]))

        labels = []
        for t in data["tracks"]:
            for k, _ in t["rows"]:
                if k not in HIDE_COLUMNS and k not in labels:
                    labels.append(k)
        multi_disc = any(isinstance(t["disc"], int) and t["disc"] > 1 for t in data["tracks"])
        table.clear(columns=True)
        table.add_column("#")
        table.add_column("TITLE")
        for lab in labels:
            table.add_column(lab, width=WIDE_COLUMNS.get(lab))
        for t in data["tracks"]:
            d = dict(t["rows"])
            num = f"{t['disc']}-{t['track']}" if multi_disc else str(t["track"])
            title = ("▶ " if t.get("mark") else "") + c.fmt(d.get("TITLE")).replace("(n/a)", "–")
            cells = [num, title] + ["–" if c.is_empty(d.get(lab)) else str(d.get(lab)) for lab in labels]
            table.add_row(*cells)
        table.focus()

        n = len(data["tracks"])
        msg = f"Loaded {n} track{'s' if n != 1 else ''} from {data['service']}.  Enter: track details"
        if data.get("notes"):
            self.set_status(f"{msg}  |  {data['notes'][0]}", "warn")
        else:
            self.set_status(msg, "ok")

    def on_data_table_cell_selected(self, event):
        if not self.data:
            return
        i = event.coordinate.row
        if 0 <= i < len(self.data["tracks"]):
            t = self.data["tracks"][i]
            title = dict(t["rows"]).get("TITLE") or f"Track {t['track']}"
            self.app.push_screen(DetailScreen(f"{t['disc']}-{t['track']}  {title}", t["rows"]))

    @on(Input.Submitted, "#link")
    def link_submitted(self, event):
        self.app.handle_link(self, event.value.strip())


class MetaApp(App):
    TITLE = "meta-streaming"
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    #title { height: 3; border: solid $primary; padding: 0 1; content-align: left middle; }
    TabbedContent { height: 1fr; }
    TabPane { padding: 0; }
    ServicePane { height: 1fr; }
    ServicePane Input { border: solid $primary; }
    #empty { height: 1fr; content-align: center middle; text-align: center; }
    #album-box { height: auto; max-height: 50%; border: solid $primary; padding: 0 1; }
    #tracks { height: 1fr; border: solid $primary; }
    #status { height: auto; min-height: 1; max-height: 3; padding: 0 1; }
    TokenScreen, DetailScreen, SettingsScreen { align: center middle; }
    #dialog { width: 72; height: auto; border: solid $error; background: $surface; padding: 1 2; }
    #settings { width: 80%; max-width: 100; height: auto; max-height: 90%; border: solid $primary; background: $surface; padding: 1 2; }
    #opts { height: auto; max-height: 20; }
    #opt-help { height: auto; margin-top: 1; }
    #detail { width: 90%; height: auto; max-height: 90%; border: solid $primary; background: $surface; padding: 1 2; }
    """
    BINDINGS = (
        [Binding(f"f{i + 1}", f"service({i})", s.NAME) for i, s in enumerate(SOURCES)]
        + [Binding("ctrl+s", "save", "Save .txt + .json"), Binding("ctrl+o", "settings", "Settings"),
           Binding("ctrl+q", "quit", "Quit")]
    )

    def compose(self) -> ComposeResult:
        yield Static("Paste an album link from any service and get its tags.", id="title")
        with TabbedContent(id="services"):
            for i, s in enumerate(SOURCES):
                with TabPane(s.NAME, id=f"svc{i}"):
                    yield ServicePane(s)
        yield Footer()

    def on_mount(self):
        self.query_one("#title").border_title = f"meta-streaming-{VERSION}"
        try:
            c.ensure_config()
        except ValueError as e:
            self.notify(str(e), severity="error", timeout=10)
        self.panes()[0].query_one("#link").focus()

    # ---- helpers ----
    def panes(self):
        return list(self.query(ServicePane))

    def active_index(self):
        return int(self.query_one(TabbedContent).active.removeprefix("svc"))

    def active_pane(self):
        return self.panes()[self.active_index()]

    def go_to(self, index):
        self.query_one(TabbedContent).active = f"svc{index}"
        self.call_after_refresh(lambda: self.panes()[index].query_one("#link").focus())

    # ---- actions ----
    def action_service(self, index: int):
        self.go_to(index)

    def handle_link(self, pane, url):
        if not url:
            return
        src = detect(url)
        target = pane
        if src is not None and src is not pane.source:
            idx = SOURCES.index(src)
            target = self.panes()[idx]
            target.query_one("#link").value = url
            pane.query_one("#link").value = ""
            self.go_to(idx)
        target.lookup(url)

    def action_settings(self):
        if isinstance(self.screen, SettingsScreen):
            return
        self.push_screen(SettingsScreen(), self.settings_closed)

    def settings_closed(self, changed):
        # `changed` = keys of the options changed in this session. Hook for future
        # options that need the interface to react right away (re-render, etc.).
        pass

    def ask_token(self, pane, url, message):
        def done(token):
            if token:
                pane.source.set_token(token)
                pane.lookup(url)
            else:
                pane.set_status("Cancelled.", "warn")
        self.push_screen(TokenScreen(message, pane.source.TOKEN_LABEL), done)

    def copy_text(self, text, what):
        try:
            if sys.platform == "win32":
                copy_to_windows_clipboard(text)
            else:
                self.copy_to_clipboard(text)
            self.notify(f"Copied {what}.")
        except Exception as e:
            try:
                self.copy_to_clipboard(text)
                self.notify(f"Copied {what} (terminal clipboard).")
            except Exception:
                self.notify(f"Couldn't copy: {e}", severity="error")

    def action_copy_all(self):
        pane = self.active_pane()
        if not pane.data:
            self.notify("Nothing to copy yet.", severity="warning")
            return
        self.copy_text("\n".join(c.render_lines(pane.data)), "full result")

    def action_save(self):
        pane = self.active_pane()
        if not pane.data:
            self.notify("Nothing to save yet.", severity="warning")
            return
        try:
            txt, _ = c.export(pane.data)
        except OSError as e:
            self.notify(f"Couldn't save: {e}", severity="error")
            return
        self.notify(f"Saved {txt.name} (+ .json) in the exports folder.")


if __name__ == "__main__":
    MetaApp().run()
