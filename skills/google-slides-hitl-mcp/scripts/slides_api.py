"""Google Slides API client for creating and managing presentations."""
from __future__ import annotations

import uuid
from typing import Any

from google.auth.credentials import Credentials
from googleapiclient.discovery import build

from api_retry import with_retry

# Map our layout names to Google Slides predefined layouts
LAYOUT_MAP = {
    "title_body": "TITLE_AND_BODY",
    "title_visual_bullets": "TITLE_AND_TWO_COLUMNS",
    "full_visual": "TITLE",
    "comparison": "TITLE_AND_TWO_COLUMNS",
}

# Map style palette keywords to RGB colors
PALETTE_MAP = {
    "navy": {"red": 0.0, "green": 0.13, "blue": 0.35},
    "blue": {"red": 0.16, "green": 0.38, "blue": 0.70},
    "white": {"red": 1.0, "green": 1.0, "blue": 1.0},
    "gray": {"red": 0.5, "green": 0.5, "blue": 0.5},
    "dark": {"red": 0.15, "green": 0.15, "blue": 0.15},
    "green": {"red": 0.0, "green": 0.39, "blue": 0.25},
    "red": {"red": 0.80, "green": 0.12, "blue": 0.12},
}


class SlidesClient:
    """Client for creating Google Slides presentations."""

    def __init__(self, credentials: Credentials) -> None:
        self.slides_service = build("slides", "v1", credentials=credentials)
        self.drive_service = build("drive", "v3", credentials=credentials)

    def create_presentation(self, title: str) -> str:
        """Create an empty presentation. Returns presentation_id."""
        body = {"title": title}
        pres = with_retry(
            lambda: self.slides_service.presentations().create(body=body).execute()
        )
        return pres["presentationId"]

    def add_slide(self, pres_id: str, slide_state: dict[str, Any]) -> str:
        """Add a slide to a presentation from a SlideState dict.

        Returns the slide object ID.
        """
        requests = self._build_slide_requests(slide_state)
        if requests:
            with_retry(
                lambda: self.slides_service.presentations().batchUpdate(
                    presentationId=pres_id, body={"requests": requests}
                ).execute()
            )
        return requests[0]["createSlide"]["objectId"] if requests else ""

    def _build_slide_requests(self, slide: dict[str, Any]) -> list[dict[str, Any]]:
        """Convert a slide dict into Google Slides API batchUpdate requests."""
        requests: list[dict[str, Any]] = []
        slide_id = f"slide_{slide.get('slide_number', 0)}_{uuid.uuid4().hex[:8]}"
        layout = slide.get("layout", "title_body")
        predefined_layout = LAYOUT_MAP.get(layout, "TITLE_AND_BODY")

        # 1. Create the slide
        requests.append({
            "createSlide": {
                "objectId": slide_id,
                "slideLayoutReference": {
                    "predefinedLayout": predefined_layout,
                },
            }
        })

        # 2. We need to insert text into placeholders after slide creation.
        #    Google Slides API requires a separate batchUpdate to populate
        #    placeholders after createSlide, because placeholder IDs are
        #    assigned by the API. We'll use insertText with placeholder indices.
        content = slide.get("content", {})
        headline = content.get("headline", slide.get("title", ""))
        body_text = content.get("body_text", slide.get("core_message", ""))
        bullet_points = content.get("bullet_points", [])
        speaker_notes = content.get("speaker_notes", slide.get("speaker_notes", ""))

        # Build body content: main text + bullets
        full_body = body_text
        if bullet_points:
            full_body += "\n\n" + "\n".join(f"- {bp}" for bp in bullet_points)

        # Store text insertion data for a follow-up call
        self._pending_text_inserts = {
            "slide_id": slide_id,
            "headline": headline,
            "body": full_body,
            "speaker_notes": speaker_notes,
        }

        return requests

    def populate_slide_text(self, pres_id: str) -> None:
        """Insert text into the most recently created slide's placeholders.

        Must be called after add_slide. Uses the presentation API to find
        placeholder IDs on the created slide.
        """
        if not hasattr(self, "_pending_text_inserts") or not self._pending_text_inserts:
            return

        text_data = self._pending_text_inserts
        slide_id = text_data["slide_id"]
        self._pending_text_inserts = None

        # Get the presentation to find placeholder object IDs
        pres = with_retry(
            lambda: self.slides_service.presentations().get(
                presentationId=pres_id
            ).execute()
        )

        # Find our slide
        target_slide = None
        for page in pres.get("slides", []):
            if page.get("objectId") == slide_id:
                target_slide = page
                break

        if not target_slide:
            return

        requests: list[dict[str, Any]] = []

        # Find placeholders and insert text
        for element in target_slide.get("pageElements", []):
            shape = element.get("shape", {})
            placeholder = shape.get("placeholder", {})
            ptype = placeholder.get("type", "")
            obj_id = element.get("objectId", "")

            if ptype == "TITLE" and text_data["headline"]:
                requests.append({
                    "insertText": {
                        "objectId": obj_id,
                        "text": text_data["headline"],
                        "insertionIndex": 0,
                    }
                })
            elif ptype == "BODY" and text_data["body"]:
                requests.append({
                    "insertText": {
                        "objectId": obj_id,
                        "text": text_data["body"],
                        "insertionIndex": 0,
                    }
                })
            elif ptype == "SUBTITLE" and text_data["body"]:
                requests.append({
                    "insertText": {
                        "objectId": obj_id,
                        "text": text_data["body"],
                        "insertionIndex": 0,
                    }
                })

        # Add speaker notes
        notes_page = target_slide.get("slideProperties", {}).get("notesPage", {})
        if notes_page and text_data["speaker_notes"]:
            for element in notes_page.get("pageElements", []):
                shape = element.get("shape", {})
                placeholder = shape.get("placeholder", {})
                if placeholder.get("type") == "BODY":
                    obj_id = element.get("objectId", "")
                    requests.append({
                        "insertText": {
                            "objectId": obj_id,
                            "text": text_data["speaker_notes"],
                            "insertionIndex": 0,
                        }
                    })
                    break

        if requests:
            with_retry(
                lambda: self.slides_service.presentations().batchUpdate(
                    presentationId=pres_id, body={"requests": requests}
                ).execute()
            )

    def share_presentation(
        self, pres_id: str, email: str | None = None
    ) -> str:
        """Make presentation viewable and return share URL."""
        if email:
            with_retry(
                lambda: self.drive_service.permissions().create(
                    fileId=pres_id,
                    body={"type": "user", "role": "writer", "emailAddress": email},
                ).execute()
            )
        else:
            with_retry(
                lambda: self.drive_service.permissions().create(
                    fileId=pres_id,
                    body={"type": "anyone", "role": "reader"},
                ).execute()
            )
        return self.get_presentation_url(pres_id)

    def get_presentation_url(self, pres_id: str) -> str:
        """Get the edit URL for a presentation."""
        return f"https://docs.google.com/presentation/d/{pres_id}/edit"

    def delete_presentation(self, pres_id: str) -> None:
        """Delete a presentation (move to trash)."""
        with_retry(
            lambda: self.drive_service.files().delete(fileId=pres_id).execute()
        )
