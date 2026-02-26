#!/usr/bin/env python3
"""MCP server for Google Slides HITL workflow.

Provides tools for creating slide deck projects through an 8-question interview,
blueprint generation, per-slide drafting with visual specs, human-in-the-loop
review, and deck finalization.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

# === WINDOWS FIX for MCP (Binary Mode) ===
if sys.platform == "win32":
    import msvcrt
    try:
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
    except Exception:
        pass
# =========================================

from mcp.server.fastmcp import FastMCP

from persistence import save_project as _save_to_disk
from persistence import load_all_projects as _load_all_from_disk

# Google Slides API (optional — gracefully degrades if not configured)
_slides_client = None
try:
    from slides_api import SlidesClient
    from google_auth import get_credentials
    _SLIDES_API_AVAILABLE = True
except ImportError:
    _SLIDES_API_AVAILABLE = False

mcp = FastMCP("google-slides-hitl")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

INTERVIEW_QUESTIONS: list[dict[str, str]] = [
    {"key": "audience", "question": "Who is the primary audience, and what do they already know?"},
    {"key": "outcome", "question": "What decision or action should this deck drive?"},
    {"key": "key_points", "question": "What are the 3-5 non-negotiable points that must be included?"},
    {"key": "proof", "question": "What evidence, metrics, case studies, or references should be used?"},
    {
        "key": "brand_style",
        "question": "What brand/style requirements apply (colors, tone, fonts, logo rules)?",
    },
    {
        "key": "constraints",
        "question": "What constraints exist (time, legal, compliance, confidentiality, slide count)?",
    },
    {
        "key": "visual_preferences",
        "question": "What visual formats do you prefer (charts, diagrams, timelines, product screenshots)?",
    },
    {
        "key": "review_preferences",
        "question": "How should human review work (who approves, turnaround speed, revision strictness)?",
    },
]

REQUIRED_INTERVIEW_KEYS = {item["key"] for item in INTERVIEW_QUESTIONS}

# Visual type inference from visual_preferences keywords
VISUAL_TYPE_KEYWORDS = {
    "chart": "chart",
    "charts": "chart",
    "graph": "chart",
    "graphs": "chart",
    "diagram": "diagram",
    "diagrams": "diagram",
    "timeline": "diagram",
    "timelines": "diagram",
    "table": "table",
    "tables": "table",
    "photo": "photo",
    "photos": "photo",
    "screenshot": "photo",
    "screenshots": "photo",
    "image": "photo",
    "images": "photo",
}

# Style token presets by brand_style keywords
STYLE_PRESETS = {
    "corporate": {
        "palette": "navy-blue, white, gray",
        "typography": "sans-serif, 28pt headlines, 18pt body",
        "spacing": "8pt grid, generous margins",
    },
    "startup": {
        "palette": "bold gradients, electric blue, white",
        "typography": "modern sans-serif, 32pt headlines, 16pt body",
        "spacing": "tight grid, edge-to-edge visuals",
    },
    "academic": {
        "palette": "dark green, cream, black",
        "typography": "serif headings, sans-serif body, 24pt/16pt",
        "spacing": "traditional margins, structured layout",
    },
    "creative": {
        "palette": "vibrant colors, accent pops, dark backgrounds",
        "typography": "display font headings, clean body, 36pt/14pt",
        "spacing": "asymmetric, overlapping elements",
    },
    "default": {
        "palette": "blue, white, dark gray",
        "typography": "sans-serif, 28pt headlines, 18pt body",
        "spacing": "8pt grid, balanced margins",
    },
}

# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class SlideState:
    slide_number: int
    title: str
    core_message: str
    evidence: list[str] = field(default_factory=list)
    visual_type: str = "text"  # chart | diagram | table | photo | text
    layout: str = "title_body"  # title_body | title_visual_bullets | full_visual | comparison
    speaker_notes: str = ""
    assets_needed: list[str] = field(default_factory=list)
    status: str = "draft"
    revisions: list[dict[str, Any]] = field(default_factory=list)
    visual_spec: dict[str, Any] = field(default_factory=dict)
    content: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProjectState:
    project_id: str
    project_brief: str
    interview_answers: dict[str, Any] | None = None
    blueprint: list[SlideState] = field(default_factory=list)
    finalized: bool = False
    created_at: str = ""
    updated_at: str = ""


PROJECTS: dict[str, ProjectState] = {}

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_slides_client() -> SlidesClient:
    """Get or create a Google Slides API client."""
    global _slides_client
    if not _SLIDES_API_AVAILABLE:
        raise RuntimeError(
            "Google Slides API not available. Install google-api-python-client, "
            "google-auth-oauthlib, and configure credentials in secrets/."
        )
    if _slides_client is None:
        # Load config
        config_path = pathlib.Path(__file__).resolve().parent.parent / "config.json"
        config = {}
        if config_path.exists():
            config = json.loads(config_path.read_text(encoding="utf-8"))
        creds = get_credentials(config)
        _slides_client = SlidesClient(creds)
    return _slides_client


def _persist_project(project_id: str) -> None:
    """Save project state to disk."""
    project = PROJECTS[project_id]
    project.updated_at = _now_iso()
    _save_to_disk(asdict(project))


def _infer_visual_type(visual_preferences: list[str] | str) -> str:
    """Infer visual_type from user's visual preferences."""
    if isinstance(visual_preferences, str):
        visual_preferences = [visual_preferences]
    for pref in visual_preferences:
        for keyword, vtype in VISUAL_TYPE_KEYWORDS.items():
            if keyword in pref.lower():
                return vtype
    return "text"


