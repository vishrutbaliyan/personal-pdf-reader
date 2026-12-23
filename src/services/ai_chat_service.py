from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from uuid import uuid4

from src.models.chapter_result import ChapterResult
from src.models.chat_message import ChatMessage
from src.models.pdf_document import PdfDocument
from src.services.exceptions import PdfReaderError
from src.storage.chat_history_store import ChatHistoryStore
from src.storage.settings_store import SettingsStore
from src.utils.time_utils import current_timestamp


PROVIDER_GEMINI = "gemini"
PROVIDER_OPENAI = "openai"
PROVIDER_OLLAMA = "ollama"

DEFAULT_PROVIDER_CONFIG: dict[str, dict[str, str]] = {
    PROVIDER_GEMINI: {
        "label": "Google Gemini",
        "model": "gemini-2.5-flash",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
    },
    PROVIDER_OPENAI: {
        "label": "OpenAI / Compatible",
        "model": "gpt-4o-mini",
        "base_url": "https://api.openai.com/v1",
    },
    PROVIDER_OLLAMA: {
        "label": "Ollama (Local)",
        "model": "llama3.2",
        "base_url": "http://localhost:11434",
    },
}

_STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "to", "of", "and", "or",
    "in", "on", "at", "for", "with", "about", "what", "how", "why", "who", "when",
    "where", "which", "this", "that", "these", "those", "it", "its", "can", "could",
    "would", "should", "do", "does", "did", "me", "my", "please", "explain", "tell",
    "summarize", "summary", "page", "pages", "chapter", "document", "book", "pdf",
}

_SYSTEM_INSTRUCTION = (
    "You are LOOkiN Help, a concise, accurate reading assistant inside a PDF and document reader. "
    "Answer based ONLY on the provided document excerpts whenever possible. "
    "Always cite page numbers using the format 'Page N' (for example: 'Page 12') so the reader can click to jump there. "
    "If the provided excerpts do not contain the answer, say so clearly instead of guessing. "
    "Format responses cleanly using short paragraphs, bullet points, and bold key terms."
)


@dataclass(frozen=True)
class AiSettings:
    provider: str = PROVIDER_GEMINI
    api_key: str = ""
    model: str = "gemini-2.5-flash"
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    @classmethod
    def from_dict(cls, data: dict[str, object] | None) -> "AiSettings":
        if not isinstance(data, dict):
            return cls()
        provider = str(data.get("provider", PROVIDER_GEMINI) or PROVIDER_GEMINI).lower()
        if provider not in DEFAULT_PROVIDER_CONFIG:
            provider = PROVIDER_GEMINI
        defaults = DEFAULT_PROVIDER_CONFIG[provider]
        model = str(data.get("model", defaults["model"]) or defaults["model"]).strip()
        base_url = str(data.get("base_url", defaults["base_url"]) or defaults["base_url"]).strip().rstrip("/")
        api_key = str(data.get("api_key", "") or "").strip()
        return cls(provider=provider, api_key=api_key, model=model, base_url=base_url)

    def to_dict(self) -> dict[str, str]:
        return {
            "provider": self.provider,
            "api_key": self.api_key,
            "model": self.model,
            "base_url": self.base_url,
        }

    def provider_label(self) -> str:
        return DEFAULT_PROVIDER_CONFIG.get(self.provider, DEFAULT_PROVIDER_CONFIG[PROVIDER_GEMINI])["label"]

    def requires_api_key(self) -> bool:
        return self.provider != PROVIDER_OLLAMA

    def is_configured(self) -> bool:
        if not self.model or not self.base_url:
            return False
        if self.requires_api_key() and not self.api_key:
            return False
        return True


