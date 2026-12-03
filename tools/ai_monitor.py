"""Live Ollama request diagnostics for the desktop launcher."""
import json
import logging
from datetime import datetime

from PySide6.QtCore import QObject, QSignalBlocker, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
    QPlainTextEdit, QPushButton, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from bot.ollama_trace import TEXT_FIELDS, monitor_log


_LABELS = {
    "intent_check": "Tunnistaa pyydettyä toimintoa",
    "intent_image_history": "Kuvahistoriapyyntö tunnistettu",
    "intent_fallback": "Jatkaa tavallisena keskusteluna",
    "image_history_match_error": "Kuvausten aihevertailu epäonnistui",
    "image_index_input": "Hakee indeksoitua kuvaa",
    "image_index_saved": "Kuvaus tallennettu",
    "image_index_skipped": "Liite ohitettu",
    "attachments": "Liitetiedot vastaanotettu",
    "discord_input": "Pyyntö vastaanotettu",
    "waiting_turn": "Odottaa edellistä viestiä",
    "waiting_worker": "Odottaa käsittelypaikkaa",
    "preparing": "Valmistelee pyyntöä",
    "conversation_restored": "Keskustelu palautettu",
    "model_reused": "Aiempi malli käytössä",
    "model_fallback": "Varamalli tai palvelin käytössä",
    "model_input": "Mallisyöte valmis",
    "waiting_host": "Odottaa palvelinta",
    "host_selected": "Palvelin valittu",
    "discovery_error": "Mallilistan haku epäonnistui",
    "image_error": "Kuvan valmistelu epäonnistui",
    "model_capabilities_unknown": "Mallin kykyjä ei voitu vahvistaa",
    "model_skipped": "Malli ohitettu",
    "model_attempt": "Odottaa mallin vastausta",
    "model_response": "Malli vastasi",
    "model_response_rejected": "Vastaus hylättiin",
    "model_error": "Malliyritys epäonnistui",
    "model_timeout": "Aikakatkaisu",
    "parsed_response": "Vastaus käsitelty",
    "discord_output": "Lähetetty Discordiin",
    "discord_send_error": "Lähetys epäonnistui",
    "queue_full": "Jono täynnä",
    "cancelled": "Peruttu",
    "failed": "Käsittelyvirhe",
}
_OUTCOMES = {
    "success": "Valmis", "fallback": "Lähetetty ilman mallivastausta", "send_error": "Lähetys epäonnistui",
    "image_history_empty": "Henkilön kuville ei ole kuvauksia tällä kanavalla",
    "image_history_no_match": "Tarkistetuissa kuvauksissa ei aiheosumaa",
    "image_history_model_error": "Mallilta ei saatu aihevertailua",
    "image_history_source_error": "Alkuperäisen kuvan tarkistus epäonnistui",
}
_TERMINAL = {"finished", "queue_full", "cancelled", "failed", "image_index_saved", "image_index_skipped"}
_PRIVATE_FIELDS = TEXT_FIELDS | {"style", "session_style", "channel_name", "attachments", "preview"}


class _MonitorSignal(QObject):
    received = Signal(object)


class _MonitorHandler(logging.Handler):
    def __init__(self, signal):
        super().__init__()
        self.signal = signal

    def emit(self, record):
        self.signal.received.emit(record.ollama_event)


def _label(event):
    if event["event"] == "image_history_search":
        label = f'Henkilön kuvattuja liitteitä {event["described_count"]}'
        if "unique_count" in event:
            label += f', eri kuvia {event["unique_count"]}'
        if event["keyword_count"] is None:
            return label
        terms = ", ".join(event.get("search_terms", ()))
        label += f', hakusanaosumia {event["keyword_count"]}'
        return f"{label} ({terms})" if terms else label
    if event["event"] == "image_history_compare":
        return f'Ollama arvioi kuvausten sopivuutta aiheeseen ({event["candidate_count"]} kpl)'
    if event["event"] == "image_history_selected":
        methods = {"random": "satunnainen esimerkki", "keyword": "hakusana", "semantic": "kuvauksen merkitys"}
        label = f'Kuva löytyi ({methods[event["match_type"]]})'
        return f"{label} · Sama kuva kuin edellisessä vastauksessa" if event.get("repeated") else label
    if event["event"] == "models_exhausted":
        if event["has_image"] and not event["attempts"]:
            return "Kuvamallia ei löytynyt"
        if not event["attempts"]:
            return "Käyttökelpoista tekstimallia ei löytynyt"
        return "Mallikierros päättyi ilman vastausta"
    if event["event"] == "finished":
        return _OUTCOMES[event["outcome"]]
    return _LABELS.get(event["event"], event["event"])