def _build_style_tokens(brand_style: str) -> dict[str, str]:
    """Build style tokens from brand_style string."""
    brand_lower = brand_style.lower()
    for key, preset in STYLE_PRESETS.items():
        if key in brand_lower:
            return dict(preset)
    return dict(STYLE_PRESETS["default"])


def _map_evidence(key_points: list[str], proof: list[str]) -> dict[int, list[str]]:
    """Map proof items to key_points by simple keyword overlap."""
    evidence_map: dict[int, list[str]] = {}
    for idx, point in enumerate(key_points):
        point_words = set(point.lower().split())
        matched = []
        for p in proof:
            proof_words = set(p.lower().split())
            if point_words & proof_words:
                matched.append(p)
        evidence_map[idx] = matched
    # Distribute unmatched proof items across all slides
    all_matched = {p for items in evidence_map.values() for p in items}
    unmatched = [p for p in proof if p not in all_matched]
    if unmatched:
        for idx in range(len(key_points)):
            evidence_map[idx].extend(unmatched)
    return evidence_map


def _hydrate_project(data: dict[str, Any]) -> ProjectState:
    """Reconstruct a ProjectState from a dict (loaded from disk)."""
    slides = [SlideState(**s) for s in data.get("blueprint", [])]
    return ProjectState(
        project_id=data["project_id"],
        project_brief=data["project_brief"],
        interview_answers=data.get("interview_answers"),
        blueprint=slides,
        finalized=data.get("finalized", False),
        created_at=data.get("created_at", ""),
        updated_at=data.get("updated_at", ""),
    )


def _load_persisted_projects() -> None:
    """Load all previously saved projects into memory."""
    for pid, data in _load_all_from_disk().items():
        if pid not in PROJECTS:
            PROJECTS[pid] = _hydrate_project(data)


# ---------------------------------------------------------------------------
# MCP Tools
# ---------------------------------------------------------------------------


@mcp.tool()
def start_project(project_brief: str) -> dict[str, Any]:
    """Start a new slide deck project. Returns project_id."""
    project_id = str(uuid.uuid4())
    now = _now_iso()
    PROJECTS[project_id] = ProjectState(
        project_id=project_id,
        project_brief=project_brief,
        created_at=now,
        updated_at=now,
    )
    _persist_project(project_id)
    return {"project_id": project_id}


