from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QApplication

from src.models.chapter_result import ChapterResult
from src.models.pdf_document import PdfDocument
from src.services.ai_chat_service import (
    PROVIDER_GEMINI,
    PROVIDER_OLLAMA,
    PROVIDER_OPENAI,
    AiChatService,
    AiSettings,
)
from src.services.exceptions import PdfReaderError
from src.storage.chat_history_store import ChatHistoryStore
from src.storage.json_store import JsonStore
from src.storage.settings_store import SettingsStore
from src.ui.panels.help_chat_panel import HelpChatPanel, format_chat_message_html
from src.ui.panels.inspector_drawer import InspectorDrawer


class _FakeHttpResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class AiChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.chat_store = ChatHistoryStore(JsonStore(self.root / "chat.json"))
        self.settings_store = SettingsStore(JsonStore(self.root / "settings.json"))
        self.svc = AiChatService(self.chat_store, self.settings_store)
        self.doc = PdfDocument(
            document_id="doc-abc",
            file_path=self.root / "sample.pdf",
            title="Sample Book",
            page_count=5,
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_settings_persistence_and_validation(self) -> None:
        default = self.svc.get_settings()
        self.assertEqual(default.provider, PROVIDER_GEMINI)
        self.assertFalse(default.is_configured())

        ollama = AiSettings(
            provider=PROVIDER_OLLAMA,
            api_key="",
            model="llama3.2",
            base_url="http://localhost:11434",
        )
        self.assertTrue(ollama.is_configured())
        self.svc.save_settings(ollama)
        loaded = self.svc.get_settings()
        self.assertEqual(loaded.provider, PROVIDER_OLLAMA)
        self.assertEqual(loaded.model, "llama3.2")

        with self.assertRaises(PdfReaderError):
            self.svc.save_settings(AiSettings(base_url="ftp://invalid.example"))

    def test_chat_history_crud_and_deletion(self) -> None:
        m1 = self.svc.add_message(self.doc, "user", "Summarize page 1", "Page 1")
        m2 = self.svc.add_message(self.doc, "assistant", "Summary on Page 1", "Page 1")
        msgs = self.svc.get_messages(self.doc)
        self.assertEqual([m.message_id for m in msgs], [m1.message_id, m2.message_id])

        self.svc.delete_message(self.doc, m1.message_id)
        self.assertEqual([m.message_id for m in self.svc.get_messages(self.doc)], [m2.message_id])

        self.svc.clear_document_history(self.doc)
        self.assertEqual(self.svc.get_messages(self.doc), [])

    def test_context_builders_and_chapter_lookup(self) -> None:
        pages = {
            0: "Introduction to neural networks.",
            1: "Backpropagation updates weights using gradients.",
            2: "Convolutional layers extract spatial features.",
            3: "Recurrent networks process sequences.",
            4: "Conclusion and references.",
        }
        chapters = [
            ChapterResult("Ch 1: Basics", 0, 1, level=1),
            ChapterResult("Ch 2: Architectures", 2, 4, level=1),
        ]
        found = self.svc.find_chapter_for_page(3, chapters)
        self.assertIsNotNone(found)
        self.assertEqual(found.title, "Ch 2: Architectures")

        ch_ctx = self.svc.build_chapter_context(found, pages)
        self.assertIn("[Page 3]", ch_ctx)
        self.assertIn("[Page 4]", ch_ctx)

        rel_ctx, label = self.svc.build_relevant_context("gradients", "ML", 0, pages)
        self.assertIn("Backpropagation", rel_ctx)
        self.assertIn("Page", label)

        doc_ctx = self.svc.build_document_context("ML", 5, pages)
        self.assertIn("[Page 1]", doc_ctx)
        self.assertIn("[Page 5]", doc_ctx)

    def test_provider_payload_parsing_gemini_openai_ollama(self) -> None:
        with patch("urllib.request.urlopen") as mock_open:
            mock_open.return_value = _FakeHttpResponse(
                {"candidates": [{"content": {"parts": [{"text": "Gemini reply on Page 2."}]}}]}
            )
            reply = self.svc.generate_reply(
                settings=AiSettings(PROVIDER_GEMINI, "k123", "gemini-2.5-flash", "https://generativelanguage.googleapis.com/v1beta"),
                user_prompt="Explain",
                context_text="[Page 2] Hello",
                history=[],
            )
            self.assertEqual(reply, "Gemini reply on Page 2.")
            req = mock_open.call_args[0][0]
            self.assertEqual(req.get_header("X-goog-api-key"), "k123")

        with patch("urllib.request.urlopen") as mock_open:
            mock_open.return_value = _FakeHttpResponse(
                {"choices": [{"message": {"content": "OpenAI reply."}}]}
            )
            reply = self.svc.generate_reply(
                settings=AiSettings(PROVIDER_OPENAI, "sk-test", "gpt-4o-mini", "https://api.openai.com/v1"),
                user_prompt="Explain",
                context_text="[Page 1] Hi",
                history=[],
            )
            self.assertEqual(reply, "OpenAI reply.")

        with patch("urllib.request.urlopen") as mock_open:
            mock_open.return_value = _FakeHttpResponse(
                {"message": {"content": "Ollama reply."}}
            )
            reply = self.svc.generate_reply(
                settings=AiSettings(PROVIDER_OLLAMA, "", "llama3.2", "http://localhost:11434"),
                user_prompt="Explain",
                context_text="[Page 1] Hi",
                history=[],
            )
            self.assertEqual(reply, "Ollama reply.")

    def test_help_panel_links_citations_and_tabs_order(self) -> None:
        rendered = format_chat_message_html("Check **gradient** on Page 3 and p. 99.", page_count=5)
        self.assertIn("<b>gradient</b>", rendered)
        self.assertIn('<a href="page:2">Page 3</a>', rendered)
        # Out-of-range page reference should NOT be linkified
        self.assertNotIn("page:98", rendered)

        panel = HelpChatPanel()
        jumped: list[int] = []
        deleted: list[str] = []
        panel.page_reference_clicked.connect(jumped.append)
        panel.delete_message_requested.connect(deleted.append)

        panel._on_anchor_clicked(QUrl("page:2"))
        panel._on_anchor_clicked(QUrl("delete:msg-1"))
        self.assertEqual(jumped, [2])
        self.assertEqual(deleted, ["msg-1"])

        drawer = InspectorDrawer()
        tab_labels = [drawer._tabs.tabText(i) for i in range(drawer._tabs.count())]
        self.assertEqual(tab_labels, ["Search", "Chapters", "Help", "Bookmarks"])


if __name__ == "__main__":
    unittest.main()
