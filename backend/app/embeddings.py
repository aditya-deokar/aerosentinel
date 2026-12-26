from __future__ import annotations

import hashlib
import logging
import math
import re
from typing import Any, Iterable

import numpy as np

from app.config import settings
from app.schemas import DetectedObject

logger = logging.getLogger(__name__)
_GEMINI_CLIENTS: dict[str, Any] = {}

FALLBACK_DIM = 128

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Security-domain synonym groups improve semantic recall in offline fallback mode
# (e.g., "pickup truck" matches "Ford F150", "waiting too long" matches "loitering").
_SYNONYM_GROUPS: dict[str, tuple[str, ...]] = {
    "syn_vehicle": ("vehicle", "truck", "pickup", "f150", "ford", "van", "suv", "car", "automobile"),
    "syn_person": ("person", "people", "human", "individual", "man", "woman", "stranger", "intruder", "trespasser", "gardener", "driver"),
    "syn_after_hours": ("night", "midnight", "late", "dark", "nocturnal", "after", "hours", "00", "23", "01", "02", "03", "04"),
    "syn_loitering": ("loitering", "loiter", "pacing", "waiting", "lingering", "hanging", "standing", "stationary", "suspicious", "circling"),
    "syn_unattended": ("bag", "backpack", "package", "parcel", "suitcase", "luggage", "unattended", "abandoned", "left"),
    "syn_crowd": ("crowd", "group", "gathering", "gathered", "several", "multiple", "five", "four", "six"),
    "syn_restricted": ("restricted", "warehouse", "forbidden", "breach", "unauthorized", "trespass", "perimeter", "no-go"),
    "syn_gate": ("gate", "entrance", "entry", "driveway", "access", "front"),
    "syn_garage": ("garage", "parking", "parked", "driveway", "bay"),
    "syn_dock": ("dock", "pad", "charging", "launch", "landing", "rth", "home"),
    "syn_telemetry": ("battery", "low", "drain", "power", "signal", "dropout", "dropped", "stale", "telemetry", "gap", "offline", "link", "anomaly"),
    "syn_delivery": ("delivery", "deliver", "parcel", "courier", "drop", "van"),
    "syn_repeat": ("repeat", "returned", "returning", "again", "twice", "second", "visit"),
    "syn_enter": ("enter", "entered", "entering", "arrived", "arriving", "inbound"),
    "syn_exit": ("exit", "exited", "exiting", "left", "leaving", "depart", "departed", "outbound"),
}

_WORD_TO_GROUPS: dict[str, list[str]] = {}
for _group, _words in _SYNONYM_GROUPS.items():
    for _w in _words:
        _WORD_TO_GROUPS.setdefault(_w, []).append(_group)


def _stable_bucket(token: str, dim: int = FALLBACK_DIM) -> tuple[int, float]:
    """Deterministic feature hashing via BLAKE2b (stable across processes)."""
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % dim
    sign = 1.0 if ((val >> 32) & 1) == 0 else -1.0
    return idx, sign


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def embed_text_fallback(text: str, dim: int = FALLBACK_DIM) -> list[float]:
    """Deterministic normalized bag-of-tokens + char-ngram + synonym vector."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = _tokenize(text)
    if not tokens:
        return vec.tolist()

    for tok in tokens:
        idx, sign = _stable_bucket(f"w:{tok}", dim)
        vec[idx] += sign * 1.5

        # Boost canonical security synonym groups so paraphrased queries match
        for grp in _WORD_TO_GROUPS.get(tok, ()):
            g_idx, g_sign = _stable_bucket(grp, dim)
            vec[g_idx] += g_sign * 2.2

        # Light character 3-grams handle plurals / slight variations (loiter <-> loitering)
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                tri = tok[i : i + 3]
                t_idx, t_sign = _stable_bucket(f"c:{tri}", dim)
                vec[t_idx] += t_sign * 0.35

    norm = float(np.linalg.norm(vec))
    if norm > 0.0:
        vec /= norm
    return [round(float(x), 6) for x in vec.tolist()]


def _get_gemini_client() -> Any:
    api_key = settings.gemini_api_key.strip()
    client = _GEMINI_CLIENTS.get(api_key)
    if client is None:
        from google import genai  # local import keeps fallback lightweight

        client = genai.Client(api_key=api_key)
        _GEMINI_CLIENTS[api_key] = client
    return client


def _embed_with_gemini(text: str) -> list[float] | None:
    if not settings.gemini_configured or settings.llm_mode == "fallback":
        return None
    try:
        client = _get_gemini_client()
        response = client.models.embed_content(
            model="text-embedding-004",
            contents=text,
        )
        embeddings = getattr(response, "embeddings", None)
        if not embeddings:
            return None
        values = list(embeddings[0].values)
        arr = np.asarray(values, dtype=np.float32)
        norm = float(np.linalg.norm(arr))
        if norm > 0.0:
            arr /= norm
        return arr.tolist()
    except Exception as exc:
        logger.warning("Gemini embedding failed; falling back to local hash vector: %s", exc)
        return None


def embed_text(text: str, *, force_fallback: bool = False) -> tuple[list[float], str]:
    """Embed text using Gemini API when configured, otherwise deterministic fallback.

    Returns (normalized_vector, model_tag).
    """
    if not force_fallback:
        gem = _embed_with_gemini(text)
        if gem is not None:
            return gem, "gemini:text-embedding-004"
    return embed_text_fallback(text), f"fallback:synonym-hash-{FALLBACK_DIM}"


def cosine_similarity(vec_a: Iterable[float], vec_b: Iterable[float]) -> float:
    a = np.asarray(list(vec_a), dtype=np.float32)
    b = np.asarray(list(vec_b), dtype=np.float32)
    if a.size == 0 or b.size == 0 or a.size != b.size:
        return 0.0
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0 or math.isnan(denom):
        return 0.0
    return float(np.dot(a, b) / denom)


def build_searchable_text(
    *,
    frame_id: str,
    zone: str,
    activity: str,
    description: str,
    summary_line: str,
    objects: list[DetectedObject],
    timestamp_str: str = "",
    telemetry_stale: bool = False,
    battery_pct: float | None = None,
    low_battery_threshold_pct: float | None = None,
) -> str:
    """Build normalized text indexed in both FTS5 and dense vector embeddings."""
    obj_parts: list[str] = []
    for obj in objects:
        bits = [p for p in (obj.color, obj.make_model, obj.object_type) if p]
        label = " ".join(bits)
        if obj.count > 1:
            obj_parts.append(f"{obj.count} {label}")
        else:
            obj_parts.append(label)

    bat_threshold = (
        settings.low_battery_threshold_pct
        if low_battery_threshold_pct is None
        else low_battery_threshold_pct
    )
    extras: list[str] = []
    if telemetry_stale:
        extras.append("telemetry stale signal dropout gap")
    if battery_pct is not None and battery_pct < bat_threshold:
        extras.append(f"low battery {battery_pct:.0f}%")

    parts = [
        frame_id,
        timestamp_str,
        zone.replace("_", " "),
        activity.replace("_", " "),
        summary_line,
        description,
        " ".join(obj_parts),
        " ".join(extras),
    ]
    return " | ".join(p.strip() for p in parts if p and p.strip())