@mcp.tool()
def run_interview(project_id: str) -> dict[str, Any]:
    """Get the 8 interview questions for a project."""
    _ = PROJECTS[project_id]
    return {"questions": INTERVIEW_QUESTIONS}


@mcp.tool()
def save_interview_answers(project_id: str, interview_answers: dict[str, Any]) -> dict[str, Any]:
    """Save the user's answers to the 8 interview questions."""
    project = PROJECTS[project_id]
    missing_keys = sorted(REQUIRED_INTERVIEW_KEYS - set(interview_answers.keys()))
    if missing_keys:
        raise ValueError(f"missing interview keys: {', '.join(missing_keys)}")
    project.interview_answers = interview_answers
    _persist_project(project_id)
    return {"status": "saved"}


@mcp.tool()
def generate_blueprint(project_id: str) -> dict[str, Any]:
    """Generate a slide blueprint from interview answers. Creates rich slide objects."""
    project = PROJECTS[project_id]
    if not project.interview_answers:
        raise ValueError("interview_answers missing")

    answers = project.interview_answers
    key_points = answers.get("key_points") or ["Overview", "Details", "Next steps"]
    proof = answers.get("proof") or []
    if isinstance(proof, str):
        proof = [proof]
    visual_prefs = answers.get("visual_preferences") or []
    brand_style = answers.get("brand_style", "")
    outcome = answers.get("outcome", "")
    audience = answers.get("audience", "")

    # Map evidence to key points
    evidence_map = _map_evidence(key_points, proof)

    # Infer default visual type from preferences
    default_visual_type = _infer_visual_type(visual_prefs)

    slides: list[SlideState] = []

    # Title slide
    slides.append(SlideState(
        slide_number=1,
        title=project.project_brief[:80],
        core_message=f"Presentation for {audience}",
        visual_type="text",
        layout="full_visual",
        speaker_notes=f"Welcome. This deck aims to: {outcome}",
    ))

    # Content slides from key_points
    for idx, point in enumerate(key_points):
        evidence = evidence_map.get(idx, [])
        has_evidence = len(evidence) > 0
        slide = SlideState(
            slide_number=idx + 2,
            title=point,
            core_message=point,
            evidence=evidence,
            visual_type=default_visual_type if has_evidence else "text",
            layout="title_visual_bullets" if has_evidence else "title_body",
            speaker_notes=f"Key point: {point}. Supporting evidence: {', '.join(evidence) if evidence else 'none provided'}.",
            assets_needed=[f"{default_visual_type} for {point}"] if has_evidence else [],
        )
        slides.append(slide)

    # Closing/CTA slide
    slides.append(SlideState(
        slide_number=len(key_points) + 2,
        title="Next Steps & Call to Action",
        core_message=outcome,
        visual_type="text",
        layout="title_body",
        speaker_notes=f"Closing: {outcome}. Ask for questions and commitment.",
    ))

    project.blueprint = slides
    _persist_project(project_id)

    return {
        "slides": [
            {
                "slide_number": s.slide_number,
                "title": s.title,
                "core_message": s.core_message,
                "evidence": s.evidence,
                "visual_type": s.visual_type,
                "layout": s.layout,
                "speaker_notes": s.speaker_notes,
                "assets_needed": s.assets_needed,
                "status": s.status,
            }
            for s in project.blueprint
        ]
    }


