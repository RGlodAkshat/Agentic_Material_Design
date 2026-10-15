"""Provider-grounded public research with preserved citations and query provenance."""
import re
from urllib.parse import urlsplit

from .agent_storage import identifier, now


def query_text(query):
    if not isinstance(query, str) or not 3 <= len(query.strip()) <= 1500:
        raise ValueError("Use a public research question of 3–1,500 characters")
    if re.search(r"(?i)access_token|refresh_token|client_secret|api_key|bearer\s|ya29\.", query):
        raise ValueError("Do not include credentials in research queries")
    return query.strip()


def safe_url(url):
    if not isinstance(url, str) or len(url) > 4096:
        return False
    try:
        parsed = urlsplit(url)
        return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password
    except ValueError:
        return False


def save_research(store, query, response, turn_id):
    metadata = response.get("grounding") or {}
    sources = []
    for index, chunk in enumerate(metadata.get("grounding_chunks", [])[:40]):
        web = chunk.get("web") or {}
        if safe_url(web.get("uri")):
            sources.append({"index": index, "title": str(web.get("title") or "Grounding source")[:300], "url": web["uri"],
                            "provenance": "Returned by Google Search grounding; source quality/applicability requires review"})
    supports = []
    allowed = {item["index"] for item in sources}
    for item in metadata.get("grounding_supports", [])[:60]:
        indices = [index for index in item.get("grounding_chunk_indices", []) if index in allowed]
        if indices:
            supports.append({"text": (item.get("segment") or {}).get("text", "")[:2500], "source_indices": indices})
    record = {"id": identifier(), "turn_id": turn_id, "query": query_text(query), "created_at": now(), "text": response.get("text", "")[:18000],
              "status": "grounded" if sources and supports else "sources_returned" if sources else "ungrounded",
              "sources": sources, "supports": supports, "search_queries": metadata.get("web_search_queries", [])[:20],
              "search_suggestions_html": str((metadata.get("search_entry_point") or {}).get("rendered_content") or "")[:64000],
               "tokens": response.get("tokens", 0), "finish_reason": response.get("finish_reason"), "llm": response.get("llm"),
              "scope": "Public literature research, not a calibrated material law or evidence that your specimen survives. No simulation inputs were changed."}
    if not record["text"]:
        raise RuntimeError("Research provider returned no text; no result is being presented as researched evidence")
    return store.save("research", record)


def research_summary(record):
    return {key: record[key] for key in ("id", "query", "created_at", "status", "turn_id")} | {"source_count": len(record["sources"])}
