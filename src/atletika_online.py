from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from html import unescape
import re
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import ttk
from typing import Callable
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .adjudication import AthleteContext
from .i18n import Translator
from .theme import configure_popup


BASE_URL = "https://online.atletika.cz"
CALENDAR_URL = f"{BASE_URL}/kalendar/vysledky/1"
USER_AGENT = "LongJumpReplay/competition-import (+https://tomaspisar.cz)"


@dataclass(frozen=True, slots=True)
class AtletikaEvent:
    event_id: str
    date_text: str
    name: str
    place: str
    entry_path: str = ""

    @property
    def url(self) -> str:
        return f"{BASE_URL}/vysledky/{self.event_id}"


@dataclass(frozen=True, slots=True)
class JumpRoster:
    label: str
    group: str
    athletes: tuple[AthleteContext, ...]


def _plain(value: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())


def _fetch(url: str, timeout: float = 8.0) -> str:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "cs,en;q=0.8"})
    with urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def _row_includes_day(text: str, day: date) -> bool:
    normalized = " ".join(text.replace("–", "-").split())
    cross = re.search(r"(\d{1,2})\.\s*(\d{1,2})\.\s*-\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", normalized)
    if cross:
        start = date(int(cross[5]), int(cross[2]), int(cross[1]))
        end = date(int(cross[5]), int(cross[4]), int(cross[3]))
        return start <= day <= end
    same = re.search(r"(\d{1,2})\.\s*-\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", normalized)
    if same:
        start = date(int(same[4]), int(same[3]), int(same[1]))
        end = date(int(same[4]), int(same[3]), int(same[2]))
        return start <= day <= end
    single = re.search(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", normalized)
    return bool(single and date(int(single[3]), int(single[2]), int(single[1])) == day)


def parse_calendar_events(html: str, day: date) -> list[AtletikaEvent]:
    events: list[AtletikaEvent] = []
    seen: set[str] = set()
    rows = re.findall(r'<li\s+class="results__row"[^>]*>(.*?)</li>', html, flags=re.I | re.S)
    for row in rows:
        date_match = re.search(r'<span\s+class="results__date"[^>]*>(.*?)</span>', row, flags=re.I | re.S)
        info_match = re.search(r'<span\s+class="results__info"[^>]*>(.*?)</span>', row, flags=re.I | re.S)
        title_match = re.search(r'<strong[^>]*>(.*?)</strong>', info_match.group(1) if info_match else "", flags=re.I | re.S)
        if not date_match or not info_match or not title_match:
            continue
        date_text = _plain(date_match.group(1))
        try:
            if not _row_includes_day(date_text, day):
                continue
        except ValueError:
            continue
        links = re.findall(r'href="([^"]+)"', row, flags=re.I)
        event_id = ""
        for pattern in (r"/vysledky/(\d+)", r"/prihlasky/seznam-prihlasek(?:-akce)?/(\d+)", r"/Propozice/propozice/(\d+)"):
            event_id = next((match.group(1) for link in links if (match := re.search(pattern, link, flags=re.I))), "")
            if event_id:
                break
        if not event_id or event_id in seen:
            continue
        name = _plain(title_match.group(1))
        place = _plain(info_match.group(1)).removeprefix(name).strip(" ,")
        entry_path = next((match[0] for link in links if (match := re.fullmatch(
            r"/prihlasky/seznam-prihlasek(?:-akce)?/\d+", link, re.I,
        ))), "")
        events.append(AtletikaEvent(event_id, date_text, name, place, entry_path))
        seen.add(event_id)
    return events


def fetch_events(day: date) -> list[AtletikaEvent]:
    return parse_calendar_events(_fetch(CALENDAR_URL), day)


def _group_for_label(label: str) -> str:
    lowered = label.casefold()
    female = ("žákyn", "dorostenk", "juniork", "ženy", "dív", "women", "girls")
    abbreviations = {"žky", "dky", "jky", "ž", "mlžky", "přky"}
    if set(re.findall(r"[^\W\d_]+", lowered)) & abbreviations:
        return "Girls"
    return "Girls" if any(token in lowered for token in female) else "Boys"


def _parse_athletes(section: str, group: str, category: str) -> tuple[AthleteContext, ...]:
    athletes: list[AthleteContext] = []
    seen: set[str] = set()
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', section, flags=re.I | re.S):
        name_match = re.search(r'class="resultsEanLink"[^>]*>(.*?)</(?:a|span)>', row, flags=re.I | re.S)
        if not name_match:
            continue
        name = _plain(name_match.group(1))
        club_match = re.search(r'class="\s*athleteclub\s+noprint"[^>]*>(.*?)</span>', row, flags=re.I | re.S)
        club = _plain(club_match.group(1)) if club_match else ""
        external_match = re.search(r'/vysledky-atleta/\d+/(\d+)', row, flags=re.I)
        external_id = external_match.group(1) if external_match else ""
        identity = external_id or f"{name.casefold()}|{club.casefold()}"
        if not name or identity in seen:
            continue
        seen.add(identity)
        number = len(athletes) + 1
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, flags=re.I | re.S)
        bib = _plain(cells[1]) if len(cells) >= 3 and "resultsEanLink" in cells[2] else ""
        athletes.append(AthleteContext(
            athlete_id=external_id or f"{group}:{number}:{name}", external_id=external_id,
            group=group, category=category, bib=bib, competitor_number=number, start_order=number,
            name=name, club=club,
        ))
    return tuple(athletes)