@mcp.tool()
def draft_slide(project_id: str, slide_number: int) -> dict[str, Any]:
    """Generate a context-aware draft for a specific slide with visual specs."""
    project = PROJECTS[project_id]
    slide = next(s for s in project.blueprint if s.slide_number == slide_number)
    answers = project.interview_answers or {}

    # Build visual spec from interview context
    style_tokens = _build_style_tokens(answers.get("brand_style", ""))
    slide.visual_spec = {
        "visual_type": slide.visual_type,
        "layout": slide.layout,
        "style_tokens": style_tokens,
        "evidence_display": slide.evidence,
        "audience_level": answers.get("audience", "general"),
    }

    # Build content
    # If this is a re-draft after revision, incorporate feedback
    revision_notes = ""
    if slide.status == "needs_revision" and slide.revisions:
        latest = slide.revisions[-1]
        feedback = latest.get("feedback", "")
        requested = latest.get("requested_changes", [])
        if feedback:
            revision_notes = f" [Revision note: {feedback}]"
        if requested:
            revision_notes += f" [Requested changes: {', '.join(requested)}]"

    slide.content = {
        "headline": slide.title,
        "body_text": slide.core_message + revision_notes,
        "speaker_notes": slide.speaker_notes + revision_notes,
        "bullet_points": slide.evidence[:3] if slide.evidence else [],
    }

    slide.status = "in_review"
    _persist_project(project_id)

    return {
        "slide_number": slide.slide_number,
        "title": slide.title,
        "core_message": slide.core_message,
        "visual_spec": slide.visual_spec,
        "content": slide.content,
        "status": slide.status,
    }


@mcp.tool()
def review_slide(
    project_id: str,
    slide_number: int,
    decision: str,
    feedback: str = "",
    requested_changes: list[str] | None = None,
    reviewer: str = "human",
) -> dict[str, Any]:
    """Submit a review decision for a slide (approve, revise, or skip)."""
    if decision not in {"approve", "revise", "skip"}:
        raise ValueError("decision must be approve|revise|skip")

    project = PROJECTS[project_id]
    slide = next(s for s in project.blueprint if s.slide_number == slide_number)

    review_payload = {
        "decision": decision,
        "feedback": feedback,
        "requested_changes": requested_changes or [],
        "reviewer": reviewer,
        "timestamp": _now_iso(),
    }
    slide.revisions.append(review_payload)
    slide.status = {"approve": "approved", "revise": "needs_revision", "skip": "skipped"}[decision]
    _persist_project(project_id)

    return {"slide_number": slide_number, "status": slide.status}


def _build_changelog(project: ProjectState) -> list[dict[str, Any]]:
    """Build a revision changelog from all slides."""
    changelog = []
    for slide in project.blueprint:
        if slide.revisions:
            changelog.append({
                "slide_number": slide.slide_number,
                "title": slide.title,
                "final_status": slide.status,
                "revision_count": len(slide.revisions),
                "history": [
                    {
                        "decision": r["decision"],
                        "feedback": r.get("feedback", ""),
                        "timestamp": r.get("timestamp", ""),
                    }
                    for r in slide.revisions
                ],
            })
    return changelog


def _create_google_slides(project: ProjectState) -> dict[str, Any]:
    """Create a Google Slides presentation from approved slides. Returns API result."""
    client = _get_slides_client()
    pres_id = client.create_presentation(project.project_brief[:100])

    approved_slides = [s for s in project.blueprint if s.status == "approved"]
    for slide in approved_slides:
        slide_dict = asdict(slide)
        client.add_slide(pres_id, slide_dict)
        client.populate_slide_text(pres_id)

    url = client.share_presentation(pres_id)
    return {
        "presentation_id": pres_id,
        "url": url,
        "slides_created": len(approved_slides),
    }


