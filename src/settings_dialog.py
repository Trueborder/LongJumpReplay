from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, ttk
import webbrowser
from collections.abc import Callable

from .config import AppConfig, DEFAULT_HOTKEYS, PERFORMANCE_PRESETS, apply_performance_preset, clamp_display_panel_sizes
from . import __version__
from .authorization import seconds_until_expiry
from .camera_devices import CameraDevice, enumerate_camera_devices
from .hotkeys import event_to_hotkey
from .i18n import Translator
from .language_catalog import LANGUAGE_OPTIONS, language_from_option, language_option
from .theme import ask_themed_yes_no, ask_themed_yes_no_cancel, bind_resize_only, configure_popup, show_themed_info, style_popup_menu


ACTION_LABELS = {
    "freeze_toggle": ("Freeze / return to live", "Zmrazit / návrat živě"),
    "select_latest_capture": ("Open latest capture", "Otevřít poslední záznam"),
    "hold_playback": ("Hold to play", "Podržením přehrát"),
    "return_live": ("Return to live", "Návrat živě"),
    "previous_frame": ("Previous frame", "Předchozí snímek"),
    "next_frame": ("Next frame", "Následující snímek"),
    "previous_attempt": ("Previous recording", "Předchozí záznam"),
    "next_attempt": ("Next recording", "Následující záznam"),
    "previous_athlete": ("Previous athlete", "Předchozí závodník"),
    "next_athlete": ("Next athlete", "Další závodník"),
    "decision_not_decided": ("Mark Not decided", "Označit Nerozhodnuto"),
    "decision_valid": ("Mark valid", "Označit platný"),
    "decision_foul": ("Mark foul", "Označit přešlap"),
    "decision_review": ("Mark for review", "Označit ke kontrole"),
    "mark_passed": ("Mark passed", "Označit vynecháno"),
    "add_marker": ("Add marker", "Přidat značku"),
    "save_frame": ("Save current frame", "Uložit aktuální snímek"),
    "export_attempt": ("Export recording", "Exportovat záznam"),
    "clear_all_recordings": ("Clear temporary recordings", "Vymazat dočasné záznamy"),
    "toggle_attempts": ("Show / hide recordings", "Zobrazit / skrýt záznamy"),
    "toggle_competition_board": ("Show / hide competition board", "Zobrazit / skrýt tabulku"),
    "toggle_timeline": ("Show / hide timeline", "Zobrazit / skrýt časovou osu"),
    "toggle_live_preview": ("Show / hide live preview", "Zobrazit / skrýt živý náhled"),
    "toggle_fullscreen": ("Toggle fullscreen", "Celá obrazovka"),
    "reset_view": ("Reset video zoom", "Obnovit zoom videa"),
    "toggle_guide": ("Show / hide board guide", "Zobrazit / skrýt čáru"),
    "toggle_comparison": ("Toggle three-frame comparison", "Přepnout porovnání snímků"),
    "start_competition_wizard": ("Start Competition Wizard", "Spustit průvodce soutěží"),
    "timer_toggle": ("", ""),  # Label is localized through src/i18n.py.
    "open_top_view": ("Open top-down projection", "Otevřít projekci shora"),
}

SHUTTLE_ACTIONS = [
    "freeze_toggle", "return_live", "select_latest_capture", "hold_playback", "decision_not_decided", "decision_valid", "decision_foul",
    "decision_review", "previous_athlete", "next_athlete", "mark_passed", "add_marker",
    "save_frame", "export_attempt", "none",
]

IMPACT_STYLES = {
    "none": "ImpactNone.TLabel",
    "low": "ImpactLow.TLabel",
    "medium": "ImpactMedium.TLabel",
    "high": "ImpactHigh.TLabel",
    "very_high": "ImpactVeryHigh.TLabel",
}