def parse_jump_rosters(html: str) -> list[JumpRoster]:
    rosters: list[JumpRoster] = []
    sections = re.findall(
        r'<h2\s+class="main-result-header"[^>]*>(.*?)</h2>(.*?)(?=<h2\s+class="main-result-header"|\Z)',
        html, flags=re.I | re.S,
    )
    for header, body in sections:
        label = _plain(header)
        folded = label.casefold()
        if not _is_long_jump(folded):
            continue
        group = _group_for_label(label)
        category = re.split(r"\s+[-–]\s+", label, maxsplit=1)[-1]
        athletes = _parse_athletes(body, group, category)
        if athletes:
            rosters.append(JumpRoster(label, group, athletes))
    return rosters


def _is_long_jump(label: str) -> bool:
    return any(term in label.casefold() for term in ("skok dalek", "dálka", "long jump"))


def parse_entry_rosters(html: str) -> list[JumpRoster]:
    table = re.search(r'<table\b[^>]*id="dataTable"[^>]*>(.*?)</table>', html, re.I | re.S)
    if table is None:
        return []
    headings = [_plain(cell).casefold() for cell in re.findall(r"<th\b[^>]*>(.*?)</th>", table[1], re.I | re.S)]
    required = ("kat.", "disciplína", "sč", "jméno", "příslušnost")
    if any(key not in headings for key in required):
        return []
    positions = [headings.index(key) for key in required]
    groups: dict[str, list[AthleteContext]] = {}
    seen: set[tuple[str, str]] = set()
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table[1], re.I | re.S):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)
        if len(cells) <= max(positions):
            continue
        category, discipline, bib, name, club = (_plain(cells[index]) for index in positions)
        if not _is_long_jump(discipline) or not name:
            continue
        link = re.search(r"/vysledky-atleta/\d+/(\d+)", cells[positions[3]], re.I)
        external_id = link[1] if link else ""
        identity = (category, external_id or f"{name.casefold()}|{club.casefold()}")
        if identity in seen:
            continue
        seen.add(identity)
        roster = groups.setdefault(category, [])
        number = len(roster) + 1
        roster.append(AthleteContext(external_id or f"{category}:{number}:{name}",
                                    group=_group_for_label(category), category=category,
                                    competitor_number=number, start_order=number,
                                    bib=bib, name=name, club=club, external_id=external_id))
    return [JumpRoster(f"Skok daleký · {category}", _group_for_label(category), tuple(roster))
            for category, roster in groups.items()]


def fetch_jump_rosters(event: AtletikaEvent) -> list[JumpRoster]:
    # The calendar can publish entries before a results page is available.
    try:
        results = parse_jump_rosters(_fetch(event.url))
    except HTTPError as error:
        if error.code not in {404, 410, 500} or not event.entry_path:
            raise
        results = []
    if results or not event.entry_path:
        return results
    return parse_entry_rosters(_fetch(f"{BASE_URL}{event.entry_path}"))


