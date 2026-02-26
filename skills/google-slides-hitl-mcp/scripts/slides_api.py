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

    # ------------------------------------------------------------------
    # Image methods
    # ------------------------------------------------------------------

    def insert_image(
        self,
        pres_id: str,
        slide_id: str,
        image_url: str,
        x: float = 0,
        y: float = 0,
        width: float = 5,
        height: float = 3,
    ) -> str:
        """Insert an image onto a slide.

        Args:
            pres_id: Presentation ID.
            slide_id: Page/slide object ID.
            image_url: Publicly accessible image URL.
            x, y: Position in inches from top-left.
            width, height: Size in inches.

        Returns:
            The object ID of the created image.
        """
        obj_id = f"img_{uuid.uuid4().hex[:8]}"
        emu = 914400  # 1 inch = 914400 EMU
        requests = [{
            "createImage": {
                "objectId": obj_id,
                "url": image_url,
                "elementProperties": {
                    "pageObjectId": slide_id,
                    "size": {
                        "width": {"magnitude": width * emu, "unit": "EMU"},
                        "height": {"magnitude": height * emu, "unit": "EMU"},
                    },
                    "transform": {
                        "scaleX": 1,
                        "scaleY": 1,
                        "translateX": x * emu,
                        "translateY": y * emu,
                        "unit": "EMU",
                    },
                },
            }
        }]
        with_retry(
            lambda: self.slides_service.presentations().batchUpdate(
                presentationId=pres_id, body={"requests": requests}
            ).execute()
        )
        return obj_id

    def set_background_image(
        self, pres_id: str, slide_id: str, image_url: str
    ) -> None:
        """Set a slide's background to a stretched image.

        Args:
            pres_id: Presentation ID.
            slide_id: Page/slide object ID.
            image_url: Publicly accessible image URL.
        """
        requests = [{
            "updatePageProperties": {
                "objectId": slide_id,
                "pageProperties": {
                    "pageBackgroundFill": {
                        "stretchedPictureFill": {
                            "contentUrl": image_url,
                        }
                    }
                },
                "fields": "pageBackgroundFill",
            }
        }]
        with_retry(
            lambda: self.slides_service.presentations().batchUpdate(
                presentationId=pres_id, body={"requests": requests}
            ).execute()
        )

    def set_background_color(
        self, pres_id: str, slide_id: str, color: dict[str, float]
    ) -> None:
        """Set a slide's background to a solid color.

        Args:
            pres_id: Presentation ID.
            slide_id: Page/slide object ID.
            color: RGB dict, e.g. {"red": 0.1, "green": 0.2, "blue": 0.3}.
        """
        requests = [{
            "updatePageProperties": {
                "objectId": slide_id,
                "pageProperties": {
                    "pageBackgroundFill": {
                        "solidFill": {
                            "color": {"rgbColor": color}
                        }
                    }
                },
                "fields": "pageBackgroundFill",
            }
        }]
        with_retry(
            lambda: self.slides_service.presentations().batchUpdate(
                presentationId=pres_id, body={"requests": requests}
            ).execute()
        )

    # ------------------------------------------------------------------
    # Shape / diagram methods
    # ------------------------------------------------------------------

    def create_shape(
        self,
        pres_id: str,
        slide_id: str,
        shape_type: str = "RECTANGLE",
        x: float = 1,
        y: float = 1,
        width: float = 3,
        height: float = 1.5,
        text: str = "",
        fill_color: dict[str, float] | None = None,
        text_color: dict[str, float] | None = None,
        font_size: float = 14,
        bold: bool = False,
    ) -> str:
        """Create a shape on a slide, optionally with text and fill color.

        Args:
            pres_id: Presentation ID.
            slide_id: Page/slide object ID.
            shape_type: Google Slides shape type (RECTANGLE, ROUND_RECTANGLE,
                ELLIPSE, DIAMOND, HEXAGON, CHEVRON, ARROW_EAST, etc.).
            x, y: Position in inches.
            width, height: Size in inches.
            text: Optional text to place inside the shape.
            fill_color: Optional RGB fill, e.g. {"red": 0.2, "green": 0.6, "blue": 1.0}.
            text_color: Optional text color RGB. Defaults to black.
            font_size: Font size in pt.
            bold: Whether to bold the text.

        Returns:
            The object ID of the created shape.
        """
        obj_id = f"shape_{uuid.uuid4().hex[:8]}"
        emu = 914400
        requests: list[dict[str, Any]] = []

        # 1. Create the shape
        requests.append({
            "createShape": {
                "objectId": obj_id,
                "shapeType": shape_type,
                "elementProperties": {
                    "pageObjectId": slide_id,
                    "size": {
                        "width": {"magnitude": width * emu, "unit": "EMU"},
                        "height": {"magnitude": height * emu, "unit": "EMU"},
                    },
                    "transform": {
                        "scaleX": 1,
                        "scaleY": 1,
                        "translateX": x * emu,
                        "translateY": y * emu,
                        "unit": "EMU",
                    },
                },
            }
        })

        # 2. Fill color
        if fill_color:
            requests.append({
                "updateShapeProperties": {
                    "objectId": obj_id,
                    "shapeProperties": {
                        "shapeBackgroundFill": {
                            "solidFill": {
                                "color": {"rgbColor": fill_color}
                            }
                        },
                        "outline": {"propertyState": "NOT_RENDERED"},
                    },
                    "fields": "shapeBackgroundFill,outline",
                }
            })

        # 3. Insert text
        if text:
            requests.append({
                "insertText": {
                    "objectId": obj_id,
                    "text": text,
                    "insertionIndex": 0,
                }
            })
            # Style the text
            style_fields = ["fontSize", "foregroundColor"]
            text_style: dict[str, Any] = {
                "fontSize": {"magnitude": font_size, "unit": "PT"},
                "foregroundColor": {
                    "opaqueColor": {
                        "rgbColor": text_color or {"red": 0, "green": 0, "blue": 0}
                    }
                },
            }
            if bold:
                text_style["bold"] = True
                style_fields.append("bold")
            requests.append({
                "updateTextStyle": {
                    "objectId": obj_id,
                    "style": text_style,
                    "textRange": {"type": "ALL"},
                    "fields": ",".join(style_fields),
                }
            })
            # Center text
            requests.append({
                "updateParagraphStyle": {
                    "objectId": obj_id,
                    "style": {"alignment": "CENTER"},
                    "textRange": {"type": "ALL"},
                    "fields": "alignment",
                }
            })

        with_retry(
            lambda: self.slides_service.presentations().batchUpdate(
                presentationId=pres_id, body={"requests": requests}
            ).execute()
        )
        return obj_id

    def create_connector(
        self,
        pres_id: str,
        slide_id: str,
        start_id: str,
        end_id: str,
        connector_type: str = "STRAIGHT",
        line_color: dict[str, float] | None = None,
        weight: float = 1.5,
        dash_style: str = "SOLID",
        start_arrow: str = "NONE",
        end_arrow: str = "OPEN_ARROW",
    ) -> str:
        """Create a connector (line/arrow) between two shapes.

        Args:
            pres_id: Presentation ID.
            slide_id: Page/slide object ID.
            start_id: Object ID of the starting shape.
            end_id: Object ID of the ending shape.
            connector_type: STRAIGHT, BENT, or CURVED.
            line_color: RGB dict for line color. Defaults to dark gray.
            weight: Line weight in pt.
            dash_style: SOLID, DASH, DOT, DASH_DOT, LONG_DASH, LONG_DASH_DOT.
            start_arrow: Arrow style at start (NONE, OPEN_ARROW, STEALTH_ARROW, etc.).
            end_arrow: Arrow style at end.

        Returns:
            The object ID of the created connector.
        """
        obj_id = f"conn_{uuid.uuid4().hex[:8]}"
        color = line_color or {"red": 0.3, "green": 0.3, "blue": 0.3}

        requests: list[dict[str, Any]] = []

        # 1. Create the line/connector
        requests.append({
            "createLine": {
                "objectId": obj_id,
                "lineCategory": connector_type,
                "elementProperties": {
                    "pageObjectId": slide_id,
                },
            }
        })

        # 2. Connect start and end shapes
        requests.append({
            "updateLineProperties": {
                "objectId": obj_id,
                "lineProperties": {
                    "startConnection": {
                        "connectedObjectId": start_id,
                        "connectionSiteIndex": 2,  # bottom-center
                    },
                    "endConnection": {
                        "connectedObjectId": end_id,
                        "connectionSiteIndex": 0,  # top-center
                    },
                    "lineFill": {
                        "solidFill": {
                            "color": {"rgbColor": color}
                        }
                    },
                    "weight": {"magnitude": weight, "unit": "PT"},
                    "dashStyle": dash_style,
                    "startArrow": start_arrow,
                    "endArrow": end_arrow,
                },
                "fields": "startConnection,endConnection,lineFill,weight,dashStyle,startArrow,endArrow",
            }
        })

        with_retry(
            lambda: self.slides_service.presentations().batchUpdate(
                presentationId=pres_id, body={"requests": requests}
            ).execute()
        )
        return obj_id

    def create_line(
        self,
        pres_id: str,
        slide_id: str,
        x1: float = 1,
        y1: float = 1,
        x2: float = 5,
        y2: float = 1,
        line_color: dict[str, float] | None = None,
        weight: float = 1.5,
        dash_style: str = "SOLID",
        start_arrow: str = "NONE",
        end_arrow: str = "NONE",
    ) -> str:
        """Create a standalone line (not connected to shapes).

        Args:
            pres_id: Presentation ID.
            slide_id: Page/slide object ID.
            x1, y1: Start position in inches.
            x2, y2: End position in inches.
            line_color: RGB color dict.
            weight: Line weight in pt.
            dash_style: SOLID, DASH, DOT, etc.
            start_arrow, end_arrow: Arrow styles.

        Returns:
            The object ID of the created line.
        """
        obj_id = f"line_{uuid.uuid4().hex[:8]}"
        emu = 914400
        color = line_color or {"red": 0.3, "green": 0.3, "blue": 0.3}

        # Calculate dimensions from endpoints
        dx = x2 - x1
        dy = y2 - y1
        width = abs(dx) if abs(dx) > 0 else 0.01
        height = abs(dy) if abs(dy) > 0 else 0.01

        requests: list[dict[str, Any]] = [{
            "createLine": {
                "objectId": obj_id,
                "lineCategory": "STRAIGHT",
                "elementProperties": {
                    "pageObjectId": slide_id,
                    "size": {
                        "width": {"magnitude": width * emu, "unit": "EMU"},
                        "height": {"magnitude": height * emu, "unit": "EMU"},
                    },
                    "transform": {
                        "scaleX": 1 if dx >= 0 else -1,
                        "scaleY": 1 if dy >= 0 else -1,
                        "translateX": (x1 if dx >= 0 else x2) * emu,
                        "translateY": (y1 if dy >= 0 else y2) * emu,
                        "unit": "EMU",
                    },
                },
            }
        }, {
            "updateLineProperties": {
                "objectId": obj_id,
                "lineProperties": {
                    "lineFill": {
                        "solidFill": {
                            "color": {"rgbColor": color}
                        }
                    },
                    "weight": {"magnitude": weight, "unit": "PT"},
                    "dashStyle": dash_style,
                    "startArrow": start_arrow,
                    "endArrow": end_arrow,
                },
                "fields": "lineFill,weight,dashStyle,startArrow,endArrow",
            }
        }]

        with_retry(
            lambda: self.slides_service.presentations().batchUpdate(
                presentationId=pres_id, body={"requests": requests}
            ).execute()
        )
        return obj_id

    def group_elements(
        self, pres_id: str, slide_id: str, element_ids: list[str]
    ) -> str:
        """Group multiple elements on a slide.

        Args:
            pres_id: Presentation ID.
            slide_id: Page/slide object ID.
            element_ids: List of object IDs to group.

        Returns:
            The object ID of the created group.
        """
        group_id = f"grp_{uuid.uuid4().hex[:8]}"
        requests = [{
            "groupObjects": {
                "groupObjectId": group_id,
                "childrenObjectIds": element_ids,
            }
        }]
        with_retry(
            lambda: self.slides_service.presentations().batchUpdate(
                presentationId=pres_id, body={"requests": requests}
            ).execute()
        )
        return group_id

    def get_slide_ids(self, pres_id: str) -> list[dict[str, str]]:
        """Get all slide IDs and titles from a presentation.

        Returns:
            List of dicts with 'slide_id' and 'title' keys.
        """
        pres = with_retry(
            lambda: self.slides_service.presentations().get(
                presentationId=pres_id
            ).execute()
        )
        results = []
        for page in pres.get("slides", []):
            slide_id = page["objectId"]
            title = ""
            for element in page.get("pageElements", []):
                shape = element.get("shape", {})
                placeholder = shape.get("placeholder", {})
                if placeholder.get("type") == "TITLE":
                    text_elements = shape.get("text", {}).get("textElements", [])
                    for te in text_elements:
                        if "textRun" in te:
                            title += te["textRun"].get("content", "")
            results.append({"slide_id": slide_id, "title": title.strip()})
        return results