class SettingsDialog(tk.Toplevel):
    """Scrollable category settings with a fixed action footer."""

    CATEGORY_DEFS = [
        ("general", "General", "Obecné"),
        ("camera_recording", "Camera / recording", "Kamera a záznam"),
        ("competition", "Competition", "Soutěž"),
        ("judging", "Judging", "Rozhodování"),
        ("board_assist", "Take-off", "Odraz"),
        ("workspace_controls", "Controls", "Ovládání"),
        ("licence", "Licence", "Licence"),
        ("advanced", "Advanced", "Pokročilé"),
    ]
    SIMPLE_PAGES = {"general", "camera_recording", "competition", "judging", "board_assist", "licence"}

    def __init__(
        self,
        parent: tk.Misc,
        config: AppConfig,
        on_apply: Callable[[AppConfig], None],
        on_camera_diagnostic: Callable[[tk.Misc], None] | None = None,
        on_show_onboarding: Callable[[], None] | None = None,
        on_check_updates: Callable[[tk.Misc], None] | None = None,
    ) -> None:
        super().__init__(parent)
        configure_popup(self, parent)
        self.working = deepcopy(config)
        clamp_display_panel_sizes(self.working.display)
        self.on_apply = on_apply
        self.on_camera_diagnostic = on_camera_diagnostic
        self.on_show_onboarding = on_show_onboarding
        self.on_check_updates = on_check_updates
        self.lang = self.working.general.language
        self.tr = Translator(self.lang)
        self.title(self.tr("settings.title"))
        self.geometry("900x650")
        self.minsize(720, 460)
        self.transient(parent)
        self.grab_set()
        self._vars: dict[str, tk.Variable] = {}
        self._pages: dict[str, ttk.Frame] = {}
        self._page_inners: dict[str, ttk.Frame] = {}
        self._page_canvases: dict[str, tk.Canvas] = {}
        self._tracked_vars: set[str] = set()
        self._current_page = ""
        self._dirty = False
        self._initialising = True
        self.hotkey_tree: ttk.Treeview | None = None
        self.roster_tree: ttk.Treeview | None = None
        self.shuttle_vars: dict[int, tk.StringVar] = {}
        self._setting_rows: list[tuple[ttk.Frame, tk.Widget, ttk.Label | None]] = []
        self._search_entries: list[dict[str, object]] = []
        self._search_result_rows: list[dict[str, object]] = []
        self._building_page = "general"
        self._camera_poll_job: str | None = None
        self._camera_scan_started = False
        self._search_build_job: str | None = None
        self._roster_refresh_job: str | None = None
        self._build()
        self._show_page("general")
        if "show_tooltips" in self._vars:
            self._vars["show_tooltips"].trace_add("write", lambda *_args: self._update_description_visibility())
            self._update_description_visibility()
        self._initialising = False
        self.protocol("WM_DELETE_WINDOW", self._cancel)

    def destroy(self) -> None:
        # Tcl variable callbacks can retain a closed dialog until the app exits.
        for job in (self._camera_poll_job, self._search_build_job, self._roster_refresh_job):
            if job is not None:
                self.after_cancel(job)
        variables = list(getattr(self, "_vars", {}).values())
        if hasattr(self, "search_var"):
            variables.append(self.search_var)
        for variable in variables:
            for modes, token in variable.trace_info():
                variable.trace_remove(modes, token)
        super().destroy()

    def _txt(self, en: str, cs: str) -> str:
        return cs if self.lang == "cs" else en

    def _ensure_page_built(self, key: str) -> None:
        builders = self._page_builders.pop(key, None)
        if builders is None:
            return
        row_start = len(self._setting_rows)
        for builder in builders:
            self._build_on_page(key, builder)
        self._finish_page_build(key, row_start)

    def _finish_page_build(self, key: str, row_start: int) -> None:
        self._bind_scroll_descendants(self._page_inners[key], self._page_canvases[key])
        self._update_description_visibility(self._setting_rows[row_start:])
        self._attach_dirty_traces()

    def _action_label(self, action: str) -> str:
        if action == "timer_toggle":
            return self.tr("settings.athlete_timer_hotkey")
        values = ACTION_LABELS.get(action, (action, action))
        return values[1] if self.lang == "cs" else values[0]

    def _build(self) -> None:
        shell = ttk.Frame(self, padding=8)
        shell.grid(row=0, column=0, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        shell.rowconfigure(1, weight=1)
        shell.columnconfigure(0, weight=1)

        options = ttk.Frame(shell)
        options.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(options, text=self._txt("Find setting", "Najít nastavení")).pack(side="left", padx=(0, 5))
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(options, textvariable=self.search_var, width=24)
        self.search_entry.pack(side="left")
        self.search_entry.bind("<Down>", lambda _event: self._move_search_selection(1))
        self.search_entry.bind("<Up>", lambda _event: self._move_search_selection(-1))
        self.search_entry.bind("<Return>", self._open_selected_search_result)
        self.search_entry.bind("<Escape>", self._clear_search)
        self.settings_view_var = tk.StringVar(value=self.working.general.settings_view)
        ttk.Checkbutton(
            options, text=self._txt("Show advanced tabs", "Zobrazit pokročilé záložky"),
            variable=self.settings_view_var, onvalue="advanced", offvalue="simple",
            command=lambda: self._set_settings_view(self.settings_view_var.get()),
        ).pack(side="right")

        self.page_host = ttk.Frame(shell)
        self.page_host.grid(row=1, column=0, sticky="nsew")
        self.notebook = ttk.Notebook(self.page_host)
        self.notebook.enable_traversal()
        for key, en, cs in self.CATEGORY_DEFS:
            wrapper, inner, canvas = self._new_scroll_page()
            self._pages[key] = wrapper
            self._page_inners[key] = inner
            self._page_canvases[key] = canvas
            self.notebook.add(wrapper, text=self._txt(en, cs))
        self.notebook.bind("<<NotebookTabChanged>>", self._tab_changed)
        self._apply_settings_view_navigation()

        self.search_results = ttk.Frame(self.page_host)
        self.search_results_summary = ttk.Label(self.search_results, text="")
        self.search_results_summary.pack(anchor="w", pady=(0, 4))
        self.search_results_tree = ttk.Treeview(
            self.search_results,
            columns=("setting", "page"),
            show="headings",
            selectmode="browse",
        )
        self.search_results_tree.heading("setting", text=self._txt("Setting", "Nastavení"))
        self.search_results_tree.heading("page", text=self._txt("Page", "Stránka"))
        self.search_results_tree.column("setting", width=520, stretch=True)
        self.search_results_tree.column("page", width=220, stretch=False)
        search_scrollbar = ttk.Scrollbar(self.search_results, orient="vertical", command=self.search_results_tree.yview)
        self.search_results_tree.configure(yscrollcommand=search_scrollbar.set)
        search_scrollbar.pack(side="right", fill="y")
        self.search_results_tree.pack(side="left", fill="both", expand=True)
        self.search_results_tree.bind("<Double-1>", self._open_selected_search_result)
        self.search_results_tree.bind("<Return>", self._open_selected_search_result)
        self.search_results_tree.bind("<Escape>", self._clear_search)

        self.search_var.trace_add("write", lambda *_: self._filter_navigation())
        self._page_builders = {
            "general": (self._build_general, self._build_appearance),
            "camera_recording": (self._build_camera, self._build_replay),
            "competition": (self._build_competition, self._build_rounds, self._build_timer, self._build_final),
            "judging": (self._build_decisions, self._build_evidence),
            "board_assist": (self._build_assist, self._build_board),
            "workspace_controls": (self._build_views, self._build_hotkeys, self._build_shuttle),
            "licence": (self._build_licence,),
            "advanced": (self._build_performance, self._build_camera_advanced, self._build_advanced, self._build_recovery),
        }

        footer = ttk.Frame(shell)
        self.footer = footer
        footer.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.dirty_label = ttk.Label(footer, text="", style="SettingsDirty.TLabel")
        self.restore_button = ttk.Button(footer, text=self.tr("settings.restore"), style="Secondary.TButton", command=self._restore_defaults)
        self.restore_button.pack(side="left")
        self.dirty_label.pack(side="left", padx=(8, 0))
        self.cancel_button = ttk.Button(footer, text=self.tr("settings.cancel"), style="Secondary.TButton", command=self._cancel)
        self.cancel_button.pack(side="right")
        self.apply_close_button = ttk.Button(footer, text=self.tr("settings.apply_close"), style="Primary.TButton", command=lambda: self._apply(True))
        self.apply_close_button.pack(side="right", padx=(0, 7))
        self.apply_button = ttk.Button(footer, text=self.tr("settings.apply"), style="Secondary.TButton", command=lambda: self._apply(False))
        self.apply_button.pack(side="right", padx=(0, 7))
        self.bind("<Control-f>", self._focus_search)
        self.bind("<Control-F>", self._focus_search)
        self.bind("<Escape>", self._clear_search)

    def _build_on_page(self, page_key: str, builder: Callable[[ttk.Frame], None]) -> None:
        """Build one logical section inside one of the eight operator pages."""
        host = ttk.Frame(self._page_inners[page_key], style="Panel.TFrame")
        host.pack(fill="x", pady=(0, 9))
        self._building_page = page_key
        builder(host)

    def _new_scroll_page(self) -> tuple[ttk.Frame, ttk.Frame, tk.Canvas]:
        wrapper = ttk.Frame(self.notebook, style="Panel.TFrame")
        panel_bg = ttk.Style(self).lookup("Panel.TFrame", "background") or self.cget("background")
        canvas = tk.Canvas(wrapper, highlightthickness=0, bd=0, background=panel_bg)
        scrollbar = ttk.Scrollbar(wrapper, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        inner = ttk.Frame(canvas, style="Panel.TFrame", padding=8)
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e, c=canvas: c.configure(scrollregion=c.bbox("all")))
        bind_resize_only(canvas, lambda e, c=canvas, w=window: c.itemconfigure(w, width=e.width))
        self._bind_scroll_events(canvas, lambda direction, c=canvas: c.yview_scroll(direction, "units"))
        return wrapper, inner, canvas

    def _bind_scroll_descendants(self, widget: tk.Misc, canvas: tk.Canvas) -> None:
        def scroll(direction: int) -> None:
            if isinstance(widget, ttk.Treeview):
                first, last = widget.yview()
                if (direction < 0 and first > 0) or (direction > 0 and last < 1):
                    widget.yview_scroll(direction, "units")
                    return
            canvas.yview_scroll(direction, "units")

        self._bind_scroll_events(widget, scroll)
        for child in widget.winfo_children():
            self._bind_scroll_descendants(child, canvas)

    @staticmethod
    def _bind_scroll_events(widget: tk.Misc, scroll: Callable[[int], None]) -> None:
        def wheel(event: tk.Event) -> str:
            delta = getattr(event, "delta", 0)
            if delta:
                scroll(-1 if delta > 0 else 1)
            return "break"
        widget.bind("<MouseWheel>", wheel, add="+")
        widget.bind("<Button-4>", lambda _e: (scroll(-1), "break")[1], add="+")
        widget.bind("<Button-5>", lambda _e: (scroll(1), "break")[1], add="+")

    def _tab_changed(self, _event: tk.Event) -> None:
        if self.search_var.get().strip():
            return
        selected = self.notebook.select()
        for key, page in self._pages.items():
            if str(page) == selected:
                self._current_page = key
                self._ensure_page_built(key)
                if key == "camera_recording":
                    self._load_camera_choices(int(self._vars["device"].get()))
                self._apply_settings_view_navigation()
                break

    def _show_page(self, key: str) -> None:
        self.search_results.pack_forget()
        self._current_page = key
        self._ensure_page_built(key)
        if key == "camera_recording":
            self._load_camera_choices(int(self._vars["device"].get()))
        self.notebook.tab(self._pages[key], state="normal")
        self.notebook.select(self._pages[key])
        self._apply_settings_view_navigation()
        if not self.notebook.winfo_manager():
            self.notebook.pack(fill="both", expand=True)

    def _set_settings_view(self, mode: str) -> None:
        self.settings_view_var.set("advanced" if mode == "advanced" else "simple")
        self._apply_settings_view_navigation()
        if self._current_page not in self._visible_pages():
            if self.search_var.get().strip():
                self._current_page = "general"
                self._filter_navigation()
            else:
                self._show_page("general")
        self._mark_dirty()

    def _visible_pages(self) -> set[str]:
        if self.settings_view_var.get() == "advanced":
            return {key for key, _en, _cs in self.CATEGORY_DEFS}
        return set(self.SIMPLE_PAGES)

    def _apply_settings_view_navigation(self) -> None:
        visible = self._visible_pages()
        for key, page in self._pages.items():
            state = "normal" if key in visible or key == self._current_page else "hidden"
            if self.notebook.tab(page, "state") != state:
                self.notebook.tab(page, state=state)

    def _filter_navigation(self) -> None:
        query = self.search_var.get().strip().casefold()
        definitions = {key: (en, cs) for key, en, cs in self.CATEGORY_DEFS}
        if not query:
            self.search_results.pack_forget()
            if self._current_page:
                self._show_page(self._current_page)
            return

        self.notebook.pack_forget()
        if self._page_builders:
            self.search_results_tree.delete(*self.search_results_tree.get_children())
            self._search_result_rows = []
            self.search_results_summary.configure(text=self._txt("Preparing search…", "Připravuji vyhledávání…"))
            if not self.search_results.winfo_manager():
                self.search_results.pack(fill="both", expand=True)
            if self._search_build_job is None:
                self._search_build_job = self.after(25, self._prepare_search_page)
            return
        for item in self.search_results_tree.get_children():
            self.search_results_tree.delete(item)
        self._search_result_rows = []
        for entry in self._search_entries:
            page = str(entry["page"])
            # Search is global even in Simple view.  Advanced settings remain
            # hidden from navigation, but a direct search must still find and
            # open them so users are never forced to guess the view switch.
            page_en, page_cs = definitions[page]
            haystack = " ".join((
                str(entry["label_en"]), str(entry["label_cs"]),
                str(entry["desc_en"]), str(entry["desc_cs"]),
                str(entry["keywords"]), page_en, page_cs,
            )).casefold()
            if query not in haystack:
                continue
            result_index = len(self._search_result_rows)
            self._search_result_rows.append(entry)
            self.search_results_tree.insert(
                "", "end", iid=f"result-{result_index}",
                values=(
                    self._txt(str(entry["label_en"]), str(entry["label_cs"])),
                    self._txt(page_en, page_cs),
                ),
            )
        count = len(self._search_result_rows)
        self.search_results_summary.configure(
            text=self._txt(f"{count} matching settings", f"Počet nalezených nastavení: {count}")
        )
        if not self.search_results.winfo_manager():
            self.search_results.pack(fill="both", expand=True)
        children = self.search_results_tree.get_children()
        if children:
            self.search_results_tree.selection_set(children[0])
            self.search_results_tree.focus(children[0])

    def _prepare_search_page(self) -> None:
        self._search_build_job = None
        if not self.search_var.get().strip():
            return
        if self._page_builders:
            key = next(iter(self._page_builders))
            builder, *remaining = self._page_builders[key]
            row_start = len(self._setting_rows)
            self._build_on_page(key, builder)
            if remaining:
                self._page_builders[key] = tuple(remaining)
                self._update_description_visibility(self._setting_rows[row_start:])
            else:
                del self._page_builders[key]
                self._finish_page_build(key, row_start)
        if self._page_builders:
            self._search_build_job = self.after(12, self._prepare_search_page)
        else:
            self._filter_navigation()

    def _focus_search(self, _event: tk.Event | None = None) -> str:
        self.search_entry.focus_set()
        self.search_entry.selection_range(0, "end")
        return "break"

    def _clear_search(self, _event: tk.Event | None = None) -> str:
        if self.search_var.get():
            self.search_var.set("")
        return "break"

    def _move_search_selection(self, direction: int) -> str:
        children = self.search_results_tree.get_children()
        if not children:
            return "break"
        selected = self.search_results_tree.selection()
        current = children.index(selected[0]) if selected and selected[0] in children else (0 if direction > 0 else len(children) - 1)
        target = max(0, min(len(children) - 1, current + direction))
        self.search_results_tree.selection_set(children[target])
        self.search_results_tree.focus(children[target])
        self.search_results_tree.see(children[target])
        self.search_results_tree.focus_set()
        return "break"

    def _open_selected_search_result(self, _event: tk.Event | None = None) -> str:
        selected = self.search_results_tree.selection()
        if not selected:
            return "break"
        index = int(selected[0].split("-", 1)[1])
        entry = self._search_result_rows[index]
        self.search_var.set("")
        self._show_page(str(entry["page"]))
        self.after_idle(lambda e=entry: self._reveal_search_entry(e))
        return "break"

    def _reveal_search_entry(self, entry: dict[str, object]) -> None:
        page = str(entry["page"])
        card = entry["card"]
        widget = entry["widget"]
        if not isinstance(card, ttk.Frame) or not isinstance(widget, tk.Widget):
            return
        self.update_idletasks()
        inner = self._page_inners[page]
        canvas = self._page_canvases[page]
        content_height = max(1, inner.winfo_reqheight())
        offset = max(0, card.winfo_rooty() - inner.winfo_rooty() - 24)
        canvas.yview_moveto(min(1.0, offset / content_height))
        try:
            widget.focus_set()
            card.configure(style="SettingsSearchHit.TFrame")
            restore_style = str(entry.get("restore_style", "SettingsRow.TFrame"))
            self.after(1400, lambda c=card, s=restore_style: c.winfo_exists() and c.configure(style=s))
        except tk.TclError:
            pass

    def _title(self, frame: ttk.Frame, title_en: str, title_cs: str, desc_en: str = "", desc_cs: str = "") -> int:
        ttk.Label(frame, text=self._txt(title_en, title_cs), style="PanelTitle.TLabel").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(3, 2),
        )
        if desc_en or desc_cs:
            description = ttk.Label(
                frame, text=self._txt(desc_en, desc_cs), style="Muted.TLabel",
                wraplength=600, justify="left",
            )
            description.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(0, 4))
        frame.columnconfigure(0, weight=1)
        return 2

    def _impact_text(self, impact: str) -> str:
        return self.tr(f"settings.impact.{impact}")

    def _register_search_entry(
        self,
        *,
        label_en: str,
        label_cs: str,
        desc_en: str,
        desc_cs: str,
        card: ttk.Frame,
        widget: tk.Widget,
        keywords: str = "",
    ) -> None:
        self._search_entries.append({
            "page": self._building_page,
            "label_en": label_en,
            "label_cs": label_cs,
            "desc_en": desc_en,
            "desc_cs": desc_cs,
            "keywords": keywords,
            "card": card,
            "widget": widget,
            "restore_style": str(card.cget("style")),
        })

    def _row(
        self,
        frame: ttk.Frame,
        row: int,
        label_en: str,
        label_cs: str,
        var: tk.Variable,
        kind: str = "entry",
        values: tuple[str, ...] = (),
        desc_en: str = "",
        desc_cs: str = "",
        impact: str = "none",
        width: int | None = None,
        keywords: str = "",
    ) -> tk.Widget:
        card = ttk.Frame(frame, style="SettingsRow.TFrame", padding=(3, 2))
        card.grid(row=row, column=0, columnspan=4, sticky="ew", pady=1)
        card.columnconfigure(0, minsize=203)
        card.columnconfigure(1, minsize=140)
        card.columnconfigure(2, weight=1)
        left = ttk.Frame(card, style="Panel.TFrame")
        left.grid(row=0, column=0, sticky="nw")
        ttk.Label(left, text=self._txt(label_en, label_cs), style="SettingsRowTitle.TLabel", wraplength=195, justify="left").pack(anchor="w")
        if impact != "none":
            ttk.Label(left, text=self._impact_text(impact), style=IMPACT_STYLES[impact]).pack(anchor="w", pady=(2, 0))
        if kind == "check":
            widget: tk.Widget = ttk.Checkbutton(card, variable=var)
        elif kind == "combo":
            # Keep long option lists from making the Value column wider than the page.
            combo_width = max(12, min(16, int(width))) if width is not None else 14
            widget = ttk.Combobox(card, textvariable=var, values=values, state="readonly", width=combo_width)
        elif kind == "spin":
            value_width = width if width is not None else 10
            widget = ttk.Spinbox(card, textvariable=var, from_=0, to=10000, increment=1, width=value_width)
        else:
            value_width = width if width is not None else 14
            widget = ttk.Entry(card, textvariable=var, width=value_width)
        description = None
        if desc_en or desc_cs:
            description = ttk.Label(
                card,
                text=self._txt(desc_en, desc_cs),
                style="SettingsRowDesc.TLabel",
                wraplength=260,
                justify="left",
            )
            description.grid(row=0, column=2, sticky="new", padx=(10, 0))
        widget.grid(row=0, column=1, sticky="w")
        self._setting_rows.append((card, widget, description))
        self._register_search_entry(
            label_en=label_en, label_cs=label_cs,
            desc_en=desc_en, desc_cs=desc_cs,
            card=card, widget=widget,
            keywords=f"{keywords} {' '.join(values)} {kind}",
        )
        return widget

    def _update_description_visibility(self, rows=None) -> None:
        visible = bool(self._vars.get("show_tooltips") and self._vars["show_tooltips"].get())
        for _card, _widget, description in self._setting_rows if rows is None else rows:
            if description is not None:
                description.grid() if visible else description.grid_remove()

    def _section(self, frame: ttk.Frame, row: int, title_en: str, title_cs: str) -> ttk.LabelFrame:
        box = ttk.LabelFrame(frame, text=self._txt(title_en, title_cs), padding=10, style="SettingsSection.TLabelframe")
        box.grid(row=row, column=0, columnspan=4, sticky="ew", pady=(10, 4))
        for column in range(5):
            box.columnconfigure(column, weight=1)
        return box

    def _build_licence(self, f: ttk.Frame) -> None:
        from . import activation as activation_api
        from .trial import trial_status

        ttk.Label(f, text=self._txt("Licence and customer account", "Licence a zákaznický účet"), style="Heading.TLabel").pack(anchor="w")
        ttk.Label(
            f,
            text=self._txt(
                "Email activation is managed by the LongJumpReplay customer portal. The app keeps working offline between its periodic checks.",
                "Aktivaci e-mailem spravuje zákaznický portál LongJumpReplay. Aplikace mezi pravidelnými kontrolami funguje offline.",
            ),
            style="Muted.TLabel",
            wraplength=600,
            justify="left",
        ).pack(anchor="w", pady=(6, 18))

        valid, reason, payload, last_checked_at = activation_api.authorization_details()
        if payload:
            license_type = str(payload.get("license_type") or "unknown")
            expires_at = payload.get("expires_at")
            expiry = datetime.fromtimestamp(int(expires_at)).astimezone().strftime("%Y-%m-%d %H:%M") if isinstance(expires_at, int) else "—"
            status = self._txt("Active" if valid else f"Unavailable ({reason})", "Aktivní" if valid else f"Nedostupná ({reason})")
            remaining = seconds_until_expiry(payload) if valid else 0
            values = [
                (self._txt("Application version", "Verze aplikace"), __version__),
                (self._txt("Licence type", "Typ licence"), self._txt("Lifetime" if license_type == "lifetime" else "Monthly subscription", "Doživotní" if license_type == "lifetime" else "Měsíční předplatné")),
                (self._txt("Status", "Stav"), status),
                (self._txt("Authorization valid until", "Autorizace platná do"), expiry),
                (self._txt("Offline time remaining", "Zbývající offline čas"), self._format_duration(remaining) if valid else "—"),
                (self._txt("Device limit", "Limit zařízení"), str(payload.get("max_devices") or "—")),
            ]
        else:
            values = [
                (self._txt("Application version", "Verze aplikace"), __version__),
                (self._txt("Status", "Stav"), self._txt("Not activated", "Neaktivováno")),
            ]
        if last_checked_at:
            values.append((self._txt("Last successful check", "Poslední úspěšná kontrola"), datetime.fromtimestamp(last_checked_at).astimezone().strftime("%Y-%m-%d %H:%M")))

        trial = trial_status()
        if trial.expires_at is not None:
            trial_expiry = datetime.fromtimestamp(trial.expires_at).astimezone().strftime("%Y-%m-%d %H:%M")
            trial_label = self._txt("Active" if trial.active else "Expired", "Aktivní" if trial.active else "Vypršelo")
            values.extend([
                (self._txt("72-hour trial", "72hodinové hodnocení"), trial_label),
                (self._txt("Trial video exports remaining", "Zbývající video exporty hodnocení"), f"{trial.exports_remaining} · {trial_expiry}"),
            ])

        card = ttk.Frame(f, style="Panel.TFrame", padding=14)
        card.pack(fill="x", pady=(0, 18))
        for index, (label, value) in enumerate(values):
            ttk.Label(card, text=label, style="Muted.TLabel").grid(row=index, column=0, sticky="w", padx=(0, 28), pady=4)
            ttk.Label(card, text=value, style="ContextValue.TLabel", wraplength=310).grid(row=index, column=1, sticky="w", pady=4)
        card.columnconfigure(1, weight=1)

        actions = ttk.Frame(f)
        actions.pack(fill="x")
        portal_button = ttk.Button(
            actions,
            text=self._txt("Open customer portal", "Otevřít zákaznický portál"),
            style="Primary.TButton",
            command=lambda: webbrowser.open(activation_api.PORTAL_LOGIN_URL),
        )
        portal_button.pack(side="left")
        self.check_updates_button = ttk.Button(
            actions,
            text=self.tr("menu.check_updates"),
            style="Secondary.TButton",
            command=lambda: self.on_check_updates(self) if self.on_check_updates else None,
            state="normal" if self.on_check_updates else "disabled",
        )
        self.check_updates_button.pack(side="left", padx=(10, 0))
        self.copy_support_button = ttk.Button(
            actions,
            text=self._txt("Copy support summary", "Kopírovat souhrn pro podporu"),
            style="Secondary.TButton",
            command=self._copy_support_summary,
        )
        self.copy_support_button.pack(side="left", padx=(10, 0))
        self._register_search_entry(
            label_en="Application version", label_cs="Verze aplikace",
            desc_en="Shows the currently installed LongJumpReplay version.",
            desc_cs="Zobrazuje aktuálně nainstalovanou verzi LongJumpReplay.",
            card=card, widget=portal_button, keywords=f"about build {__version__}",
        )
        self._register_search_entry(
            label_en="Open customer portal", label_cs="Otevřít zákaznický portál",
            desc_en="Manage billing, invoices, licence status and activated computers.",
            desc_cs="Správa plateb, faktur, stavu licence a aktivovaných počítačů.",
            card=actions, widget=portal_button, keywords="account subscription devices billing invoice",
        )
        self._register_search_entry(
            label_en="Check for updates", label_cs="Zkontrolovat aktualizace",
            desc_en="Checks whether a newer application version is available.",
            desc_cs="Zkontroluje, zda je k dispozici novější verze aplikace.",
            card=actions, widget=self.check_updates_button, keywords="version download",
        )
        self._register_search_entry(
            label_en="Copy support summary", label_cs="Kopírovat souhrn pro podporu",
            desc_en="Copies safe diagnostics without the machine identifier.",
            desc_cs="Zkopíruje bezpečný souhrn diagnostiky bez identifikátoru počítače.",
            card=actions, widget=self.copy_support_button, keywords="diagnostics help licence",
        )
        ttk.Label(
            f,
            text=self._txt(
                "The portal shows subscription status, invoices, activated computers, device limits, billing management and support.",
                "Portál zobrazí stav předplatného, faktury, aktivované počítače, limity zařízení, správu plateb a podporu.",
            ),
            style="Muted.TLabel",
            wraplength=600,
            justify="left",
        ).pack(anchor="w", pady=(14, 0))

    @staticmethod
    def _format_duration(seconds: int) -> str:
        if seconds <= 0:
            return "Expired"
        days, remainder = divmod(seconds, 86400)
        hours, minutes = divmod(remainder, 3600)
        minutes //= 60
        if days:
            return f"{days}d {hours}h"
        return f"{hours}h {minutes}m"

    def _copy_support_summary(self) -> None:
        from . import activation as activation_api
        from .trial import trial_status

        valid, reason, payload, last_checked_at = activation_api.authorization_details()
        trial = trial_status()
        license_type = str(payload.get("license_type") or "not activated") if payload else "not activated"
        status = "active" if valid else reason
        lines = [
            "LongJumpReplay support summary",
            f"App version: {__version__}",
            f"Licence: {license_type}",
            f"Status: {status}",
            f"Authorization valid until: {datetime.fromtimestamp(int(payload['expires_at'])).astimezone().isoformat() if payload and isinstance(payload.get('expires_at'), int) else 'n/a'}",
            f"Device limit: {payload.get('max_devices', 'n/a') if payload else 'n/a'}",
            f"Last successful check: {datetime.fromtimestamp(last_checked_at).astimezone().isoformat() if last_checked_at else 'n/a'}",
            f"Trial: {'active' if trial.active else 'inactive'} ({trial.exports_remaining} video exports remaining)",
        ]
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.update()
        show_themed_info(self, self._txt("Support summary", "Souhrn pro podporu"), self._txt("A safe support summary was copied to the clipboard.", "Bezpečný souhrn pro podporu byl zkopírován do schránky."))

    def _build_general(self, f: ttk.Frame) -> None:
        r = self._title(f, "General", "Obecné", "Basic application behaviour.", "Základní chování aplikace.")
        g = self.working.general
        self._vars["confirm_destructive"] = tk.BooleanVar(value=g.confirm_destructive_actions)
        self._vars["show_tooltips"] = tk.BooleanVar(value=g.show_tooltips)
        self._vars["fullscreen"] = tk.BooleanVar(value=self.working.display.fullscreen)
        self._vars["remember_geometry"] = tk.BooleanVar(value=self.working.display.remember_geometry)
        self._row(f, r, "Confirm destructive actions", "Potvrzovat mazání", self._vars["confirm_destructive"], "check", desc_en="Shows a confirmation before clearing or deleting recordings.", desc_cs="Před smazáním záznamů zobrazí potvrzení."); r += 1
        self._row(
            f, r, "Show setting descriptions", "Zobrazovat popisy nastavení", self._vars["show_tooltips"], "check",
            desc_en="Shows or hides explanations next to the settings.",
            desc_cs="Zobrazí nebo skryje vysvětlení vedle jednotlivých voleb.",
        ); r += 1
        self._row(f, r, "Fullscreen", "Celá obrazovka", self._vars["fullscreen"], "check",
                  desc_en="Apply changes the current window and saves the startup preference.",
                  desc_cs="Použít změní aktuální okno a uloží volbu pro příští spuštění.", impact="low"); r += 1
        self._row(f, r, "Remember window and panel sizes", "Pamatovat velikost okna a panelů", self._vars["remember_geometry"], "check",
                  desc_en="Save the window and panel sizes when closing the app.",
                  desc_cs="Při zavření aplikace uloží velikost okna a panelů.")

        glossary = ttk.Frame(f, style="Panel.TFrame")
        glossary_button = ttk.Button(f, text=self._txt("Show glossary", "Zobrazit slovníček"))

        def toggle_glossary() -> None:
            if glossary.winfo_manager():
                glossary.grid_remove()
                glossary_button.configure(text=self._txt("Show glossary", "Zobrazit slovníček"))
                return
            if not glossary.winfo_children():
                self._build_glossary(glossary)
                self._bind_scroll_descendants(glossary, self._page_canvases["general"])
            glossary.grid(row=r + 2, column=0, columnspan=4, sticky="ew", pady=(6, 0))
            glossary_button.configure(text=self._txt("Hide glossary", "Skrýt slovníček"))

        glossary_button.configure(command=toggle_glossary)
        glossary_button.grid(row=r + 1, column=0, sticky="w", pady=(8, 0))
        if self.on_show_onboarding:
            ttk.Button(f, text=self._txt("Show tutorial again", "Znovu zobrazit průvodce"), command=self.on_show_onboarding).grid(
                row=r + 3, column=0, sticky="w", pady=(6, 0))

    def _build_glossary(self, glossary: ttk.Frame) -> None:
        glossary.columnconfigure(0, weight=1)
        glossary.columnconfigure(1, weight=1)
        glossary_terms = (
            (
                "Buffer",
                "Paměť bufferu",
                "Short rolling memory of recent camera frames.",
                "Krátká paměť posledních snímků z kamery.",
            ),
            (
                "ROI",
                "ROI",
                "The selected area where take-off motion is analysed.",
                "Vybraná oblast, kde se analyzuje pohyb při odrazu.",
            ),
            (
                "FPS",
                "FPS",
                "Frames per second: how many images are shown or recorded each second.",
                "Snímky za sekundu: kolik obrázků se zobrazí nebo uloží za sekundu.",
            ),
            (
                "Codec",
                "Kodek",
                "The format used to store and compress video.",
                "Formát používaný pro uložení a kompresi videa.",
            ),
            (
                "HID",
                "HID",
                "Direct communication with a USB controller such as ShuttleXpress.",
                "Přímá komunikace s USB ovladačem, například ShuttleXpress.",
            ),
            (
                "JPEG quality",
                "Kvalita JPEG",
                "How strongly the recorded frames are compressed. Higher quality uses more space.",
                "Míra komprese uložených snímků. Vyšší kvalita spotřebuje více místa.",
            ),
        )
        for index, (term_en, term_cs, definition_en, definition_cs) in enumerate(glossary_terms):
            column = index % 2
            item = ttk.Frame(glossary, style="SettingsRow.TFrame", padding=(10, 8))
            item.grid(
                row=index // 2,
                column=column,
                sticky="nsew",
                padx=(0 if column == 0 else 6, 6 if column == 0 else 0),
                pady=3,
            )
            item.columnconfigure(0, weight=1)
            ttk.Label(
                item,
                text=self._txt(term_en, term_cs),
                style="SettingsRowTitle.TLabel",
            ).grid(row=0, column=0, sticky="w")
            definition = ttk.Label(
                item,
                text=self._txt(definition_en, definition_cs),
                style="SettingsRowDesc.TLabel",
                wraplength=280,
                justify="left",
            )
            definition.grid(row=1, column=0, sticky="ew", pady=(3, 0))

    def _build_appearance(self, f: ttk.Frame) -> None:
        r = self._title(f, "Language & appearance", "Jazyk a vzhled", "The language is applied to the main interface after Apply.", "Jazyk se na hlavní rozhraní použije po stisku Použít.")
        self._vars["language"] = tk.StringVar(value=language_option(self.working.general.language))
        self._vars["theme"] = tk.StringVar(value=self.working.display.theme)
        self._row(f, r, "Language", "Jazyk", self._vars["language"], "combo", LANGUAGE_OPTIONS, desc_en="Choose a language by its native name. Specialist text falls back to English when needed.", desc_cs="Vyberte jazyk podle jeho vlastního názvu. Specializovaný text se v případě potřeby zobrazí anglicky."); r += 1
        self._row(f, r, "Theme", "Motiv", self._vars["theme"], "combo", ("system", "dark", "light"),
                  desc_en="System follows the Windows colour mode.", desc_cs="Systémový motiv se řídí nastavením barev ve Windows.", impact="low")

    def _build_performance(self, f: ttk.Frame) -> None:
        r = self._title(f, "Performance", "Výkon", "Presets reduce display work first. Recorded evidence quality is never silently reduced.", "Profily nejdříve snižují zátěž zobrazování. Kvalita důkazního exportu se nikdy nesníží potichu.")
        p = self.working.performance
        self._vars.update({
            "performance_preset": tk.StringVar(value=p.preset),
            "preview_hz": tk.IntVar(value=p.preview_refresh_hz),
            "timeline_hz": tk.IntVar(value=p.timeline_refresh_hz),
            "status_hz": tk.IntVar(value=p.status_refresh_hz),
            "attempts_hz": tk.IntVar(value=p.attempts_refresh_hz),
            "preview_scale": tk.DoubleVar(value=p.preview_scale),
            "pause_hidden": tk.BooleanVar(value=p.pause_hidden_panels),
            "reduce_minimized": tk.BooleanVar(value=p.reduce_when_minimized),
            "adaptive": tk.BooleanVar(value=p.adaptive_enabled),
            "menu_throttle": tk.BooleanVar(value=p.menu_throttle_enabled),
            "jpeg_quality": tk.IntVar(value=self.working.buffer.jpeg_quality),
            "queue_size": tk.IntVar(value=self.working.buffer.encoder_queue_size),
            "store_nth": tk.IntVar(value=self.working.buffer.store_every_nth_frame),
        })
        preset_box = self._section(f, r, "Performance preset", "Výkonový profil"); r += 1
        performance_intro = ttk.Label(
            preset_box,
            text=self._txt("Choose a profile to fill the controls below. Apply saves the profile and its values; camera FPS, stored evidence, and export quality stay unchanged.", "Vyber profil, který vyplní níže uvedené volby. Použít uloží profil a jeho hodnoty; FPS kamery, uložený důkaz a kvalita exportu se nemění."),
            style="SettingsRowDesc.TLabel", wraplength=600, justify="left",
        )
        performance_intro.grid(row=0, column=0, columnspan=5, sticky="ew", pady=(0, 9))
        preset_names = {
            "quiet": self._txt("Smooth live", "Plynulé živé video"),
            "balanced": self._txt("Balanced judging", "Vyvážené rozhodování"),
            "high": self._txt("Fast review", "Rychlá kontrola"),
            "evidence": self._txt("Evidence review", "Kontrola důkazů"),
            "custom": self._txt("Custom", "Vlastní"),
        }
        profile_buttons = ttk.Frame(preset_box, style="Panel.TFrame")
        profile_buttons.grid(row=1, column=0, columnspan=5, sticky="ew")
        for index, (value, label) in enumerate(preset_names.items()):
            row, column = divmod(index, 3)
            profile_buttons.columnconfigure(column, weight=1, uniform="profiles")
            ttk.Button(
                profile_buttons, text=label, style="Neutral.TButton",
                command=lambda value=value: self._choose_performance_preset(value),
            ).grid(row=row, column=column, sticky="ew", padx=3, pady=3)
        self.preset_description = ttk.Label(preset_box, style="Muted.TLabel", wraplength=560, justify="left")
        self.preset_description.grid(row=2, column=0, columnspan=5, sticky="ew", pady=(9, 0))
        self._vars["performance_preset"].trace_add("write", lambda *_: self._update_preset_description())
        self._update_preset_description()
        self._row(f, r, "Live/replay preview refresh", "Obnovování náhledu videa", self._vars["preview_hz"], desc_en="Changes interface smoothness, not camera recording FPS.", desc_cs="Mění plynulost rozhraní, ne snímkovou frekvenci záznamu kamery.", impact="high"); r += 1
        self._row(f, r, "Timeline refresh", "Obnovování časové osy", self._vars["timeline_hz"], impact="medium"); r += 1
        self._row(f, r, "Status refresh", "Obnovování stavů", self._vars["status_hz"], impact="low"); r += 1
        self._row(f, r, "Recordings/board refresh", "Obnovování záznamů a tabulky", self._vars["attempts_hz"], impact="low"); r += 1
        self._row(f, r, "Preview render scale", "Měřítko vykreslení náhledu", self._vars["preview_scale"], desc_en="0.75 lowers display workload; evidence remains full resolution.", desc_cs="0,75 sníží zátěž náhledu; důkaz zůstane v plném rozlišení.", impact="high"); r += 1
        self._row(f, r, "Pause hidden panels", "Pozastavit skryté panely", self._vars["pause_hidden"], "check", impact="medium"); r += 1
        self._row(f, r, "Reduce work when minimized", "Omezit zátěž při minimalizaci", self._vars["reduce_minimized"], "check", impact="high"); r += 1
        self._row(f, r, "Adaptive performance", "Adaptivní výkon", self._vars["adaptive"], "check", desc_en="Temporarily lowers preview refresh if the GUI or encoder queue falls behind.", desc_cs="Dočasně sníží obnovování náhledu, pokud se rozhraní nebo enkodér zpožďuje.", impact="medium"); r += 1
        self._row(f, r, "Throttle rendering while menus are open", "Omezit vykreslování při otevřeném menu", self._vars["menu_throttle"], "check", desc_en="Improves responsiveness of File/View/Help menus.", desc_cs="Zlepšuje odezvu nabídek Soubor/Zobrazení/Nápověda.", impact="medium"); r += 1
        self._row(f, r, "Live buffer JPEG quality", "Kvalita JPEG v živém bufferu", self._vars["jpeg_quality"], desc_en="JPEG compression used for frames in recordings and evidence. Higher quality uses more CPU and RAM.", desc_cs="Komprese JPEG pro snímky v záznamech a důkazech. Vyšší kvalita spotřebuje více CPU a RAM.", impact="very_high")

    def _choose_performance_preset(self, preset: str) -> None:
        self._vars["performance_preset"].set(preset)
        self._load_performance_preset()

    def _update_preset_description(self) -> None:
        if not hasattr(self, "preset_description"):
            return
        preset = self._vars["performance_preset"].get()
        descriptions = {
            "quiet": self._txt("Smooth live preview with low CPU use. Capture and evidence quality are unchanged.", "Plynulý živý náhled s nízkým využitím CPU. Kvalita snímání a důkazů se nemění."),
            "balanced": self._txt("Recommended for judging: responsive controls and moderate presentation workload.", "Doporučeno pro rozhodování: rychlé ovládání a mírná zátěž zobrazení."),
            "high": self._txt("Fast review for powerful computers. It increases presentation refresh work only.", "Rychlá kontrola pro výkonné počítače. Zvyšuje pouze obnovování zobrazení."),
            "evidence": self._txt("Prioritises full-resolution presentation and detailed board review without changing retained evidence.", "Upřednostňuje zobrazení v plném rozlišení a podrobnou kontrolu prkna bez změny uložených důkazů."),
            "custom": self._txt("Manual values are active. Presets change display workload only; they do not alter camera capture or evidence quality.", "Jsou aktivní ruční hodnoty. Profily mění pouze zátěž zobrazení; nemění záznam kamery ani kvalitu důkazu."),
        }
        self.preset_description.configure(text=descriptions.get(preset, ""))

    def _load_performance_preset(self) -> None:
        preset = str(self._vars["performance_preset"].get())
        if preset == "custom":
            return
        temp = deepcopy(self.working)
        apply_performance_preset(temp, preset)
        p = temp.performance
        self._vars["preview_hz"].set(p.preview_refresh_hz)
        self._vars["timeline_hz"].set(p.timeline_refresh_hz)
        self._vars["status_hz"].set(p.status_refresh_hz)
        self._vars["attempts_hz"].set(p.attempts_refresh_hz)
        self._vars["preview_scale"].set(p.preview_scale)
        self._vars["pause_hidden"].set(p.pause_hidden_panels)
        self._vars["reduce_minimized"].set(p.reduce_when_minimized)
        self._vars["adaptive"].set(p.adaptive_enabled)
        self._vars["menu_throttle"].set(p.menu_throttle_enabled)
        self.working.takeoff_assist.downscale_width = temp.takeoff_assist.downscale_width
        if "assist_width" in self._vars:
            self._vars["assist_width"].set(temp.takeoff_assist.downscale_width)

    def _build_camera(self, f: ttk.Frame) -> None:
        r = self._title(f, "Camera", "Kamera", "Camera changes require an application restart.", "Změny kamery vyžadují restart aplikace.")
        c = self.working.camera
        vals = {
            "source": tk.StringVar(value=c.source_type), "device": tk.IntVar(value=c.device_index),
            "file_path": tk.StringVar(value=c.file_path),
            "width": tk.IntVar(value=c.width), "height": tk.IntVar(value=c.height), "fps": tk.DoubleVar(value=c.fps),
        }
        selected_device = CameraDevice(c.device_index, self._txt("Configured camera", "Nastavená kamera")).label
        self._camera_choice_to_index = {selected_device: c.device_index}
        vals["camera_device_choice"] = tk.StringVar(value=selected_device)
        vals["camera_device_choice"].trace_add(
            "write",
            lambda *_: vals["device"].set(self._camera_choice_to_index.get(str(vals["camera_device_choice"].get()), c.device_index)),
        )
        self._vars.update(vals)
        self._row(
            f, r, "Source", "Zdroj", vals["source"], "combo", ("camera", "file"),
            desc_en="Use a connected Windows camera or play a video from a file.",
            desc_cs="Použijte připojenou kameru ve Windows nebo přehrajte video ze souboru.",
            impact="medium",
        ); r += 1
        self.camera_device_combo = self._row(
            f, r, "Camera", "Kamera", vals["camera_device_choice"], "combo", tuple(self._camera_choice_to_index),
            desc_en="The number selects a camera in the chosen backend. The order can differ between backends.",
            desc_cs="Číslo vybírá kameru ve zvoleném backendu. Pořadí kamer se může mezi backendy lišit.",
            impact="low",
        ); r += 1
        self.camera_file_entry = self._row(
            f, r, "Video file", "Video soubor", vals["file_path"], width=20,
            desc_en="Type a full path or choose a video file. The file is used when Source is set to file.",
            desc_cs="Zadejte úplnou cestu nebo vyberte video soubor. Soubor se použije, když je Zdroj nastaven na file.",
            impact="medium",
        )
        self.camera_file_browse_button = ttk.Button(
            self.camera_file_entry.master,
            text=self._txt("Browse…", "Procházet…"),
            command=self._browse_camera_file,
            style="TButton",
        )
        self.camera_file_browse_button.grid(row=1, column=1, sticky="w", pady=(2, 0))
        r += 1
        self.camera_width_entry = self._row(f, r, "Width", "Šířka", vals["width"], impact="very_high"); r += 1
        self.camera_height_entry = self._row(f, r, "Height", "Výška", vals["height"], impact="very_high"); r += 1
        self.camera_fps_entry = self._row(f, r, "Requested camera FPS", "Požadované FPS kamery", vals["fps"],
                                         desc_en="Video files use their own frame rate and dimensions.",
                                         desc_cs="Video soubory používají vlastní snímkovou frekvenci a rozměry.", impact="very_high")
        vals["source"].trace_add("write", self._sync_camera_source_fields)
        self._sync_camera_source_fields()

    def _load_camera_choices(self, index: int) -> None:
        if self._camera_scan_started:
            return
        self._camera_scan_started = True
        results: SimpleQueue[list[CameraDevice]] = SimpleQueue()

        def scan() -> None:
            try:
                results.put(enumerate_camera_devices(index))
            except Exception:
                results.put([])

        def poll() -> None:
            self._camera_poll_job = None
            try:
                devices = results.get_nowait()
            except Empty:
                self._camera_poll_job = self.after(40, poll)
                return
            if not devices:
                return
            selected = int(self._vars["device"].get())
            choices = {device.label: device.index for device in devices}
            label = next((name for name, value in choices.items() if value == selected), None)
            if label is None:
                label = str(self._vars["camera_device_choice"].get())
                choices[label] = selected
            self._camera_choice_to_index = choices
            self.camera_device_combo.configure(values=tuple(choices))
            if self._vars["camera_device_choice"].get() != label:
                initialising = self._initialising
                self._initialising = True
                try:
                    self._vars["camera_device_choice"].set(label)
                finally:
                    self._initialising = initialising

        Thread(target=scan, name="settings-camera-list", daemon=True).start()
        self._camera_poll_job = self.after(0, poll)

    def _build_camera_advanced(self, f: ttk.Frame) -> None:
        camera = self.working.camera
        self._vars.update({
            "backend": tk.StringVar(value=camera.backend),
            "fourcc": tk.StringVar(value=camera.fourcc),
            "reconnect": tk.DoubleVar(value=camera.reconnect_seconds),
        })
        r = self._title(
            f, "Camera diagnostics", "Diagnostika kamery",
            "Low-level capture controls for troubleshooting a specific camera.",
            "Nízkoúrovňové volby snímání pro řešení problémů s konkrétní kamerou.",
        )
        self.camera_backend_combo = self._row(
            f, r, "Windows backend", "Windows backend", self._vars["backend"], "combo",
            ("MF_NATIVE", "DSHOW", "MSMF", "ANY"), impact="medium", keywords="DirectShow Media Foundation native high speed",
        ); r += 1
        self.camera_fourcc_entry = self._row(
            f, r, "OpenCV camera FOURCC", "Formát FOURCC v OpenCV", self._vars["fourcc"],
            desc_en="The camera can choose a different format. Native Media Foundation negotiates its own format.",
            desc_cs="Kamera může zvolit jiný formát. Nativní Media Foundation vybírá formát samostatně.",
            impact="high", keywords="codec MJPG",
        ); r += 1
        self.camera_reconnect_entry = self._row(
            f, r, "Reconnect delay (seconds)", "Prodleva opětovného připojení", self._vars["reconnect"], impact="low",
        )
        if self.on_camera_diagnostic is not None:
            ttk.Button(f, text=self._txt("Camera diagnostics…", "Diagnostika kamery…"),
                       command=lambda: self.on_camera_diagnostic(self)).grid(
                           row=r + 1, column=0, sticky="w", pady=(6, 0))
        self._sync_camera_source_fields()

    def _browse_camera_file(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self,
            title=self._txt("Choose a video file", "Vyberte video soubor"),
            filetypes=(
                (self._txt("Video files", "Video soubory"), "*.mp4 *.avi *.mov *.mkv *.m4v *.wmv *.webm"),
                (self._txt("All files", "Všechny soubory"), "*.*"),
            ),
        )
        if selected:
            self._vars["file_path"].set(selected)
            self._vars["source"].set("file")

    def _sync_camera_source_fields(self, *_args: object) -> None:
        source = self._vars.get("source")
        mode = source.get() if source is not None else self.working.camera.source_type
        state = "normal" if mode == "camera" else "disabled"
        for name in ("camera_width_entry", "camera_height_entry", "camera_fps_entry",
                     "camera_fourcc_entry", "camera_reconnect_entry"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.configure(state=state)
        for name in ("camera_backend_combo", "camera_device_combo"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.configure(state="readonly" if mode == "camera" else "disabled")
        if hasattr(self, "camera_file_entry"):
            state = "normal" if mode == "file" else "disabled"
            self.camera_file_entry.configure(state=state)
            self.camera_file_browse_button.configure(state=state)

    def _build_board(self, f: ttk.Frame) -> None:
        r = self._title(f, "Board calibration", "Kalibrace prkna", "The guided board editor opens after the camera is detected and can also be reopened from View. Numeric point fields are intentionally not duplicated here.", "Průvodce kalibrací se otevře po rozpoznání kamery a lze jej znovu otevřít z nabídky Zobrazení. Číselná pole bodů zde záměrně neopakujeme.")
        d = self.working.display
        values = {
            "guide_enabled": tk.BooleanVar(value=d.guide_enabled), "guide_width": tk.IntVar(value=d.guide_width_px),
            "roi_enabled": tk.BooleanVar(value=d.board_roi_enabled), "roi_visible": tk.BooleanVar(value=d.board_roi_visible),
        }
        self._vars.update(values)
        self._row(f, r, "Show digital take-off line", "Zobrazit digitální čáru", values["guide_enabled"], "check", impact="low"); r += 1
        self._row(f, r, "Line width", "Tloušťka čáry", values["guide_width"], impact="low"); r += 1
        self._row(f, r, "Enable board ROI", "Zapnout oblast prkna", values["roi_enabled"], "check", impact="low"); r += 1
        self._row(f, r, "Show ROI on main video", "Zobrazit ROI v hlavním videu", values["roi_visible"], "check", impact="low"); r += 1
        guide_box = self._section(f, r + 1, "Guided calibration", "Průvodce kalibrací")
        calibration_help = ttk.Label(
            guide_box,
            text=self._txt(
                "Open View → Board calibration. Drag the four yellow board corners and four red take-off-line corners, choose Preview, and confirm. The editor is skippable; both overlays can be hidden from View during competition.",
                "Otevři Zobrazení → Kalibrace prkna. Přetáhni čtyři žluté rohy prkna a čtyři červené rohy odrazové čáry, zvol Náhled a potvrď. Průvodce lze přeskočit; oba obrysy lze během soutěže skrýt v nabídce Zobrazení.",
            ),
            style="SettingsRowDesc.TLabel", wraplength=600, justify="left",
        )
        calibration_help.grid(row=0, column=0, columnspan=5, sticky="ew")

    def _build_competition(self, f: ttk.Frame) -> None:
        r = self._title(f, "Competition", "Soutěž", "Turn competition management off for a clean judge-only replay screen.", "Vypnutím správy soutěže získáš čistou rozhodcovskou obrazovku bez kategorií a pořadníku.")
        c = self.working.competition
        vals = {
            "competition_enabled": tk.BooleanVar(value=c.enabled), "show_selector": tk.BooleanVar(value=c.show_competitor_selector),
            "show_board": tk.BooleanVar(value=c.show_competition_board), "show_banner": tk.BooleanVar(value=c.show_state_banner),
            "next_overlay": tk.BooleanVar(value=c.next_athlete_overlay),
            "wizard_visible": tk.BooleanVar(value=c.wizard_button_visible), "keyboard_comp": tk.BooleanVar(value=c.keyboard_competition_controls),
        }
        self._vars.update(vals)
        self._row(f, r, "Enable competition management", "Zapnout správu soutěže", vals["competition_enabled"], "check", impact="low"); r += 1
        self._row(
            f, r, "Show next-attempt panel on board", "Zobrazit panel dalšího pokusu na tabuli",
            vals["show_selector"], "check",
            desc_en="Shows the next athlete number and attempt directly above the Competition Board.",
            desc_cs="Zobrazí číslo dalšího závodníka a pokusu přímo nad soutěžní tabulí.", impact="low",
        ); r += 1
        self._row(f, r, "Show competition board", "Zobrazit tabulku soutěže", vals["show_board"], "check", impact="medium"); r += 1
        self._row(f, r, "Show competition state banner", "Zobrazit stavový banner soutěže", vals["show_banner"], "check", desc_en="Off by default.", desc_cs="Ve výchozím stavu vypnuto.", impact="low"); r += 1
        self._row(f, r, "Show next-athlete overlay", "Zobrazit překryv dalšího závodníka", vals["next_overlay"], "check", impact="low"); r += 1
        self._row(f, r, "Show Competition Wizard button", "Zobrazit tlačítko průvodce soutěží", vals["wizard_visible"], "check"); r += 1
        self._row(f, r, "Enable keyboard competition controls", "Zapnout klávesové ovládání soutěže", vals["keyboard_comp"], "check")

    def _build_rounds(self, f: ttk.Frame) -> None:
        r = self._title(f, "Athletes & rounds", "Závodníci a kola", "Athletes rotate by round: everyone completes attempt 1 before attempt 2 begins.", "Závodníci se střídají po kolech: všichni dokončí první pokus, než začne druhý.")
        c = self.working.competition
        vals = {
            "boys_enabled": tk.BooleanVar(value=c.boys_enabled), "girls_enabled": tk.BooleanVar(value=c.girls_enabled),
            "boys_count": tk.IntVar(value=c.boys_competitors), "girls_count": tk.IntVar(value=c.girls_competitors),
            "default_tries": tk.IntVar(value=c.default_attempts_per_competitor),
        }
        self._vars.update(vals)
        self._row(f, r, "Enable Boys", "Zapnout chlapce", vals["boys_enabled"], "check"); r += 1
        self._row(f, r, "Number of Boys athletes", "Počet závodníků – chlapci", vals["boys_count"], desc_en="Athlete numbers are generated from 1 to this value.", desc_cs="Čísla závodníků se vytvoří od 1 do této hodnoty."); r += 1
        self._row(f, r, "Enable Girls", "Zapnout dívky", vals["girls_enabled"], "check"); r += 1
        self._row(f, r, "Number of Girls athletes", "Počet závodnic – dívky", vals["girls_count"]); r += 1
        self._row(f, r, "Qualification attempts per athlete", "Počet základních pokusů", vals["default_tries"], desc_en="Default is 3.", desc_cs="Výchozí hodnota je 3."); r += 1

        roster = self._section(f, r, "Per-athlete attempt overrides", "Individuální počet pokusů"); r += 1
        tree = ttk.Treeview(roster, columns=("group", "number", "tries"), show="headings", height=9, selectmode="browse")
        for col, label, width in (("group", self._txt("Group", "Skupina"), 110), ("number", self._txt("Athlete", "Závodník"), 90), ("tries", self._txt("Attempts", "Pokusy"), 90)):
            tree.heading(col, text=label); tree.column(col, width=width, anchor="center")
        scrollbar = ttk.Scrollbar(roster, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.grid(row=0, column=0, columnspan=3, sticky="nsew")
        scrollbar.grid(row=0, column=3, sticky="ns")
        roster.rowconfigure(0, weight=1); roster.columnconfigure(0, weight=1)
        self.roster_tree = tree
        self.override_var = tk.IntVar(value=c.default_attempts_per_competitor)
        ttk.Spinbox(roster, textvariable=self.override_var, from_=1, to=20, width=8).grid(row=1, column=0, sticky="w", pady=(7, 0))
        ttk.Button(roster, text=self._txt("Set override", "Nastavit výjimku"), command=self._apply_roster_override).grid(row=1, column=1, sticky="w", padx=5, pady=(7, 0))
        ttk.Button(roster, text=self._txt("Use default", "Použít výchozí"), command=self._clear_roster_override).grid(row=1, column=2, sticky="w", pady=(7, 0))
        tree.bind("<<TreeviewSelect>>", self._roster_selected)
        for key in ("boys_enabled", "girls_enabled", "boys_count", "girls_count", "default_tries"):
            vals[key].trace_add("write", self._schedule_roster_refresh)
        self._refresh_roster_editor()

    def _schedule_roster_refresh(self, *_args: object) -> None:
        if self._roster_refresh_job is None:
            self._roster_refresh_job = self.after_idle(self._refresh_roster_editor)

    def _refresh_roster_editor(self) -> None:
        self._roster_refresh_job = None
        tree = self.roster_tree
        if tree is None:
            return
        try:
            boys = self._vars["boys_count"].get() if self._vars["boys_enabled"].get() else 0
            girls = self._vars["girls_count"].get() if self._vars["girls_enabled"].get() else 0
            default = self._vars["default_tries"].get()
        except tk.TclError:
            # Numeric fields can be empty while they are being edited.
            return
        if not (0 <= boys <= 200 and 0 <= girls <= 200 and 1 <= default <= 20):
            return
        selected = tree.selection()
        scroll = tree.yview()[0]
        tree.delete(*tree.get_children())
        overrides = self.working.competition.attempts_overrides
        for group, label, count in (("Boys", self._txt("Boys", "Chlapci"), boys),
                                    ("Girls", self._txt("Girls", "Dívky"), girls)):
            for number in range(1, count + 1):
                key = f"{group}:{number}"
                tree.insert("", "end", iid=key, values=(label, number, overrides.get(key, default)))
        if selected and tree.exists(selected[0]):
            tree.selection_set(selected[0])
        tree.yview_moveto(scroll)

    def _roster_selected(self, _event=None) -> None:
        if self.roster_tree and self.roster_tree.selection():
            self.override_var.set(int(self.roster_tree.item(self.roster_tree.selection()[0], "values")[2]))

    def _apply_roster_override(self) -> None:
        if self.roster_tree and self.roster_tree.selection():
            key = self.roster_tree.selection()[0]
            self.working.competition.attempts_overrides[key] = int(self.override_var.get())
            self.roster_tree.set(key, "tries", self.override_var.get())
            self._mark_dirty()

    def _clear_roster_override(self) -> None:
        if self.roster_tree and self.roster_tree.selection():
            key = self.roster_tree.selection()[0]
            self.working.competition.attempts_overrides.pop(key, None)
            default = int(self._vars["default_tries"].get())
            self.roster_tree.set(key, "tries", default)
            self.override_var.set(default)
            self._mark_dirty()

    def _build_decisions(self, f: ttk.Frame) -> None:
        r = self._title(f, "Attempts & decisions", "Pokusy a rozhodnutí", "A saved verdict returns the camera to Live. Unjudged attempts can stay open for later review.", "Po uložení verdiktu se kamera vrátí na Živě. Nerozhodnuté pokusy lze zkontrolovat později.")
        c = self.working.competition
        vals = {
            "decision_controls": tk.BooleanVar(value=c.decision_controls_enabled and self.working.display.show_decision_controls),
            "require_decision": tk.BooleanVar(value=c.require_decision_before_continue),
            "advance_complete": tk.BooleanVar(value=c.auto_advance_on_attempt_complete or c.auto_advance_after_decision),
            "auto_evidence": tk.BooleanVar(value=c.auto_save_evidence),
            "prompt_distance": tk.BooleanVar(value=c.prompt_distance_after_valid),
            "prompt_wind": tk.BooleanVar(value=c.prompt_wind_after_valid),
            "special_results": tk.BooleanVar(value=c.enable_special_results),
        }
        self._vars.update(vals)
        self._row(f, r, "Enable manual verdict controls", "Zapnout ruční verdikty", vals["decision_controls"], "check",
                  desc_en="Enables the verdict buttons and keyboard actions for judging.",
                  desc_cs="Zapne rozhodovací tlačítka a klávesové zkratky pro verdikty.", impact="low"); r += 1
        self._row(f, r, "Require a decision before continuing", "Vyžadovat rozhodnutí před pokračováním", vals["require_decision"], "check", desc_en="Off by default. When off, Not decided attempts do not block the next athlete.", desc_cs="Ve výchozím stavu vypnuto. Nerozhodnutý pokus neblokuje dalšího závodníka."); r += 1
        self._row(f, r, "Advance athlete when attempt is completed", "Posunout závodníka po dokončení pokusu", vals["advance_complete"], "check"); r += 1
        self._row(f, r, "Save evidence automatically after a decision", "Automaticky uložit důkaz po rozhodnutí", vals["auto_evidence"], "check", impact="medium"); r += 1
        self._row(f, r, "Offer distance after a Valid verdict", "Po platném pokusu nabídnout zadání délky", vals["prompt_distance"], "check", desc_en="Enter whole centimetres; optional and always skippable. The camera never estimates distance.", desc_cs="Zadává se v celých centimetrech; volitelné a vždy přeskočitelné. Kamera délku neodhaduje.", impact="low"); r += 1
        self._row(f, r, "Offer optional wind with distance", "S délkou nabídnout volitelný vítr", vals["prompt_wind"], "check", desc_en="A missing wind reading never blocks judging.", desc_cs="Chybějící údaj o větru nikdy neblokuje rozhodování.", impact="low"); r += 1
        self._row(f, r, "Enable Passed / DNS / Withdrawn / Reattempt", "Zapnout Vynecháno / DNS / Odstoupení / Opakování", vals["special_results"], "check")


    def _build_timer(self, f: ttk.Frame) -> None:
        r = self._title(
            f, "Athlete timer", "Časomíra závodníka",
            "Operator-started countdown for the current attempt. It does not affect judging, recordings, or exports.",
            "Odpočet spouštěný obsluhou pro aktuální pokus. Neovlivňuje rozhodnutí, záznamy ani exporty.",
        )
        value = tk.IntVar(value=self.working.athlete_timer.duration_seconds)
        self._vars["athlete_timer_duration"] = value
        self._row(
            f, r, self.tr("settings.athlete_timer_duration"), self.tr("settings.athlete_timer_duration"), value, "spin",
            desc_en=self.tr("settings.athlete_timer_duration_help"),
            desc_cs=self.tr("settings.athlete_timer_duration_help"), impact="low", width=8,
        )
        autostart = tk.BooleanVar(value=self.working.athlete_timer.start_on_return_live)
        self._vars["timer_start_on_return_live"] = autostart
        self._row(f, r + 1, "Start timer on return to Live", "Spustit časomíru při návratu do živého režimu",
                  autostart, "check", desc_en="Starts a fresh countdown after leaving a frozen attempt.",
                  desc_cs="Po ukončení zmrazeného pokusu spustí nový odpočet.", impact="low")

    def _build_final(self, f: ttk.Frame) -> None:
        r = self._title(f, "Final round", "Finále", "Because this camera tool does not measure distance, finalists are selected manually after qualification.", "Protože tento kamerový nástroj neměří délku, finalisté se po základní části vybírají ručně.")
        c = self.working.competition
        vals = {
            "final_enabled": tk.BooleanVar(value=c.final_round_enabled), "finalists_count": tk.IntVar(value=c.finalists_count),
            "final_attempts": tk.IntVar(value=c.final_attempts), "final_order": tk.StringVar(value=c.final_order),
            "boys_finalists": tk.StringVar(value=", ".join(str(v) for v in c.finalist_numbers_by_group.get("Boys", []))),
            "girls_finalists": tk.StringVar(value=", ".join(str(v) for v in c.finalist_numbers_by_group.get("Girls", []))),
        }
        self._vars.update(vals)
        self._row(f, r, "Enable final round", "Zapnout finálovou část", vals["final_enabled"], "check"); r += 1
        self._row(f, r, "Number advancing (8 / 10 / 12 / custom)", "Počet postupujících (8 / 10 / 12 / vlastní)", vals["finalists_count"]); r += 1
        self._row(f, r, "Additional attempts", "Další pokusy", vals["final_attempts"], desc_en="Default is 3.", desc_cs="Výchozí hodnota je 3."); r += 1
        self._row(f, r, "Final order", "Pořadí ve finále", vals["final_order"], "combo", ("same", "reverse", "manual")); r += 1
        self._row(f, r, "Boys finalists (comma separated)", "Finalisté – chlapci (oddělit čárkou)", vals["boys_finalists"], desc_en="Can also be selected when qualification finishes.", desc_cs="Lze vybrat také po dokončení základní části."); r += 1
        self._row(f, r, "Girls finalists (comma separated)", "Finalistky – dívky (oddělit čárkou)", vals["girls_finalists"])

    def _build_replay(self, f: ttk.Frame) -> None:
        r = self._title(f, "Replay & storage", "Replay a úložiště", "Temporary MP4 sessions preserve frozen attempts independently of the rolling live buffer.", "Dočasná MP4 uchovávají zmrazené pokusy nezávisle na průběžném živém bufferu.")
        b, a = self.working.buffer, self.working.attempts
        vals = {
            "buffer_seconds": tk.DoubleVar(value=b.duration_seconds), "buffer_memory": tk.IntVar(value=b.max_memory_mb),
            "pre": tk.DoubleVar(value=a.pre_seconds), "post": tk.DoubleVar(value=a.post_seconds),
            "retention": tk.DoubleVar(value=a.retention_minutes), "max_attempts": tk.IntVar(value=a.max_attempts),
            "cache_gb": tk.DoubleVar(value=a.max_cache_gb),
        }
        self._vars.update(vals)
        self._row(f, r, "Live buffer duration (seconds)", "Délka živého bufferu (s)", vals["buffer_seconds"], impact="very_high"); r += 1
        self._row(f, r, "Maximum live-buffer RAM (MB)", "Maximální RAM bufferu (MB)", vals["buffer_memory"], impact="high"); r += 1
        self._row(f, r, "Attempt pre-roll (seconds)", "Záznam před zmrazením (s)", vals["pre"], impact="high"); r += 1
        self._row(f, r, "Attempt post-roll (seconds)", "Záznam po zmrazení (s)", vals["post"], impact="medium"); r += 1
        self._row(f, r, "Temporary retention (minutes)", "Doba uchování (min)", vals["retention"], impact="medium"); r += 1
        self._row(f, r, "Maximum temporary recordings", "Maximální počet dočasných záznamů", vals["max_attempts"], impact="high"); r += 1
        self._row(f, r, "Maximum cache size (GB)", "Maximální velikost cache (GB)", vals["cache_gb"], impact="high")

    def _build_evidence(self, f: ttk.Frame) -> None:
        r = self._title(
            f, "Evidence", "Důkazy",
            "Choose which review images are preserved with an attempt.",
            "Vyberte, které kontrolní snímky se uloží spolu s pokusem.",
        )
        evidence = self.working.export
        self._vars["evidence_overlay"] = tk.BooleanVar(value=evidence.evidence_include_overlay)
        self._vars["evidence_raw"] = tk.BooleanVar(value=evidence.evidence_save_raw)
        self._row(f, r, "Save annotated evidence", "Ukládat anotovaný důkaz", self._vars["evidence_overlay"], "check", impact="low", keywords="overlay export"); r += 1
        self._row(f, r, "Save untouched evidence PNG", "Ukládat původní důkazní PNG", self._vars["evidence_raw"], "check", impact="low", keywords="raw original export")

    def _build_views(self, f: ttk.Frame) -> None:
        r = self._title(f, "Views", "Pohledy", "Hidden panels can stop rendering when Pause hidden panels is enabled.", "Skryté panely mohou přestat vykreslovat, pokud je zapnuta volba Pozastavit skryté panely.")
        d = self.working.display
        vals = {
            "layout": tk.StringVar(value=d.layout), "show_attempts": tk.BooleanVar(value=d.show_attempts_panel),
            "show_timeline": tk.BooleanVar(value=d.show_timeline), "show_status": tk.BooleanVar(value=d.show_status_bar),
            "show_live": tk.BooleanVar(value=d.show_live_preview), "show_decisions": tk.BooleanVar(value=d.show_decision_controls),
            "show_warnings": tk.BooleanVar(value=d.show_capture_warnings), "show_assist_badge": tk.BooleanVar(value=d.show_takeoff_assist_badge),
            "comparison_enabled": tk.BooleanVar(value=d.comparison_enabled), "comparison_offset": tk.IntVar(value=d.comparison_offset_frames),
        }
        self._vars.update(vals)
        self._row(f, r, "Default video layout", "Výchozí rozložení videa", vals["layout"], "combo", ("replay_pip", "side_by_side", "board_detail", "comparison", "replay_only", "live_only"), impact="medium"); r += 1
        self._row(f, r, "Show recordings panel", "Zobrazit panel záznamů", vals["show_attempts"], "check", impact="low"); r += 1
        self._row(f, r, "Show timeline", "Zobrazit časovou osu", vals["show_timeline"], "check", impact="medium"); r += 1
        self._row(f, r, "Show status bar", "Zobrazit stavový řádek", vals["show_status"], "check", impact="low"); r += 1
        self._row(f, r, "Show live preview", "Zobrazit živý náhled", vals["show_live"], "check", impact="high"); r += 1
        self._row(f, r, "Show capture warnings", "Zobrazit varování záznamu", vals["show_warnings"], "check", impact="low"); r += 1
        self._row(f, r, "Show Take-off Assist badge", "Zobrazit stav asistenta odrazu", vals["show_assist_badge"], "check", impact="low"); r += 1
        self._row(f, r, "Enable frame comparison view", "Zapnout porovnání snímků", vals["comparison_enabled"], "check", impact="high"); r += 1
        self._row(f, r, "Comparison frame offset", "Odstup porovnávaných snímků", vals["comparison_offset"], impact="medium"); r += 1
        resize_help = ttk.Label(
            f,
            text=self._txt(
                "Drag the dividers between panels to resize them. The layout is remembered automatically.",
                "Tažením za oddělovače mezi panely změníte jejich velikost. Rozložení se automaticky zapamatuje.",
            ),
            style="SettingsRowDesc.TLabel",
            wraplength=600,
            justify="left",
        )
        resize_help.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(10, 4))

    def _build_assist(self, f: ttk.Frame) -> None:
        r = self._title(f, "Take-off detection", "Detekce odrazu",
                        "Choose how Long Jump Replay finds the take-off frame.",
                        "Vyberte, jak má Long Jump Replay najít snímek odrazu.")
        a = self.working.takeoff_assist
        modes = (self._txt("Off", "Vypnuto"), self._txt("Manual Freeze", "Ruční zmrazení"),
                 self._txt("Auto Detect", "Auto Detect"))
        selected = modes[0] if not a.enabled else modes[2] if a.automatic_monitor_enabled else modes[1]
        mode = tk.StringVar(value=selected)
        sound = tk.BooleanVar(value=a.automatic_foul_sound)
        self._vars.update(detection_mode=mode, automatic_sound=sound, assist_width=tk.IntVar(value=a.downscale_width))
        self._row(
            f, r, "Detection mode", "Režim detekce", mode, "combo", modes, impact="high",
            desc_en="Manual Freeze seeks to take-off. Auto Detect needs board calibration and freezes every detected attempt.",
            desc_cs="Ruční zmrazení vyhledá odraz. Auto Detect vyžaduje kalibraci prkna a zmrazí každý zachycený pokus.",
        )
        self._row(f, r + 1, "Sound on likely Foul", "Zvuk při pravděpodobném přešlapu",
                  sound, "check", desc_en="Plays a sound when Auto Detect flags a foul.",
                  desc_cs="Přehraje zvuk, když Auto Detect označí pravděpodobný přešlap.", impact="low")
        auto_verdicts = tk.BooleanVar(value=a.automatic_verdicts)
        self._vars["automatic_verdicts"] = auto_verdicts
        self._row(f, r + 2, "Record automatic verdicts", "Zapisovat automatické verdikty",
                  auto_verdicts, "check", impact="low",
                  desc_en="With Auto Detect and judging enabled, records clear Valid or Foul results. Uncertain jumps stay open for review.",
                  desc_cs="Se zapnutým Auto Detect a rozhodováním zapisuje jednoznačný platný pokus nebo přešlap. Nejisté pokusy zůstanou ke kontrole.")
        grayscale = tk.BooleanVar(value=self.working.top_view_projection.grayscale_when_live)
        self._vars["projection_grayscale_live"] = grayscale
        self._row(f, r + 3, "Fade previous projection to grayscale", "Předchozí projekci ztlumit do odstínů šedi",
                  grayscale, "check", impact="low",
                  desc_en="Distinguishes the retained projection from the live camera when you unfreeze.",
                  desc_cs="Po ukončení zmrazení odliší poslední projekci od živého obrazu kamery.")

    def _build_hotkeys(self, f: ttk.Frame) -> None:
        r = self._title(f, "Hotkeys", "Klávesové zkratky", "Shortcuts are captured before focused buttons, so Space always controls Freeze/Live.", "Zkratky se zachytávají před aktivními tlačítky, takže mezerník vždy ovládá Zmrazit/Živě.")
        self._vars["hotkeys_enabled"] = tk.BooleanVar(value=self.working.hotkeys.enabled)
        self._row(f, r, "Enable application hotkeys", "Zapnout klávesové zkratky", self._vars["hotkeys_enabled"], "check", impact="low"); r += 1
        bar = ttk.Frame(f, style="Panel.TFrame"); bar.grid(row=r, column=0, columnspan=3, sticky="ew", pady=(2, 7))
        ttk.Button(bar, text=self._txt("Defaults", "Výchozí"), style="Neutral.TButton", command=self._reset_hotkeys).pack(side="left")
        ttk.Label(bar, text=self._txt("Double-click a row to change its shortcut. Right-click restores one row.", "Dvojklikem na řádek zkratku změníš. Pravé tlačítko obnoví jednu zkratku."), style="SettingsRowDesc.TLabel").pack(side="left", padx=(12, 0))
        r += 1
        key_list = ttk.Frame(f, style="Panel.TFrame")
        key_list.grid(row=r, column=0, columnspan=3, sticky="ew")
        tree = ttk.Treeview(key_list, columns=("action", "key"), show="headings", height=12, selectmode="browse")
        tree.heading("action", text=self._txt("Action", "Akce")); tree.column("action", width=360)
        tree.heading("key", text=self._txt("Key", "Klávesa")); tree.column("key", width=160, anchor="center")
        scrollbar = ttk.Scrollbar(key_list, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        for action in ACTION_LABELS:
            tree.insert("", "end", iid=action, values=(self._action_label(action), self.working.hotkeys.bindings.get(action, "")))
        self.hotkey_tree = tree
        tree.bind("<Double-1>", lambda _event: self._change_hotkey())
        tree.bind("<Return>", lambda _event: (self._change_hotkey(), "break")[1])
        tree.bind("<Button-3>", self._hotkey_context_menu)

    def _hotkey_context_menu(self, event: tk.Event) -> str:
        if not self.hotkey_tree:
            return "break"
        row = self.hotkey_tree.identify_row(event.y)
        if not row:
            return "break"
        self.hotkey_tree.selection_set(row)
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label=self._txt("Restore default", "Obnovit výchozí"), command=self._restore_selected_hotkey)
        menu.add_command(label=self._txt("Clear shortcut", "Odebrat zkratku"), command=self._clear_hotkey)
        style_popup_menu(menu, self)
        menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def _restore_selected_hotkey(self) -> None:
        if self.hotkey_tree and self.hotkey_tree.selection():
            action = self.hotkey_tree.selection()[0]
            self.working.hotkeys.bindings[action] = DEFAULT_HOTKEYS.get(action, "")
            self.hotkey_tree.set(action, "key", self.working.hotkeys.bindings[action])
            self._mark_dirty()

    def _build_shuttle(self, f: ttk.Frame) -> None:
        r = self._title(f, "Contour ShuttleXpress", "Contour ShuttleXpress", "Jog steps frames; the spring-loaded outer ring selects recordings. Buttons are configurable.", "Jog posouvá po snímcích; vnější pružinový prstenec vybírá záznamy. Tlačítka jsou nastavitelná.")
        self._vars["shuttle_enabled"] = tk.BooleanVar(value=self.working.shuttle.enabled)
        self._vars["direct_hid"] = tk.BooleanVar(value=self.working.shuttle.direct_hid)
        self._row(f, r, "Enable ShuttleXpress", "Zapnout ShuttleXpress", self._vars["shuttle_enabled"], "check", impact="low"); r += 1
        self._row(f, r, "Use direct HID when available", "Použít přímé HID, pokud je dostupné", self._vars["direct_hid"], "check", impact="low"); r += 1
        inverse = {button: action for action, button in self.working.shuttle.button_map.items()}
        for button in range(1, 6):
            var = tk.StringVar(value=inverse.get(button, "none")); self.shuttle_vars[button] = var
            self._row(f, r, f"Button {button}", f"Tlačítko {button}", var, "combo", tuple(SHUTTLE_ACTIONS)); r += 1

    def _build_recovery(self, f: ttk.Frame) -> None:
        r = self._title(f, "Recovery & export", "Obnova a export", "These optional tools are useful for larger events but can remain disabled for a simple judge station.", "Tyto volitelné funkce jsou užitečné pro větší závody, ale na jednoduchém stanovišti mohou zůstat vypnuté.")
        c = self.working.competition
        vals = {
            "recovery_prompt": tk.BooleanVar(value=c.recovery_prompt_enabled), "event_export": tk.BooleanVar(value=c.event_export_enabled),
        }
        self._vars.update(vals)
        self._row(f, r, "Offer recovery after a crash", "Nabídnout obnovu po pádu", vals["recovery_prompt"], "check", impact="low"); r += 1
        self._row(f, r, "Enable competition package export", "Zapnout export balíčku soutěže", vals["event_export"], "check", impact="medium"); r += 1


    def _build_advanced(self, f: ttk.Frame) -> None:
        r = self._title(f, "Advanced", "Pokročilé", "Change these only when troubleshooting a specific camera or codec.", "Měň pouze při řešení konkrétního problému s kamerou nebo kodekem.")
        self._vars["temp_codec"] = tk.StringVar(value=self.working.attempts.temp_codec)
        self._row(f, r, "Fallback video codec", "Záložní kodek videa", self._vars["temp_codec"], desc_en="Original JPEG packets are saved directly when possible. This codec is used only for clips that cannot fit a single indexed AVI.", desc_cs="Původní JPEG snímky se ukládají přímo, pokud je to možné. Tento kodek se použije pouze u klipů, které nelze uložit do jednoho indexovaného AVI.", impact="high"); r += 1
        self._row(f, r, "JPEG encoder queue size", "Velikost fronty JPEG enkodéru", self._vars["queue_size"], impact="medium"); r += 1
        self._row(f, r, "Store every Nth frame", "Ukládat každý N-tý snímek", self._vars["store_nth"], desc_en="Values above 1 reduce evidence temporal resolution. While Auto Detect is active, it keeps at least 30 fps when the source allows it.", desc_cs="Hodnoty nad 1 snižují časové rozlišení důkazu. Zapnutá automatická detekce ukládá nejméně 30 sn./s, pokud to zdroj umožňuje.", impact="very_high")

    def _change_hotkey(self) -> None:
        if not self.hotkey_tree or not self.hotkey_tree.selection():
            return
        action = self.hotkey_tree.selection()[0]
        prompt = tk.Toplevel(self); configure_popup(prompt, self); prompt.title(self._txt("Press a shortcut", "Stiskni zkratku")); prompt.geometry("380x140"); prompt.transient(self); prompt.grab_set()
        ttk.Label(prompt, text=self._txt(f"Press the new shortcut for\n{self._action_label(action)}", f"Stiskni novou zkratku pro\n{self._action_label(action)}"), justify="center").pack(expand=True)
        def close_prompt() -> None:
            prompt.destroy()
            self.grab_set()
            self.hotkey_tree.focus_set()

        def captured(event):
            if event.keysym == "Escape":
                close_prompt()
                return "break"
            value = event_to_hotkey(event)
            if not value: return "break"
            for other, binding in self.working.hotkeys.bindings.items():
                if other != action and binding.lower() == value.lower():
                    show_themed_info(prompt, self._txt("Shortcut conflict", "Konflikt zkratek"), self._txt(f"{value} is already assigned to {self._action_label(other)}.", f"{value} je již přiřazeno akci {self._action_label(other)}."))
                    return "break"
            self.working.hotkeys.bindings[action] = value
            self.hotkey_tree.set(action, "key", value)
            self._mark_dirty()
            close_prompt()
            return "break"

        prompt.protocol("WM_DELETE_WINDOW", close_prompt)
        prompt.bind("<KeyPress>", captured)
        prompt.focus_force()

    def _clear_hotkey(self) -> None:
        if self.hotkey_tree and self.hotkey_tree.selection():
            action = self.hotkey_tree.selection()[0]
            self.working.hotkeys.bindings[action] = ""
            self.hotkey_tree.set(action, "key", "")
            self._mark_dirty()

    def _reset_hotkeys(self) -> None:
        self.working.hotkeys.bindings = dict(DEFAULT_HOTKEYS)
        if self.hotkey_tree:
            for action in ACTION_LABELS:
                self.hotkey_tree.set(action, "key", self.working.hotkeys.bindings.get(action, ""))
        self._mark_dirty()

    @staticmethod
    def _parse_numbers(value: str) -> list[int]:
        result: list[int] = []
        for part in value.replace(";", ",").split(","):
            part = part.strip()
            if part:
                number = int(part)
                if number not in result:
                    result.append(number)
        return result

    def _apply_vars(self) -> AppConfig:
        w = deepcopy(self.working)

        def value(key: str, current):
            variable = self._vars.get(key)
            return current if variable is None else variable.get()

        w.general.settings_view = self.settings_view_var.get()
        w.general.language = language_from_option(str(self._vars["language"].get()))
        w.general.confirm_destructive_actions = bool(value("confirm_destructive", w.general.confirm_destructive_actions))
        w.general.show_tooltips = bool(value("show_tooltips", w.general.show_tooltips))
        d = w.display
        d.theme = str(value("theme", d.theme)); d.fullscreen = bool(value("fullscreen", d.fullscreen)); d.remember_geometry = bool(value("remember_geometry", d.remember_geometry))
        p = w.performance
        p.preset = str(value("performance_preset", p.preset)); p.preview_refresh_hz = int(value("preview_hz", p.preview_refresh_hz))
        p.timeline_refresh_hz = int(value("timeline_hz", p.timeline_refresh_hz)); p.status_refresh_hz = int(value("status_hz", p.status_refresh_hz))
        p.attempts_refresh_hz = int(value("attempts_hz", p.attempts_refresh_hz)); p.preview_scale = float(value("preview_scale", p.preview_scale))
        p.pause_hidden_panels = bool(value("pause_hidden", p.pause_hidden_panels)); p.reduce_when_minimized = bool(value("reduce_minimized", p.reduce_when_minimized))
        p.adaptive_enabled = bool(value("adaptive", p.adaptive_enabled)); p.menu_throttle_enabled = bool(value("menu_throttle", p.menu_throttle_enabled))
        if "preview_hz" in self._vars:
            d.refresh_hz = p.preview_refresh_hz
        b = w.buffer; b.jpeg_quality = int(value("jpeg_quality", b.jpeg_quality))
        cam = w.camera
        cam.source_type = str(value("source", cam.source_type)); cam.device_index = int(value("device", cam.device_index))
        cam.file_path = str(value("file_path", cam.file_path)).strip()
        cam.width = int(value("width", cam.width)); cam.height = int(value("height", cam.height)); cam.fps = float(value("fps", cam.fps))
        cam.backend = str(value("backend", cam.backend)); cam.fourcc = str(value("fourcc", cam.fourcc)); cam.reconnect_seconds = float(value("reconnect", cam.reconnect_seconds))
        d.guide_enabled = bool(value("guide_enabled", d.guide_enabled)); d.guide_width_px = int(value("guide_width", d.guide_width_px))
        d.board_roi_enabled = bool(value("roi_enabled", d.board_roi_enabled)); d.board_roi_visible = bool(value("roi_visible", d.board_roi_visible))
        c = w.competition
        c.enabled = bool(value("competition_enabled", c.enabled)); c.show_competitor_selector = bool(value("show_selector", c.show_competitor_selector)); c.show_competition_board = bool(value("show_board", c.show_competition_board))
        c.show_state_banner = bool(value("show_banner", c.show_state_banner)); c.next_athlete_overlay = bool(value("next_overlay", c.next_athlete_overlay))
        c.wizard_button_visible = bool(value("wizard_visible", c.wizard_button_visible)); c.keyboard_competition_controls = bool(value("keyboard_comp", c.keyboard_competition_controls))
        c.boys_enabled = bool(value("boys_enabled", c.boys_enabled)); c.girls_enabled = bool(value("girls_enabled", c.girls_enabled))
        c.boys_competitors = int(value("boys_count", c.boys_competitors)); c.girls_competitors = int(value("girls_count", c.girls_competitors)); c.default_attempts_per_competitor = int(value("default_tries", c.default_attempts_per_competitor))
        if "decision_controls" in self._vars:
            c.decision_controls_enabled = d.show_decision_controls = bool(self._vars["decision_controls"].get())
        c.require_decision_before_continue = bool(value("require_decision", c.require_decision_before_continue))
        if "advance_complete" in self._vars:
            c.auto_advance_on_attempt_complete = bool(self._vars["advance_complete"].get())
            c.auto_advance_after_decision = False
        c.auto_save_evidence = bool(value("auto_evidence", c.auto_save_evidence))
        c.prompt_distance_after_valid = bool(value("prompt_distance", c.prompt_distance_after_valid)); c.prompt_wind_after_valid = bool(value("prompt_wind", c.prompt_wind_after_valid))
        c.enable_special_results = bool(value("special_results", c.enable_special_results))
        c.recovery_prompt_enabled = bool(value("recovery_prompt", c.recovery_prompt_enabled))
        c.event_export_enabled = bool(value("event_export", c.event_export_enabled))
        w.athlete_timer.duration_seconds = int(value("athlete_timer_duration", w.athlete_timer.duration_seconds))
        w.athlete_timer.start_on_return_live = bool(value("timer_start_on_return_live", w.athlete_timer.start_on_return_live))
        c.final_round_enabled = bool(value("final_enabled", c.final_round_enabled)); c.finalists_count = int(value("finalists_count", c.finalists_count)); c.final_attempts = int(value("final_attempts", c.final_attempts)); c.final_order = str(value("final_order", c.final_order))
        for group, key in (("Boys", "boys_finalists"), ("Girls", "girls_finalists")):
            if key in self._vars:
                c.finalist_numbers_by_group[group] = self._parse_numbers(str(self._vars[key].get()))
        a, e = w.attempts, w.export
        b.duration_seconds = float(value("buffer_seconds", b.duration_seconds)); b.max_memory_mb = int(value("buffer_memory", b.max_memory_mb))
        a.pre_seconds = float(value("pre", a.pre_seconds)); a.post_seconds = float(value("post", a.post_seconds)); a.retention_minutes = float(value("retention", a.retention_minutes)); a.max_attempts = int(value("max_attempts", a.max_attempts)); a.max_cache_gb = float(value("cache_gb", a.max_cache_gb))
        e.evidence_include_overlay = bool(value("evidence_overlay", e.evidence_include_overlay)); e.evidence_save_raw = bool(value("evidence_raw", e.evidence_save_raw))
        a.temp_codec = str(value("temp_codec", a.temp_codec))
        d.layout = str(value("layout", d.layout)); d.show_attempts_panel = bool(value("show_attempts", d.show_attempts_panel)); d.show_timeline = bool(value("show_timeline", d.show_timeline)); d.show_status_bar = bool(value("show_status", d.show_status_bar))
        d.show_live_preview = bool(value("show_live", d.show_live_preview)); d.show_capture_warnings = bool(value("show_warnings", d.show_capture_warnings)); d.show_takeoff_assist_badge = bool(value("show_assist_badge", d.show_takeoff_assist_badge))
        d.comparison_enabled = bool(value("comparison_enabled", d.comparison_enabled)); d.comparison_offset_frames = int(value("comparison_offset", d.comparison_offset_frames))
        ta = w.takeoff_assist
        if "detection_mode" in self._vars:
            mode = self._vars["detection_mode"].get()
            ta.enabled = mode != self._txt("Off", "Vypnuto")
            ta.automatic_monitor_enabled = mode == self._txt("Auto Detect", "Auto Detect")
        ta.downscale_width = int(value("assist_width", ta.downscale_width))
        ta.automatic_foul_sound = bool(value("automatic_sound", ta.automatic_foul_sound))
        ta.automatic_verdicts = bool(value("automatic_verdicts", ta.automatic_verdicts))
        w.top_view_projection.grayscale_when_live = bool(value("projection_grayscale_live", w.top_view_projection.grayscale_when_live))
        w.hotkeys.enabled = bool(value("hotkeys_enabled", w.hotkeys.enabled)); w.shuttle.enabled = bool(value("shuttle_enabled", w.shuttle.enabled)); w.shuttle.direct_hid = bool(value("direct_hid", w.shuttle.direct_hid))
        if self.shuttle_vars:
            assignments = [(var.get(), button) for button, var in self.shuttle_vars.items() if var.get() != "none"]
            mapping = dict(assignments)
            if len(mapping) != len(assignments):
                raise ValueError(self._txt("Assign a ShuttleXpress action to only one button.",
                                           "Každou akci ShuttleXpress přiřaďte pouze jednomu tlačítku."))
            w.shuttle.button_map = mapping
        b.encoder_queue_size = int(value("queue_size", b.encoder_queue_size)); b.store_every_nth_frame = int(value("store_nth", b.store_every_nth_frame))
        w.validate()
        return w

    def _apply(self, close: bool) -> None:
        try:
            config = self._apply_vars()
            self.on_apply(deepcopy(config))
            self.working = config
            self._dirty = False
            self.dirty_label.configure(text="")
            if close:
                self.destroy()
        except Exception as exc:
            show_themed_info(self, self._txt("Invalid settings", "Neplatné nastavení"), str(exc))

    def _restore_defaults(self) -> None:
        if not ask_themed_yes_no(self, self._txt("Restore defaults", "Obnovit výchozí"), self._txt("Apply all default settings now?", "Použít nyní všechna výchozí nastavení?"), yes=self._txt("Restore", "Obnovit"), no=self._txt("Cancel", "Zrušit")):
            return
        defaults = AppConfig()
        defaults.general.language = self.working.general.language
        self.on_apply(defaults)
        self.destroy()

    def _cancel(self) -> None:
        if self._dirty:
            answer = ask_themed_yes_no_cancel(self, self._txt("Unsaved changes", "Neuložené změny"), self._txt("Apply changes before closing?", "Použít změny před zavřením?"), yes=self._txt("Apply", "Použít"), no=self._txt("Discard", "Zahodit"), cancel=self._txt("Cancel", "Zrušit"))
            if answer is None:
                return
            if answer:
                self._apply(True)
                return
        self.destroy()

    def _attach_dirty_traces(self) -> None:
        for key, var in self._vars.items():
            if key not in self._tracked_vars:
                var.trace_add("write", lambda *_: self._mark_dirty())
                self._tracked_vars.add(key)

    def _mark_dirty(self) -> None:
        if self._initialising:
            return
        self._dirty = True
        self.dirty_label.configure(text=self.tr("settings.changed"))