def _event_link(value: str) -> tuple[str, str] | None:
    candidate = value.strip()
    if re.fullmatch(r"[0-9]{1,12}", candidate):
        return candidate, ""
    parts = urlsplit(candidate)
    if parts.scheme != "https" or parts.netloc.lower() != "online.atletika.cz":
        return None
    match = re.fullmatch(r"/(vysledky|propozice/propozice|prihlasky/seznam-prihlasek(?:-akce)?)/([0-9]{1,12})/?",
                         parts.path, re.I)
    if match is None:
        return None
    return match[2], parts.path.rstrip("/") if match[1].casefold().startswith("prihlasky") else ""


def fetch_event_link(event_id: str, entry_path: str, day: date) -> tuple[AtletikaEvent, list[JumpRoster]]:
    event = AtletikaEvent(event_id, day.isoformat(), "", "", entry_path)
    if entry_path:
        html = _fetch(f"{BASE_URL}{entry_path}")
        title = re.search(r"<caption[^>]*>(.*?)</caption>", html, re.I | re.S)
        rosters = parse_entry_rosters(html)
    else:
        html = _fetch(event.url)
        title = re.search(r"</h1>.*?<h2[^>]*>(.*?)</h2>", html, re.I | re.S)
        rosters = parse_jump_rosters(html)
    return AtletikaEvent(event_id, event.date_text, _plain(title[1]) if title else "", "", entry_path), rosters