class AiMonitor(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI-keskustelut")
        self.resize(960, 570)
        self._requests = {}
        self._channels = QListWidget()
        self._turns = QListWidget()
        self._timeline = QPlainTextEdit(readOnly=True)
        self._details = QPlainTextEdit(readOnly=True)
        self._attachments = QListWidget()
        self._attachments.itemActivated.connect(self._open_attachment)
        self._preview = QLabel()
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._context = QLabel()
        self._context.setTextFormat(Qt.TextFormat.PlainText)
        self._context.setWordWrap(True)
        self._copy = QPushButton("Kopioi vianetsintätiedot")
        self._copy.clicked.connect(self._copy_diagnostics)
        self._copy_text = QPushButton("Kopioi vianetsintätiedot ja viestitekstit…")
        self._copy_text.clicked.connect(self._copy_with_text)
        self._channels.currentItemChanged.connect(self._refresh_turns)
        self._turns.currentItemChanged.connect(self._refresh_details)

        lists = QWidget()
        left = QVBoxLayout(lists)
        left.addWidget(QLabel("Keskustelut"))
        left.addWidget(self._channels)
        left.addWidget(QLabel("Pyynnöt"))
        left.addWidget(self._turns)
        detail = QWidget()
        right = QVBoxLayout(detail)
        right.addWidget(self._context)
        tabs = QTabWidget()
        tabs.addTab(self._timeline, "Aikajana")
        tabs.addTab(self._details, "Tekstijäljitys")
        attachment_tab = QWidget()
        attachment_layout = QVBoxLayout(attachment_tab)
        attachment_layout.addWidget(self._preview)
        attachment_layout.addWidget(self._attachments)
        self._open_attachment_button = open_attachment = QPushButton("Avaa valittu liite")
        open_attachment.setEnabled(False)
        self._attachments.currentItemChanged.connect(lambda item, previous: open_attachment.setEnabled(item is not None))
        open_attachment.clicked.connect(lambda: self._open_attachment(self._attachments.currentItem()))
        attachment_layout.addWidget(open_attachment)
        tabs.addTab(attachment_tab, "Liitteet")
        right.addWidget(tabs, 1)
        right.addWidget(self._copy)
        right.addWidget(self._copy_text)
        splitter = QSplitter()
        splitter.addWidget(lists)
        splitter.addWidget(detail)
        splitter.setSizes([325, 635])
        QHBoxLayout(self).addWidget(splitter)

        self._signal = _MonitorSignal(self)
        self._signal.received.connect(self._receive, Qt.ConnectionType.QueuedConnection)
        handler = _MonitorHandler(self._signal)
        monitor_log.addHandler(handler)
        self.destroyed.connect(lambda: monitor_log.removeHandler(handler))
        self._refresh_details()

    @Slot(object)
    def _receive(self, event):
        message_id = event["message_id"]
        if event["event"] in {"discord_input", "image_index_input"}:
            self._requests[message_id] = [event]
        elif message_id in self._requests:
            events = self._requests[message_id]
            if len(events) >= 150:
                del events[1]
            events.append(event)
        else:
            return

        if len(self._requests) > 150:
            oldest = next((key for key, events in self._requests.items()
                           if events[-1]["event"] in _TERMINAL), None)
            if oldest is not None:
                del self._requests[oldest]
        self._refresh_channels()

    @staticmethod
    def _selected(widget):
        item = widget.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    @staticmethod
    def _fill(widget, rows, selected):
        with QSignalBlocker(widget):
            widget.clear()
            for key, text in rows:
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, key)
                widget.addItem(item)
                if key == selected:
                    widget.setCurrentItem(item)
            if widget.currentRow() < 0 and widget.count():
                widget.setCurrentRow(0)

    @staticmethod
    def _open_attachment(item):
        if item is not None:
            url = QUrl(item.data(Qt.ItemDataRole.UserRole))
            if url.scheme() == "https":
                QDesktopServices.openUrl(url)

    @staticmethod
    def _group(first):
        if first["event"] == "image_index_input":
            return "image-index"
        return first["channel_id"]

    def _refresh_channels(self):
        channels = {}
        for events in reversed(self._requests.values()):
            first, latest = events[0], events[-1]
            channel = channels.setdefault(self._group(first), [first, latest, 0])
            channel[2] += latest["event"] not in _TERMINAL
        rows = []
        for channel_id, (first, latest, active) in channels.items():
            if channel_id == "image-index":
                rows.append((channel_id, f"Kuvatulkinta · {active} kesken · {_label(latest)}"))
                continue
            name = first.get("channel_name") or ("Yksityisviesti" if first["private"] else "Kanava")
            rows.append((channel_id, f"{name} · {channel_id}\n{active} kesken · {_label(latest)}"))
        self._fill(self._channels, rows, self._selected(self._channels))
        self._refresh_turns()

    def _refresh_turns(self):
        channel_id = self._selected(self._channels)
        rows = []
        for key, events in reversed(self._requests.items()):
            if self._group(events[0]) != channel_id:
                continue
            attachment = next((event["attachments"][0]["name"] for event in reversed(events)
                               if event.get("attachments")), None)
            name = attachment if channel_id == "image-index" and attachment else key
            rows.append((key, f"{name} · {_label(events[-1])}"))
        self._fill(self._turns, rows, self._selected(self._turns))
        self._refresh_details()

    def _events(self):
        return self._requests.get(self._selected(self._turns), [])

    def _refresh_details(self):
        events = self._events()
        attachment_event = next((event for event in reversed(events) if event.get("attachments")), {})
        self._fill(self._attachments, (
            (item["url"], f'{item["name"]} · {item["size"]:,} B')
            for item in attachment_event.get("attachments", ())
        ), self._selected(self._attachments))
        self._open_attachment_button.setEnabled(self._attachments.currentItem() is not None)
        preview = QPixmap()
        if attachment_event.get("preview"):
            preview.loadFromData(attachment_event["preview"])
        self._preview.setPixmap(preview)
        self._preview.setVisible(not preview.isNull())
        self._copy.setEnabled(bool(events))
        self._copy_text.setEnabled(any(TEXT_FIELDS.intersection(event) - {"system"} for event in events))
        model_input = next((event for event in events if event["event"] == "model_input"), {})
        parsed = next((event for event in events if event["event"] == "parsed_response"), {})
        delivered = bool(events and events[-1].get("outcome") == "success")
        target = (parsed.get("text_target") if delivered else None) or model_input.get("text_target")
        style = next((event.get("style") for event in reversed(events)
                      if event["event"] == "parsed_response" and event.get("style")), None)
        self._context.setText(
            f"Tekstimalli: {' / '.join(target) if target else '–'}\n"
            f"Istunto: {model_input.get('conversation_id', '–')} · Tyyliohje: {style or model_input.get('session_style') or '–'} · Muistivuorot: {model_input.get('history_turns', '–')}"
            f" · Taustaviestit: {model_input.get('recent_messages', '–')} · Henkilöt: {model_input.get('people_count', '–')}"
            if events else "AI-pyyntöjä ei ole vielä vastaanotettu."
        )
        if events and self._group(events[0]) == "image-index":
            first = events[0]
            self._context.setText(f"Kuvatulkinta · Kanava {first['channel_id']} · Viesti {first['source_message_id']}")
        lines = []
        details = []
        for event in events:
            time = datetime.fromisoformat(event["timestamp"]).astimezone().strftime("%H:%M:%S")
            data = " · ".join(str(event[key]) for key in ("host", "model", "reason", "error", "status")
                              if event.get(key) is not None)
            elapsed = f" · {event['elapsed_seconds']:.2f} s" if "elapsed_seconds" in event else ""
            lines.append(f"{time}  {_label(event)}" + (f" · {data}" if data else "") + elapsed)
            fields = {key: event[key] for key in ("user", "content", "history") if key in event}
            if fields and event["event"] in {"model_input", "model_response", "discord_output"}:
                details.append(f"{_label(event)}\n" + "\n".join(
                    value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
                    for value in fields.values()
                ))
        self._timeline.setPlainText("\n".join(lines))
        self._details.setPlainText("\n\n".join(details) or "Tekstijäljitys vaatii OLLAMA_TRACE_ENABLED=true.")

    def _copy_with_text(self):
        answer = QMessageBox.question(
            self, "Kopioi viestitekstit",
            "Kopio voi sisältää yksityisviestejä, nimiä ja mainintoja. Tarkista tiedot ennen jakamista.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._copy_diagnostics(include_text=True)

    def _copy_diagnostics(self, include_text=False):
        excluded = _PRIVATE_FIELDS - {"content", "user", "history", "search_terms"} if include_text else _PRIVATE_FIELDS
        rows = [{key: value for key, value in event.items() if key not in excluded}
                for event in self._events() if event["event"] != "attachments"]
        QApplication.clipboard().setText("\n".join(json.dumps(row, ensure_ascii=False) for row in rows))
