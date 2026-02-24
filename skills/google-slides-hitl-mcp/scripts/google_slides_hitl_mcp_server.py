#!/usr/bin/env python3
"""Minimal MCP-like stdio server scaffold for Google Slides HITL workflow.

This script provides a deterministic JSON tool router that can be wrapped by
any MCP transport/runtime used by ChatGPT, Gemini, or Claude clients.
"""

from __future__ import annotations

import json
import sys
import uuid
from dataclasses import dataclass, field
from typing import Any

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


@dataclass
class SlideState:
    slide_number: int
    title: str
    core_message: str
    status: str = "draft"
    revisions: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ProjectState:
    project_id: str
    project_brief: str
    interview_answers: dict[str, Any] | None = None
    blueprint: list[SlideState] = field(default_factory=list)
    finalized: bool = False


PROJECTS: dict[str, ProjectState] = {}


def start_project(project_brief: str) -> dict[str, Any]:
    project_id = str(uuid.uuid4())
    PROJECTS[project_id] = ProjectState(project_id=project_id, project_brief=project_brief)
    return {"project_id": project_id}


def run_interview(project_id: str) -> dict[str, Any]:
    _ = PROJECTS[project_id]
    return {"questions": INTERVIEW_QUESTIONS}


def save_interview_answers(project_id: str, interview_answers: dict[str, Any]) -> dict[str, Any]:
    project = PROJECTS[project_id]
    missing_keys = sorted(REQUIRED_INTERVIEW_KEYS - set(interview_answers.keys()))
    if missing_keys:
        raise ValueError(f"missing interview keys: {', '.join(missing_keys)}")
    project.interview_answers = interview_answers
    return {"status": "saved"}


def generate_blueprint(project_id: str) -> dict[str, Any]:
    project = PROJECTS[project_id]
    if not project.interview_answers:
        raise ValueError("interview_answers missing")

    key_points = project.interview_answers.get("key_points") or ["Overview", "Details", "Next steps"]
    project.blueprint = [
        SlideState(slide_number=idx + 1, title=point, core_message=point)
        for idx, point in enumerate(key_points)
    ]
    return {
        "slides": [
            {
                "slide_number": s.slide_number,
                "title": s.title,
                "core_message": s.core_message,
                "status": s.status,
            }
            for s in project.blueprint
        ]
    }


def draft_slide(project_id: str, slide_number: int) -> dict[str, Any]:
    project = PROJECTS[project_id]
    slide = next(s for s in project.blueprint if s.slide_number == slide_number)
    slide.status = "in_review"
    return {
        "slide_number": slide.slide_number,
        "title": slide.title,
        "core_message": slide.core_message,
        "visual_spec": {
            "visual_type": "diagram",
            "layout": "title + key visual + 3 bullets",
            "style_tokens": {
                "palette": "brand-primary",
                "typography": "headline/body",
                "spacing": "8pt grid",
            },
        },
    }


def review_slide(project_id: str, slide_number: int, decision: str, feedback: str = "") -> dict[str, Any]:
    if decision not in {"approve", "revise", "skip"}:
        raise ValueError("decision must be approve|revise|skip")

    project = PROJECTS[project_id]
    slide = next(s for s in project.blueprint if s.slide_number == slide_number)
    slide.revisions.append({"decision": decision, "feedback": feedback})
    slide.status = {"approve": "approved", "revise": "needs_revision", "skip": "skipped"}[decision]
    return {"slide_number": slide_number, "status": slide.status}


def finalize_deck(project_id: str) -> dict[str, Any]:
    project = PROJECTS[project_id]
    if any(s.status in {"draft", "in_review", "needs_revision"} for s in project.blueprint):
        raise ValueError("all slides must be approved or skipped before finalize")
    project.finalized = True
    return {"project_id": project_id, "status": "finalized"}


TOOLS = {
    "start_project": start_project,
    "run_interview": run_interview,
    "save_interview_answers": save_interview_answers,
    "generate_blueprint": generate_blueprint,
    "draft_slide": draft_slide,
    "review_slide": review_slide,
    "finalize_deck": finalize_deck,
}


def handle_request(request: dict[str, Any]) -> dict[str, Any]:
    tool = request.get("tool")
    params = request.get("params", {})
    if tool not in TOOLS:
        return {"ok": False, "error": f"unknown tool: {tool}"}
    try:
        result = TOOLS[tool](**params)
        return {"ok": True, "result": result}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def main() -> None:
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


if __name__ == "__main__":
    main()