class AtletikaImportDialog(tk.Toplevel):
    """Small non-blocking chooser for today's Czech Athletics long-jump lists."""

    def __init__(self, parent: tk.Misc, language: str, day: date, on_import: Callable[[AtletikaEvent, list[JumpRoster]], None]) -> None:
        super().__init__(parent)
        configure_popup(self, parent)
        self.tr = Translator(language)
        self.day = day
        self.on_import = on_import
        self.events: list[AtletikaEvent] = []
        self.rosters: list[JumpRoster] = []
        self.title(self.tr("wizard.online.title"))
        self.geometry("760x500")
        self.minsize(620, 420)
        self.transient(parent)
        self.grab_set()
        self.status = tk.StringVar(self, value=self.tr("wizard.online.loading_events"))
        self._poll_job: str | None = None
        self._build()
        self._start(lambda: fetch_events(day), self._events_ready)

    def _build(self) -> None:
        shell = ttk.Frame(self, padding=16)
        shell.pack(fill="both", expand=True)
        ttk.Label(shell, text=self.tr("wizard.online.heading"), style="WizardCardTitle.TLabel").pack(anchor="w")
        ttk.Label(shell, textvariable=self.status, style="Muted.TLabel", wraplength=700).pack(anchor="w", pady=(4, 10))
        self.tree = ttk.Treeview(shell, columns=("date", "name", "place"), show="headings", selectmode="browse", height=13)
        for key, width in (("date", 120), ("name", 300), ("place", 260)):
            self.tree.heading(key, text=self.tr(f"wizard.online.{key}"))
            self.tree.column(key, width=width, minwidth=80, stretch=key != "date")
        self.tree.pack(fill="both", expand=True)
        direct = ttk.Frame(shell)
        direct.pack(fill="x", pady=(8, 0))
        ttk.Label(direct, text=self.tr("wizard.online.direct")).pack(side="left", padx=(0, 6))
        self.event_link = ttk.Entry(direct)
        self.event_link.pack(side="left", fill="x", expand=True)
        self.link_button = ttk.Button(direct, text=self.tr("wizard.online.load_link"), command=self._load_link, state="disabled")
        self.link_button.pack(side="right", padx=(6, 0))
        self.event_link.bind("<Return>", lambda _event: self.link_button.invoke())
        footer = ttk.Frame(shell)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(footer, text=self.tr("wizard.roster.cancel"), command=self.destroy).pack(side="right")
        self.action = ttk.Button(footer, text=self.tr("wizard.online.load_rosters"), style="Primary.TButton", command=self._load_selected, state="disabled")
        self.action.pack(side="right", padx=(0, 8))

    def _start(self, operation: Callable[[], object], callback: Callable[[object, Exception | None], None]) -> None:
        responses: Queue[tuple[object, Exception | None]] = Queue(maxsize=1)

        def worker() -> None:
            try:
                responses.put((operation(), None))
            except Exception as exc:
                responses.put((None, exc))

        def poll() -> None:
            self._poll_job = None
            try:
                result, error = responses.get_nowait()
            except Empty:
                self._poll_job = self.after(50, poll)
                return
            callback(result, error)

        Thread(target=worker, name="atletika-import", daemon=True).start()
        self._poll_job = self.after(50, poll)

    def destroy(self) -> None:
        if self._poll_job is not None:
            self.after_cancel(self._poll_job)
            self._poll_job = None
        super().destroy()

    def _events_ready(self, result: object, error: Exception | None) -> None:
        if not self.winfo_exists():
            return
        self.link_button.state(["!disabled"])
        if error:
            self.status.set(self.tr("wizard.online.offline"))
            return
        self.events = list(result or [])
        for index, event in enumerate(self.events):
            self.tree.insert("", "end", iid=str(index), values=(event.date_text, event.name, event.place))
        if not self.events:
            self.status.set(self.tr("wizard.online.none", date=self.day.isoformat()))
            return
        self.tree.selection_set("0")
        self.status.set(self.tr("wizard.online.choose_event", count=len(self.events)))
        self.action.configure(state="normal")

    def _load_selected(self) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        event = self.events[int(selection[0])]
        self.action.configure(state="disabled")
        self.link_button.state(["disabled"])
        self.status.set(self.tr("wizard.online.loading_rosters", name=event.name))
        self._start(lambda: fetch_jump_rosters(event), lambda result, error: self._rosters_ready(event, result, error))

    def _load_link(self) -> None:
        try:
            link = _event_link(self.event_link.get())
        except ValueError:
            link = None
        if link is None:
            self.status.set(self.tr("wizard.online.invalid_link"))
            return
        self.action.state(["disabled"])
        self.link_button.state(["disabled"])
        self.status.set(self.tr("wizard.online.loading_link"))
        event_id, entry = link
        day = self.day
        fallback = AtletikaEvent(event_id, day.isoformat(), "", "", entry)

        def loaded(result, error):
            event, rosters = result if result is not None else (fallback, [])
            self._rosters_ready(event, rosters, error)

        self._start(lambda: fetch_event_link(event_id, entry, day), loaded)

    def _rosters_ready(self, event: AtletikaEvent, result: object, error: Exception | None) -> None:
        if not self.winfo_exists():
            return
        self.link_button.state(["!disabled"])
        if error:
            self.status.set(self.tr("wizard.online.offline"))
            self.action.configure(state="normal" if self.events or self.rosters else "disabled")
            return
        rosters = list(result or [])
        if not rosters:
            self.status.set(self.tr("wizard.online.no_long_jump"))
            self.action.configure(state="normal" if self.events or self.rosters else "disabled")
            return
        self.rosters = rosters
        if len(self.rosters) == 1:
            self.on_import(event, self.rosters)
            self.destroy()
            return
        self.tree.delete(*self.tree.get_children())
        self.tree.configure(columns=("group", "name", "athletes"), selectmode="extended")
        for key, width in (("group", 100), ("name", 430), ("athletes", 100)):
            self.tree.heading(key, text=self.tr(f"wizard.online.{key}"))
            self.tree.column(key, width=width, minwidth=80, stretch=key == "name")
        for index, roster in enumerate(self.rosters):
            group = self.tr(f"wizard.groups.{roster.group.lower()}")
            self.tree.insert("", "end", iid=str(index), values=(group, roster.label, len(roster.athletes)))
        self.tree.selection_set(tuple(str(index) for index in range(len(self.rosters))))
        self.status.set(self.tr("wizard.online.choose_disciplines"))
        self.action.configure(text=self.tr("wizard.online.import_selected"), state="normal", command=lambda: self._import_selected(event))

    def _import_selected(self, event: AtletikaEvent) -> None:
        selected = [self.rosters[int(item)] for item in self.tree.selection()]
        if not selected:
            return
        self.on_import(event, selected)
        self.destroy()