@mcp.tool()
def finalize_deck(project_id: str, create_google_slides: bool = False) -> dict[str, Any]:
    """Finalize the deck after all slides are approved or skipped.

    Set create_google_slides=True to create a real Google Slides presentation.
    """
    project = PROJECTS[project_id]
    unresolved = [s for s in project.blueprint if s.status in {"draft", "in_review", "needs_revision"}]
    if unresolved:
        raise ValueError(
            f"all slides must be approved or skipped before finalize. "
            f"Unresolved: {[s.slide_number for s in unresolved]}"
        )

    changelog = _build_changelog(project)

    result: dict[str, Any] = {
        "project_id": project_id,
        "status": "finalized",
        "slides_approved": sum(1 for s in project.blueprint if s.status == "approved"),
        "slides_skipped": sum(1 for s in project.blueprint if s.status == "skipped"),
        "changelog": changelog,
    }

    # Optionally create real Google Slides
    if create_google_slides:
        try:
            api_result = _create_google_slides(project)
            result.update(api_result)
        except Exception as exc:
            result["google_slides_error"] = str(exc)

    project.finalized = True
    _persist_project(project_id)

    return result


@mcp.tool()
def preview_deck(project_id: str) -> dict[str, Any]:
    """Create a draft Google Slides presentation for preview (does not finalize).

    Useful for reviewing the deck in Google Slides before committing.
    """
    project = PROJECTS[project_id]
    try:
        api_result = _create_google_slides(project)
        return {
            "project_id": project_id,
            "status": "preview",
            **api_result,
        }
    except Exception as exc:
        return {
            "project_id": project_id,
            "status": "preview_failed",
            "error": str(exc),
        }


@mcp.tool()
def insert_image(
    presentation_id: str,
    slide_id: str,
    image_url: str,
    x: float = 0,
    y: float = 0,
    width: float = 5,
    height: float = 3,
) -> dict[str, Any]:
    """Insert an image onto a slide from a public URL.

    Args:
        presentation_id: The Google Slides presentation ID.
        slide_id: The page/slide object ID to add the image to.
        image_url: A publicly accessible image URL.
        x, y: Position in inches from top-left corner.
        width, height: Size in inches.
    """
    client = _get_slides_client()
    obj_id = client.insert_image(presentation_id, slide_id, image_url, x, y, width, height)
    return {"status": "ok", "object_id": obj_id}


@mcp.tool()
def set_background_image(
    presentation_id: str, slide_id: str, image_url: str
) -> dict[str, Any]:
    """Set a slide's background to a stretched image.

    Args:
        presentation_id: The Google Slides presentation ID.
        slide_id: The page/slide object ID.
        image_url: A publicly accessible image URL.
    """
    client = _get_slides_client()
    client.set_background_image(presentation_id, slide_id, image_url)
    return {"status": "ok"}


@mcp.tool()
def set_slide_background_color(
    presentation_id: str,
    slide_id: str,
    red: float = 0,
    green: float = 0,
    blue: float = 0,
) -> dict[str, Any]:
    """Set a slide's background to a solid color.

    Args:
        presentation_id: The Google Slides presentation ID.
        slide_id: The page/slide object ID.
        red, green, blue: RGB color values (0.0 to 1.0).
    """
    client = _get_slides_client()
    color = {"red": red, "green": green, "blue": blue}
    client.set_background_color(presentation_id, slide_id, color)
    return {"status": "ok"}


