from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Literal

from app.agent.prompts import (
    ALERT_ENRICHMENT_PROMPT,
    OBSERVATION_PROMPT_V2,
    PURE_LLM_ALERT_PROMPT,
)
from app.config import PROJECT_ROOT, Settings, settings as default_settings
from app.rules import RuleMatch
from app.schemas import (
    DetectedObject,
    EntityRecord,
    FrameInput,
    StructuredObservation,
    TelemetryPacket,
)

COLORS = ("blue", "white", "black", "red", "silver", "gray", "grey", "green", "dark", "yellow")
WORD_NUMBERS = {
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

logger = logging.getLogger(__name__)

_NEGATED_RE = re.compile(
    r"\b(?:no|zero|without|clear of)\s+(?:[a-z0-9\-]+\s+){0,4}"
    r"(?:people|person|pedestrians?|vehicles?|cars?|sedans?|trucks?|vans?|suvs?|ford\s+f-?150|f-?150|"
    r"backpacks?|suitcases?|packages?|parcels?|bags?|anomalies|objects?)\b"
    r"|\bempty\s+(?:[a-z0-9\-]+\s+){0,2}(?:driveway|gate|garage|perimeter|yard|lot|courtyard|area|zone)\b",
    re.IGNORECASE,
)
_EXIT_LEFT_RE = re.compile(r"\bleft\s+the\s+(?:property|driveway|gate|garage|premises|lot)\b")
_WORD_RE_CACHE: dict[str, re.Pattern[str]] = {}


def _has_word(text_lower: str, term: str) -> bool:
    pat = _WORD_RE_CACHE.get(term)
    if pat is None:
        pat = re.compile(rf"\b{re.escape(term)}\b")
        _WORD_RE_CACHE[term] = pat
    return pat.search(text_lower) is not None


def _strip_negations(text: str) -> str:
    return _NEGATED_RE.sub(" ", text)


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _detect_activity(desc_lower: str) -> str:
    if (
        "dropout" in desc_lower
        or ("signal" in desc_lower and "stale" in desc_lower)
        or "delayed past" in desc_lower
    ):
        return "dropout"
    if "return-to-home" in desc_lower or ("returning" in desc_lower and "battery" in desc_lower):
        return "returning_home"
    if (
        re.search(r"\bcharging\b(?!\s+(?:box|dock|pad|station))", desc_lower)
        or "recharge" in desc_lower
        or "landed on dock" in desc_lower
    ):
        return "charging"
    if "loitering" in desc_lower or "pacing" in desc_lower or "lingering" in desc_lower:
        return "loitering"
    if "inside the restricted" in desc_lower or "breached" in desc_lower or "restricted warehouse" in desc_lower:
        return "breach"
    if "unattended" in desc_lower or "abandoned" in desc_lower or "left sitting" in desc_lower:
        return "unattended"
    if "gathered" in desc_lower or "crowd" in desc_lower or "group of" in desc_lower:
        return "gathering"
    if "entering" in desc_lower or "entered" in desc_lower or "returned" in desc_lower:
        return "entering"
    if (
        "exited" in desc_lower
        or "leaving" in desc_lower
        or "departing" in desc_lower
        or "departed" in desc_lower
        or _EXIT_LEFT_RE.search(desc_lower)
    ):
        return "exiting"
    if "parked" in desc_lower:
        return "parked"
    if "walking" in desc_lower or "continuing north" in desc_lower:
        return "walking"
    return "clear"


def _detect_zone_from_text(desc_lower: str, zone_hint: str | None) -> str:
    if zone_hint:
        return zone_hint
    if "warehouse" in desc_lower:
        return "warehouse_restricted"
    if "garage" in desc_lower or "driveway" in desc_lower:
        return "garage"
    if "main gate" in desc_lower or "keypad" in desc_lower:
        return "main_gate"
    if "dock" in desc_lower:
        return "dock_pad"
    return "perimeter_fence"


def _find_color_before(text_lower: str, keyword: str) -> str | None:
    pattern = re.compile(rf"\b({'|'.join(COLORS)})\s+(?:[a-z0-9\-]+\s+){{0,2}}{re.escape(keyword)}\b")
    m = pattern.search(text_lower)
    return m.group(1) if m else None


def _parse_count_before(text_lower: str, keyword: str) -> int:
    m_digit = re.search(rf"\b(\d+)\s+{re.escape(keyword)}\b", text_lower)
    if m_digit:
        return max(1, int(m_digit.group(1)))
    m_word = re.search(rf"\b({'|'.join(WORD_NUMBERS.keys())})\s+{re.escape(keyword)}\b", text_lower)
    if m_word:
        return WORD_NUMBERS[m_word.group(1)]
    return 1


def _build_summary_line(frame: FrameInput, objects: list[DetectedObject], zone: str, activity: str) -> str:
    time_str = frame.timestamp.strftime("%H:%M")
    zone_str = zone.replace("_", " ")
    if objects:
        lead = objects[0]
        parts: list[str] = []
        if lead.color:
            parts.append(lead.color.title())
        if lead.make_model:
            parts.append(lead.make_model)
        else:
            parts.append(lead.object_type.replace("_", " ").title())
        label = " ".join(parts)
        if lead.count > 1:
            label = f"{lead.count} {lead.object_type}s"
        return f"{label} ({activity.replace('_', ' ')}) at {zone_str}, {time_str}."
    # Concise factual headline for objectless frames (avoids duplicating description verbatim)
    activity_headlines = {
        "dropout": f"Telemetry signal dropout at {zone_str}, {time_str}.",
        "returning_home": f"Low-battery return to {zone_str}, {time_str}.",
        "charging": f"Drone charging at {zone_str}, {time_str}.",
        "clear": f"Clear sweep at {zone_str}, {time_str}.",
    }
    if activity in activity_headlines:
        return activity_headlines[activity]
    act_str = activity.replace("_", " ").capitalize()
    return f"{act_str} at {zone_str}, {time_str}."


def fallback_extract_observation(frame: FrameInput) -> StructuredObservation:
    """Deterministic zero-key extractor preserving CV/scenario hints and negation safety."""
    desc_lower = frame.description.lower()
    zone = _detect_zone_from_text(desc_lower, frame.zone_hint)
    activity = _detect_activity(desc_lower)

    if frame.detected_objects_hint:
        objects = list(frame.detected_objects_hint)
    else:
        positive_text = _strip_negations(desc_lower)
        objects = []
        # Vehicles (word-boundary matching prevents "carrying" -> "car", "canvas" -> "van")
        if _has_word(positive_text, "ford f150") or _has_word(positive_text, "f-150") or _has_word(positive_text, "f150"):
            objects.append(
                DetectedObject(
                    object_type="truck",
                    color=_find_color_before(positive_text, "ford")
                    or _find_color_before(positive_text, "f150")
                    or _find_color_before(positive_text, "f-150"),
                    make_model="Ford F150",
                    count=1,
                    confidence=0.92,
                )
            )
        elif _has_word(positive_text, "truck"):
            objects.append(
                DetectedObject(
                    object_type="truck",
                    color=_find_color_before(positive_text, "truck"),
                    count=1,
                    confidence=0.85,
                )
            )
        elif _has_word(positive_text, "van"):
            objects.append(
                DetectedObject(
                    object_type="van",
                    color=_find_color_before(positive_text, "van"),
                    count=1,
                    confidence=0.85,
                    whitelisted=_has_word(positive_text, "delivery"),
                )
            )
        elif _has_word(positive_text, "sedan") or _has_word(positive_text, "car"):
            kw = "sedan" if _has_word(positive_text, "sedan") else "car"
            objects.append(
                DetectedObject(
                    object_type="car",
                    color=_find_color_before(positive_text, kw),
                    count=1,
                    confidence=0.85,
                )
            )

        # People
        if any(
            _has_word(positive_text, tok)
            for tok in ("people", "person", "gardener", "courier", "intruder", "crowd")
        ) or "group of" in positive_text:
            count = 1
            for kw in ("people", "person"):
                c = _parse_count_before(positive_text, kw)
                if c > count:
                    count = c
            objects.append(
                DetectedObject(
                    object_type="person",
                    count=count,
                    confidence=0.88,
                    whitelisted=(
                        _has_word(positive_text, "gardener") or _has_word(positive_text, "courier")
                    ),
                )
            )

        # Bags / packages (word-boundary avoids "garbage" -> "bag")
        for bag_kw in ("backpack", "suitcase", "package", "parcel", "bag"):
            if _has_word(positive_text, bag_kw):
                objects.append(
                    DetectedObject(
                        object_type=bag_kw,
                        color=_find_color_before(positive_text, bag_kw),
                        count=1,
                        confidence=0.86,
                    )
                )
                break

    risk_hint = None
    if activity in ("loitering", "breach"):
        risk_hint = "high_suspicion"
    elif activity in ("unattended", "gathering"):
        risk_hint = "moderate_suspicion"
    elif activity in ("returning_home", "dropout"):
        risk_hint = "drone_health"

    summary_line = _build_summary_line(frame, objects, zone, activity)
    return StructuredObservation(
        summary_line=summary_line,
        objects=objects,
        activity=activity,
        zone=zone,
        risk_hint=risk_hint,
        extraction_source="cv_plus_llm" if frame.source == "video_frame" and frame.detected_objects_hint else "fallback",
    )


def compact_telemetry_str(telemetry: TelemetryPacket | None, stale: bool = False) -> str:
    if telemetry is None:
        return "none (stale)"
    tag = " STALE" if stale else ""
    return (
        f"alt={telemetry.altitude_m:.1f}m spd={telemetry.speed_ms:.1f}m/s "
        f"hdg={telemetry.heading_deg:.0f}deg bat={telemetry.battery_pct:.0f}% "
        f"status={telemetry.flight_status}/{telemetry.dock_status}{tag}"
    )


AERIAL_FRAMES_ROOT = (PROJECT_ROOT / "frontend" / "public" / "aerial_frames").resolve()


def _load_local_frame_bytes(image_url: str | None) -> tuple[bytes, str] | None:
    """Safely resolve local aerial JPEG bytes for multimodal Gemini Vision calls.

    Rejects any path traversal outside frontend/public/aerial_frames/.
    """
    if not image_url or not image_url.startswith("/aerial_frames/"):
        return None
    rel = image_url.removeprefix("/aerial_frames/").strip()
    if not rel or ".." in rel or "/" in rel or "\\" in rel:
        return None
    candidate = (AERIAL_FRAMES_ROOT / rel).resolve()
    try:
        candidate.relative_to(AERIAL_FRAMES_ROOT)
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    mime = "image/png" if candidate.suffix.lower() == ".png" else "image/jpeg"
    return candidate.read_bytes(), mime


class LLMClient:
    """Gemini Flash JSON client with automatic deterministic fallback & telemetry metrics."""

    def __init__(self, cfg: Settings | None = None) -> None:
        self.cfg = cfg or default_settings
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is None and self.cfg.gemini_configured:
            from google import genai

            self._client = genai.Client(api_key=self.cfg.gemini_api_key)
        return self._client

    def _should_use_live(self, mode_override: str | None) -> bool:
        effective = mode_override or self.cfg.llm_mode
        return effective in ("live", "hybrid") and self.cfg.gemini_configured

    def _generate_json(
        self, prompt: str, *, image_payload: tuple[bytes, str] | None = None
    ) -> tuple[dict[str, Any], float, int]:
        from google.genai import types

        t0 = time.perf_counter()
        client = self._get_client()
        contents: Any = (
            [
                types.Part.from_bytes(data=image_payload[0], mime_type=image_payload[1]),
                prompt,
            ]
            if image_payload is not None
            else prompt
        )
        resp = client.models.generate_content(
            model=self.cfg.gemini_model,
            contents=contents,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        latency_ms = (time.perf_counter() - t0) * 1000.0
        raw_text = resp.text or "{}"
        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict):
            raise ValueError(f"Expected JSON object from Gemini, got {type(parsed).__name__}")
        tokens = _estimate_tokens(prompt) + _estimate_tokens(raw_text)
        return parsed, latency_ms, tokens

    def extract_observation(
        self,
        frame: FrameInput,
        telemetry: TelemetryPacket | None = None,
        telemetry_stale: bool = False,
        *,
        mode_override: Literal["live", "fallback", "hybrid"] | None = None,
    ) -> tuple[StructuredObservation, dict[str, Any]]:
        t0 = time.perf_counter()
        image_payload = _load_local_frame_bytes(frame.image_url)
        has_image = image_payload is not None
        if self._should_use_live(mode_override):
            try:
                cv_hints = json.dumps([o.model_dump() for o in frame.detected_objects_hint])
                prompt = OBSERVATION_PROMPT_V2.format(
                    timestamp=frame.timestamp.isoformat(),
                    zone_hint=frame.zone_hint or "unknown",
                    description=frame.description,
                    telemetry_compact=compact_telemetry_str(telemetry, telemetry_stale),
                    cv_hints=cv_hints if frame.detected_objects_hint else "none",
                )
                parsed, latency_ms, tokens = self._generate_json(
                    prompt, image_payload=image_payload
                )
                objs = (
                    list(frame.detected_objects_hint)
                    if frame.detected_objects_hint
                    else [DetectedObject(**o) for o in parsed.get("objects", [])]
                )
                obs = StructuredObservation(
                    summary_line=str(parsed.get("summary_line") or frame.description),
                    objects=objs,
                    activity=str(parsed.get("activity") or "clear"),
                    zone=str(parsed.get("zone") or frame.zone_hint or "perimeter_fence"),
                    risk_hint=parsed.get("risk_hint"),
                    extraction_source="cv_plus_llm" if frame.detected_objects_hint else "llm",
                )
                return obs, {
                    "used_llm": True,
                    "has_image_input": has_image,
                    "latency_ms": round(latency_ms, 2),
                    "tokens": tokens,
                }
            except Exception as exc:
                logger.warning("LLM observation extraction failed for %s: %s", frame.frame_id, exc)
                if (mode_override or self.cfg.llm_mode) == "live":
                    raise

        obs = fallback_extract_observation(frame)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return obs, {
            "used_llm": False,
            "has_image_input": has_image,
            "latency_ms": round(latency_ms, 2),
            "tokens": 0,
        }

    def enrich_alert(
        self,
        *,
        match: RuleMatch,
        frame: FrameInput,
        entity: EntityRecord | None,
        telemetry: TelemetryPacket | None,
        telemetry_stale: bool,
        after_hours: bool,
        mode_override: Literal["live", "fallback", "hybrid"] | None = None,
    ) -> tuple[str, str, dict[str, Any]]:
        """Generate concise natural-language explanation + recommended action for a rule match."""
        entity_summary = (
            f"{entity.display_name} (visits={entity.visit_count}, "
            f"frames={len(entity.frame_ids)}, zones={entity.zones_visited})"
            if entity
            else "none"
        )
        if self._should_use_live(mode_override):
            try:
                prompt = ALERT_ENRICHMENT_PROMPT.format(
                    rule_id=match.rule_id,
                    severity=match.severity,
                    title=match.title,
                    reason=match.reason,
                    zone=match.zone,
                    timestamp=frame.timestamp.isoformat(),
                    after_hours=after_hours,
                    entity_summary=entity_summary,
                    telemetry_compact=compact_telemetry_str(telemetry, telemetry_stale),
                    description=frame.description,
                )
                parsed, latency_ms, tokens = self._generate_json(prompt)
                expl = str(parsed.get("explanation") or match.reason)
                action = str(parsed.get("recommended_action") or match.recommended_action_default)
                return expl, action, {"used_llm": True, "latency_ms": round(latency_ms, 2), "tokens": tokens}
            except Exception as exc:
                logger.warning("LLM alert enrichment failed for %s: %s", match.rule_id, exc)
                if (mode_override or self.cfg.llm_mode) == "live":
                    raise

        # Rich deterministic explanation including cross-frame context
        explanation = match.reason
        if entity and entity.visit_count >= 2:
            explanation = (
                f"{match.reason} Previously observed at "
                f"{', '.join(z.replace('_', ' ') for z in entity.zones_visited)} "
                f"across {len(entity.frame_ids)} frames."
            )
        return explanation, match.recommended_action_default, {
            "used_llm": False,
            "latency_ms": 0.0,
            "tokens": 0,
        }

    def generate_json_safe(
        self,
        prompt: str,
        *,
        mode_override: Literal["live", "fallback", "hybrid"] | None = None,
    ) -> dict[str, Any] | None:
        """Utility for summarizer and QA agent."""
        if not self._should_use_live(mode_override):
            return None
        try:
            parsed, _latency, _tokens = self._generate_json(prompt)
            return parsed
        except Exception as exc:
            logger.warning("LLM JSON generation failed; using fallback: %s", exc)
            return None

    def classify_pure_llm_alert(
        self,
        frame: FrameInput,
        zone: str,
        telemetry: TelemetryPacket | None,
        telemetry_stale: bool,
    ) -> tuple[list[str], str, float, int]:
        """Standalone pure-LLM classifier (used ONLY by Phase 09 Experiment 1)."""
        prompt = PURE_LLM_ALERT_PROMPT.format(
            timestamp=frame.timestamp.isoformat(),
            zone=zone,
            description=frame.description,
            telemetry_compact=compact_telemetry_str(telemetry, telemetry_stale),
        )
        parsed, latency_ms, tokens = self._generate_json(prompt)
        if not parsed.get("should_alert"):
            return [], "live_llm", latency_ms, tokens
        return list(parsed.get("predicted_rules", [])), "live_llm", latency_ms, tokens