class AiChatService:
    """Handles AI settings, grounded document context extraction, chat history, and HTTP calls."""

    SETTINGS_KEY = "ai_settings"
    MAX_HISTORY_TURNS = 8

    def __init__(
        self,
        chat_store: ChatHistoryStore | None = None,
        settings_store: SettingsStore | None = None,
    ) -> None:
        self._chat_store = chat_store or ChatHistoryStore()
        self._settings_store = settings_store or SettingsStore()

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def get_settings(self) -> AiSettings:
        raw = self._settings_store.get(self.SETTINGS_KEY, None)
        return AiSettings.from_dict(raw if isinstance(raw, dict) else None)

    def save_settings(self, settings: AiSettings) -> None:
        self._validate_base_url(settings.base_url)
        self._settings_store.set(self.SETTINGS_KEY, settings.to_dict())

    # ------------------------------------------------------------------
    # Chat history (on-demand deletion supported)
    # ------------------------------------------------------------------

    def get_messages(self, document: PdfDocument | None) -> list[ChatMessage]:
        if document is None:
            return []
        return self._chat_store.get_messages(document.document_id)

    def add_message(
        self,
        document: PdfDocument,
        role: str,
        content: str,
        context_label: str = "",
    ) -> ChatMessage:
        message = ChatMessage(
            message_id=str(uuid4()),
            document_id=document.document_id,
            role=role,
            content=content.strip(),
            created_at=current_timestamp(),
            context_label=context_label,
        )
        self._chat_store.add_message(message)
        return message

    def delete_message(self, document: PdfDocument | None, message_id: str) -> None:
        if document is None:
            return
        self._chat_store.delete_message(document.document_id, message_id)

    def clear_document_history(self, document: PdfDocument | None) -> None:
        if document is None:
            return
        self._chat_store.delete_document_history(document.document_id)

    def delete_history_for_document(self, document_id: str) -> None:
        self._chat_store.delete_document_history(document_id)

    def clear_all_history(self) -> None:
        self._chat_store.clear_all_history()

    # ------------------------------------------------------------------
    # Grounded context builders
    # ------------------------------------------------------------------

    def build_page_context(self, page_index: int, page_text: str, max_chars: int = 16000) -> str:
        cleaned = page_text.strip()
        if not cleaned:
            return f"[Page {page_index + 1}]\n(No extractable text found on this page — it may be scanned or image-only.)"
        if len(cleaned) > max_chars:
            cleaned = cleaned[:max_chars] + "\n...[truncated]..."
        return f"[Page {page_index + 1}]\n{cleaned}"

    def build_chapter_context(
        self,
        chapter: ChapterResult,
        all_page_text: dict[int, str],
        max_chars: int = 24000,
    ) -> str:
        chunks: list[str] = [f"Chapter: {chapter.title} ({chapter.page_range_label()})"]
        total_len = len(chunks[0])
        truncated = False
        for page_index in range(chapter.start_page_index, chapter.end_page_index + 1):
            text = (all_page_text.get(page_index) or "").strip()
            if not text:
                continue
            block = f"\n\n[Page {page_index + 1}]\n{text}"
            if total_len + len(block) > max_chars:
                remaining = max(0, max_chars - total_len)
                if remaining > 120:
                    chunks.append(block[:remaining])
                truncated = True
                break
            chunks.append(block)
            total_len += len(block)
        if truncated:
            chunks.append("\n\n[Note: Chapter excerpt was truncated to fit context limit.]")
        return "".join(chunks)

    def build_document_context(
        self,
        title: str,
        total_pages: int,
        all_page_text: dict[int, str],
        max_chars: int = 28000,
    ) -> str:
        non_empty_indices = [
            idx for idx in range(total_pages) if (all_page_text.get(idx) or "").strip()
        ]
        if not non_empty_indices:
            return f"Document: {title} ({total_pages} pages)\n(No extractable text found in this document.)"

        full_len = sum(len(all_page_text[idx]) + 20 for idx in non_empty_indices)
        if full_len <= max_chars:
            selected = non_empty_indices
            note = ""
        else:
            # Sample evenly across the document so long books are represented end-to-end.
            sample_count = min(len(non_empty_indices), max(8, max_chars // 1400))
            step = (len(non_empty_indices) - 1) / max(1, sample_count - 1)
            selected = sorted({non_empty_indices[round(i * step)] for i in range(sample_count)})
            note = (
                f"\n[Note: Sampled {len(selected)} of {total_pages} pages evenly across the document "
                "to fit the AI context window.]"
            )

        per_page_cap = max(600, max_chars // max(1, len(selected)))
        parts = [f"Document: {title} ({total_pages} pages){note}"]
        used = len(parts[0])
        for idx in selected:
            snippet = (all_page_text.get(idx) or "").strip()
            if len(snippet) > per_page_cap:
                snippet = snippet[:per_page_cap] + " ..."
            block = f"\n\n[Page {idx + 1}]\n{snippet}"
            if used + len(block) > max_chars + 1000:
                break
            parts.append(block)
            used += len(block)
        return "".join(parts)

    def build_relevant_context(
        self,
        question: str,
        title: str,
        current_page_index: int,
        all_page_text: dict[int, str],
        max_chars: int = 18000,
    ) -> tuple[str, str]:
        """Select the current page plus top keyword-matching pages for grounded Q&A."""
        keywords = self._extract_keywords(question)
        scored: list[tuple[float, int]] = []
        for page_index, text in all_page_text.items():
            if not text or not text.strip():
                continue
            lowered = text.lower()
            score = 0.0
            for kw in keywords:
                count = lowered.count(kw)
                if count > 0:
                    score += min(count, 6) * 2.0 + 3.0
            if page_index == current_page_index:
                score += 4.0
            if score > 0:
                scored.append((score, page_index))

        if not scored and (all_page_text.get(current_page_index) or "").strip():
            selected = [current_page_index]
        else:
            scored.sort(key=lambda item: (-item[0], item[1]))
            selected = [idx for _, idx in scored[:8]]
            if current_page_index not in selected and (all_page_text.get(current_page_index) or "").strip():
                selected.insert(0, current_page_index)
            selected = sorted(set(selected))

        if not selected:
            return self.build_page_context(current_page_index, all_page_text.get(current_page_index, "")), f"Page {current_page_index + 1}"

        parts = [f"Document: {title} (Current page: Page {current_page_index + 1})"]
        used = len(parts[0])
        included_pages: list[int] = []
        for idx in selected:
            text = (all_page_text.get(idx) or "").strip()
            if not text:
                continue
            cap = min(len(text), 4000)
            block = f"\n\n[Page {idx + 1}]\n{text[:cap]}"
            if used + len(block) > max_chars and included_pages:
                break
            parts.append(block)
            used += len(block)
            included_pages.append(idx + 1)

        if len(included_pages) == 1:
            label = f"Page {included_pages[0]}"
        elif included_pages:
            label = "Pages " + ", ".join(str(p) for p in included_pages[:4])
            if len(included_pages) > 4:
                label += "…"
        else:
            label = f"Page {current_page_index + 1}"
        return "".join(parts), label

    def find_chapter_for_page(self, page_index: int, chapters: list[ChapterResult]) -> ChapterResult | None:
        matches = [
            ch for ch in chapters if ch.start_page_index <= page_index <= ch.end_page_index
        ]
        if not matches:
            return None
        # Prefer the deepest/most specific chapter covering the current page.
        return max(matches, key=lambda ch: (ch.level, -(ch.end_page_index - ch.start_page_index)))

    # ------------------------------------------------------------------
    # Provider requests
    # ------------------------------------------------------------------

    def generate_reply(
        self,
        *,
        settings: AiSettings,
        user_prompt: str,
        context_text: str,
        history: list[ChatMessage],
        timeout: int = 90,
    ) -> str:
        self._validate_base_url(settings.base_url)
        if not settings.model.strip():
            raise PdfReaderError("Please configure an AI model name in Help → Settings.")
        if settings.requires_api_key() and not settings.api_key:
            raise PdfReaderError(
                f"Please enter your {settings.provider_label()} API key in Help → Settings."
            )

        trimmed_history = history[-self.MAX_HISTORY_TURNS :]
        augmented_prompt = (
            "Use the document excerpts below to help the user.\n\n"
            f"--- DOCUMENT CONTEXT ---\n{context_text}\n--- END CONTEXT ---\n\n"
            f"User request: {user_prompt}"
        )

        if settings.provider == PROVIDER_GEMINI:
            return self._call_gemini(settings, trimmed_history, augmented_prompt, timeout)
        if settings.provider == PROVIDER_OPENAI:
            return self._call_openai(settings, trimmed_history, augmented_prompt, timeout)
        if settings.provider == PROVIDER_OLLAMA:
            return self._call_ollama(settings, trimmed_history, augmented_prompt, timeout)
        raise PdfReaderError(f"Unsupported AI provider: {settings.provider}")

    def _call_gemini(
        self,
        settings: AiSettings,
        history: list[ChatMessage],
        prompt: str,
        timeout: int,
    ) -> str:
        model_id = urllib.parse.quote(settings.model.strip(), safe="")
        url = f"{settings.base_url.rstrip('/')}/models/{model_id}:generateContent"
        contents: list[dict[str, object]] = []
        for msg in history:
            role = "model" if msg.role == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": msg.content}]})
        contents.append({"role": "user", "parts": [{"text": prompt}]})

        payload = {
            "systemInstruction": {"parts": [{"text": _SYSTEM_INSTRUCTION}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.3},
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": settings.api_key,
        }
        data = self._post_json(url, payload, headers, timeout, "Google Gemini")
        candidates = data.get("candidates")
        if isinstance(candidates, list) and candidates:
            content = candidates[0].get("content", {})
            parts = content.get("parts", [])
            texts = [str(p.get("text", "")) for p in parts if isinstance(p, dict) and p.get("text")]
            if texts:
                return "\n".join(texts).strip()
        raise PdfReaderError("Gemini returned an empty response. Try rephrasing your question.")

    def _call_openai(
        self,
        settings: AiSettings,
        history: list[ChatMessage],
        prompt: str,
        timeout: int,
    ) -> str:
        url = f"{settings.base_url.rstrip('/')}/chat/completions"
        messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_INSTRUCTION}]
        for msg in history:
            messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": settings.model.strip(),
            "messages": messages,
            "temperature": 0.3,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.api_key}",
        }
        data = self._post_json(url, payload, headers, timeout, settings.provider_label())
        choices = data.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message", {})
            text = str(message.get("content", "") or "").strip()
            if text:
                return text
        raise PdfReaderError("The AI provider returned an empty response.")

    def _call_ollama(
        self,
        settings: AiSettings,
        history: list[ChatMessage],
        prompt: str,
        timeout: int,
    ) -> str:
        url = f"{settings.base_url.rstrip('/')}/api/chat"
        messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_INSTRUCTION}]
        for msg in history:
            messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": settings.model.strip(),
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.3},
        }
        headers = {"Content-Type": "application/json"}
        data = self._post_json(url, payload, headers, timeout, "Ollama")
        message = data.get("message", {})
        if isinstance(message, dict):
            text = str(message.get("content", "") or "").strip()
            if text:
                return text
        raise PdfReaderError("Ollama returned an empty response. Make sure the selected model is pulled.")

    def _post_json(
        self,
        url: str,
        payload: dict[str, object],
        headers: dict[str, str],
        timeout: int,
        provider_label: str,
    ) -> dict[str, object]:
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw_text = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            error_detail = self._extract_http_error(exc)
            if exc.code in (401, 403):
                raise PdfReaderError(
                    f"{provider_label} rejected the API key ({exc.code}). Check Help → Settings. {error_detail}".strip()
                ) from exc
            if exc.code == 404:
                raise PdfReaderError(
                    f"{provider_label} endpoint or model not found (404). Check model name & URL in Help → Settings. {error_detail}".strip()
                ) from exc
            if exc.code == 429:
                raise PdfReaderError(
                    f"{provider_label} rate limit reached (429). Wait a moment and try again. {error_detail}".strip()
                ) from exc
            raise PdfReaderError(f"{provider_label} error ({exc.code}): {error_detail or exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise PdfReaderError(
                f"Could not reach {provider_label}. Check your internet connection or Base URL in Help → Settings ({exc.reason})."
            ) from exc
        except TimeoutError as exc:
            raise PdfReaderError(f"{provider_label} timed out after {timeout}s. Try again.") from exc

        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise PdfReaderError(f"{provider_label} returned invalid JSON.") from exc
        if not isinstance(parsed, dict):
            raise PdfReaderError(f"{provider_label} returned an unexpected response format.")
        return parsed

    def _extract_http_error(self, exc: urllib.error.HTTPError) -> str:
        try:
            raw = exc.read().decode("utf-8", errors="ignore")
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                err = parsed.get("error")
                if isinstance(err, dict):
                    return str(err.get("message", "") or "").strip()
                if isinstance(err, str):
                    return err.strip()
        except Exception:
            pass
        return ""

    def _extract_keywords(self, text: str) -> list[str]:
        tokens = re.findall(r"[a-zA-Z0-9]{3,}", text.lower())
        seen: set[str] = set()
        result: list[str] = []
        for token in tokens:
            if token in _STOP_WORDS or token in seen:
                continue
            seen.add(token)
            result.append(token)
        return result[:12]

    def _validate_base_url(self, base_url: str) -> None:
        parsed = urllib.parse.urlparse(base_url.strip())
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise PdfReaderError("Base URL must start with http:// or https://")