@mcp.tool()
def create_shape(
    presentation_id: str,
    slide_id: str,
    shape_type: str = "RECTANGLE",
    x: float = 1,
    y: float = 1,
    width: float = 3,
    height: float = 1.5,
    text: str = "",
    fill_red: float = -1,
    fill_green: float = -1,
    fill_blue: float = -1,
    text_red: float = 0,
    text_green: float = 0,
    text_blue: float = 0,
    font_size: float = 14,
    bold: bool = False,
) -> dict[str, Any]:
    """Create a shape on a slide, optionally with text and fill color.

    Shape types: RECTANGLE, ROUND_RECTANGLE, ELLIPSE, DIAMOND, HEXAGON,
    CHEVRON, ARROW_EAST, ARROW_WEST, ARROW_NORTH, ARROW_SOUTH, STAR_5,
    CLOUD, HEART, TRAPEZOID, PARALLELOGRAM, PENTAGON, etc.

    Args:
        presentation_id: The Google Slides presentation ID.
        slide_id: The page/slide object ID.
        shape_type: Google Slides shape type.
        x, y: Position in inches.
        width, height: Size in inches.
        text: Optional text inside the shape.
        fill_red, fill_green, fill_blue: Fill color RGB (0-1). Pass -1 for no fill.
        text_red, text_green, text_blue: Text color RGB (0-1).
        font_size: Font size in pt.
        bold: Whether text is bold.
    """
    client = _get_slides_client()
    fill_color = None
    if fill_red >= 0 and fill_green >= 0 and fill_blue >= 0:
        fill_color = {"red": fill_red, "green": fill_green, "blue": fill_blue}
    text_color = {"red": text_red, "green": text_green, "blue": text_blue}
    obj_id = client.create_shape(
        presentation_id, slide_id, shape_type, x, y, width, height,
        text, fill_color, text_color, font_size, bold,
    )
    return {"status": "ok", "object_id": obj_id}


@mcp.tool()
def create_connector(
    presentation_id: str,
    slide_id: str,
    start_id: str,
    end_id: str,
    connector_type: str = "STRAIGHT",
    line_red: float = 0.3,
    line_green: float = 0.3,
    line_blue: float = 0.3,
    weight: float = 1.5,
    dash_style: str = "SOLID",
    start_arrow: str = "NONE",
    end_arrow: str = "OPEN_ARROW",
) -> dict[str, Any]:
    """Create a connector (line/arrow) between two shapes.

    Args:
        presentation_id: The Google Slides presentation ID.
        slide_id: The page/slide object ID.
        start_id: Object ID of the starting shape.
        end_id: Object ID of the ending shape.
        connector_type: STRAIGHT, BENT, or CURVED.
        line_red, line_green, line_blue: Line color RGB (0-1).
        weight: Line weight in pt.
        dash_style: SOLID, DASH, DOT, DASH_DOT, LONG_DASH.
        start_arrow: NONE, OPEN_ARROW, STEALTH_ARROW, DIAMOND, OVAL.
        end_arrow: Arrow style at end.
    """
    client = _get_slides_client()
    line_color = {"red": line_red, "green": line_green, "blue": line_blue}
    obj_id = client.create_connector(
        presentation_id, slide_id, start_id, end_id, connector_type,
        line_color, weight, dash_style, start_arrow, end_arrow,
    )
    return {"status": "ok", "object_id": obj_id}


@mcp.tool()
def create_line(
    presentation_id: str,
    slide_id: str,
    x1: float = 1,
    y1: float = 1,
    x2: float = 5,
    y2: float = 1,
    line_red: float = 0.3,
    line_green: float = 0.3,
    line_blue: float = 0.3,
    weight: float = 1.5,
    dash_style: str = "SOLID",
    start_arrow: str = "NONE",
    end_arrow: str = "NONE",
) -> dict[str, Any]:
    """Create a standalone line (not connected to shapes).

    Args:
        presentation_id: The Google Slides presentation ID.
        slide_id: The page/slide object ID.
        x1, y1: Start position in inches.
        x2, y2: End position in inches.
        line_red, line_green, line_blue: Line color RGB (0-1).
        weight: Line weight in pt.
        dash_style: SOLID, DASH, DOT, DASH_DOT, LONG_DASH.
        start_arrow, end_arrow: Arrow styles.
    """
    client = _get_slides_client()
    line_color = {"red": line_red, "green": line_green, "blue": line_blue}
    obj_id = client.create_line(
        presentation_id, slide_id, x1, y1, x2, y2,
        line_color, weight, dash_style, start_arrow, end_arrow,
    )
    return {"status": "ok", "object_id": obj_id}


@mcp.tool()
def group_elements(
    presentation_id: str, slide_id: str, element_ids: list[str]
) -> dict[str, Any]:
    """Group multiple elements on a slide into a single group.

    Args:
        presentation_id: The Google Slides presentation ID.
        slide_id: The page/slide object ID.
        element_ids: List of object IDs to group together.
    """
    client = _get_slides_client()
    group_id = client.group_elements(presentation_id, slide_id, element_ids)
    return {"status": "ok", "group_id": group_id}


@mcp.tool()
def get_slide_ids(presentation_id: str) -> dict[str, Any]:
    """Get all slide IDs and titles from a presentation.

    Useful for finding slide object IDs needed by other tools.

    Args:
        presentation_id: The Google Slides presentation ID.
    """
    client = _get_slides_client()
    slides = client.get_slide_ids(presentation_id)
    return {"slides": slides}


@mcp.tool()
def list_projects() -> dict[str, Any]:
    """List all active projects with their status."""
    return {
        "projects": [
            {
                "project_id": p.project_id,
                "brief": p.project_brief[:80],
                "finalized": p.finalized,
                "slide_count": len(p.blueprint),
                "created_at": p.created_at,
            }
            for p in PROJECTS.values()
        ]
    }


@mcp.tool()
def get_project_status(project_id: str) -> dict[str, Any]:
    """Get detailed status of a project including per-slide status."""
    project = PROJECTS[project_id]
    return {
        "project_id": project_id,
        "brief": project.project_brief[:80],
        "finalized": project.finalized,
        "has_interview": project.interview_answers is not None,
        "created_at": project.created_at,
        "updated_at": project.updated_at,
        "slides": [
            {
                "number": s.slide_number,
                "title": s.title,
                "status": s.status,
                "revision_count": len(s.revisions),
            }
            for s in project.blueprint
        ],
    }


# ---------------------------------------------------------------------------
# Legacy stdio router (for direct testing without MCP transport)
# ---------------------------------------------------------------------------

TOOLS = {
    "start_project": lambda **kw: start_project(**kw),
    "run_interview": lambda **kw: run_interview(**kw),
    "save_interview_answers": lambda **kw: save_interview_answers(**kw),
    "generate_blueprint": lambda **kw: generate_blueprint(**kw),
    "draft_slide": lambda **kw: draft_slide(**kw),
    "review_slide": lambda **kw: review_slide(**kw),
    "finalize_deck": lambda **kw: finalize_deck(**kw),
    "preview_deck": lambda **kw: preview_deck(**kw),
    "list_projects": lambda **kw: list_projects(**kw),
    "get_project_status": lambda **kw: get_project_status(**kw),
    "insert_image": lambda **kw: insert_image(**kw),
    "set_background_image": lambda **kw: set_background_image(**kw),
    "set_slide_background_color": lambda **kw: set_slide_background_color(**kw),
    "create_shape": lambda **kw: create_shape(**kw),
    "create_connector": lambda **kw: create_connector(**kw),
    "create_line": lambda **kw: create_line(**kw),
    "group_elements": lambda **kw: group_elements(**kw),
    "get_slide_ids": lambda **kw: get_slide_ids(**kw),
}


def handle_request(request: dict[str, Any]) -> dict[str, Any]:
    """Handle a JSON tool request (legacy stdio interface)."""
    tool = request.get("tool")
    params = request.get("params", {})
    if tool not in TOOLS:
        return {"ok": False, "error": f"unknown tool: {tool}"}
    try:
        result = TOOLS[tool](**params)
        return {"ok": True, "result": result}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """Start the MCP server or run in legacy stdio mode."""
    # Load persisted projects
    _load_persisted_projects()

    if "--legacy" in sys.argv:
        # Legacy stdio JSON router for testing
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError:
                response = {"ok": False, "error": "invalid JSON"}
            else:
                response = handle_request(request)
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
    else:
        print("Starting Google Slides HITL MCP Server...", file=sys.stderr)
        mcp.run()


if __name__ == "__main__":
    main()
