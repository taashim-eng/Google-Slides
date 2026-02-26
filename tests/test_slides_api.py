"""Tests for Google Slides API client with mocked API calls."""
import pathlib
import sys
import unittest
from unittest.mock import MagicMock, patch, PropertyMock

# Add scripts dir to path
SCRIPTS_DIR = (
    pathlib.Path(__file__).resolve().parents[1]
    / "skills"
    / "google-slides-hitl-mcp"
    / "scripts"
)
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from slides_api import SlidesClient, LAYOUT_MAP


class TestSlidesClientCreatePresentation(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_creds = MagicMock()
        with patch("slides_api.build") as mock_build:
            self.mock_slides = MagicMock()
            self.mock_drive = MagicMock()
            mock_build.side_effect = lambda api, version, credentials: (
                self.mock_slides if api == "slides" else self.mock_drive
            )
            self.client = SlidesClient(self.mock_creds)

    def test_create_presentation(self) -> None:
        self.mock_slides.presentations().create().execute.return_value = {
            "presentationId": "test-pres-123"
        }
        result = self.client.create_presentation("Test Deck")
        self.assertEqual(result, "test-pres-123")

    def test_share_presentation_anyone(self) -> None:
        self.mock_drive.permissions().create().execute.return_value = {}
        url = self.client.share_presentation("pres-123")
        self.assertIn("pres-123", url)
        self.assertIn("docs.google.com", url)

    def test_share_presentation_email(self) -> None:
        self.mock_drive.permissions().create().execute.return_value = {}
        url = self.client.share_presentation("pres-123", email="user@example.com")
        self.assertIn("pres-123", url)

    def test_get_presentation_url(self) -> None:
        url = self.client.get_presentation_url("abc123")
        self.assertEqual(url, "https://docs.google.com/presentation/d/abc123/edit")


class TestBuildSlideRequests(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_creds = MagicMock()
        with patch("slides_api.build"):
            self.client = SlidesClient(self.mock_creds)

    def test_creates_slide_with_correct_layout(self) -> None:
        slide = {
            "slide_number": 1,
            "title": "Test Slide",
            "core_message": "Test message",
            "layout": "title_body",
            "content": {"headline": "Test", "body_text": "Body"},
        }
        requests = self.client._build_slide_requests(slide)
        self.assertEqual(len(requests), 1)
        create_req = requests[0]["createSlide"]
        self.assertEqual(
            create_req["slideLayoutReference"]["predefinedLayout"],
            "TITLE_AND_BODY",
        )

    def test_layout_mapping(self) -> None:
        for layout_name, expected in LAYOUT_MAP.items():
            slide = {
                "slide_number": 1,
                "title": "Test",
                "layout": layout_name,
                "content": {},
            }
            requests = self.client._build_slide_requests(slide)
            actual = requests[0]["createSlide"]["slideLayoutReference"]["predefinedLayout"]
            self.assertEqual(actual, expected, f"Layout {layout_name} should map to {expected}")

    def test_stores_pending_text_inserts(self) -> None:
        slide = {
            "slide_number": 2,
            "title": "Content Slide",
            "core_message": "Key message",
            "layout": "title_body",
            "content": {
                "headline": "My Title",
                "body_text": "My body text",
                "speaker_notes": "Say this",
                "bullet_points": ["Point 1", "Point 2"],
            },
            "speaker_notes": "Fallback notes",
        }
        self.client._build_slide_requests(slide)
        pending = self.client._pending_text_inserts
        self.assertIsNotNone(pending)
        self.assertEqual(pending["headline"], "My Title")
        self.assertIn("My body text", pending["body"])
        self.assertIn("Point 1", pending["body"])


class TestApiRetry(unittest.TestCase):
    def test_retry_on_429(self) -> None:
        from api_retry import with_retry
        from googleapiclient.errors import HttpError

        call_count = 0

        def flaky_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                resp = MagicMock()
                resp.status = 429
                raise HttpError(resp, b"rate limited")
            return "success"

        with patch("api_retry.time.sleep"):
            result = with_retry(flaky_func, max_retries=3, backoff_base=0.01)
        self.assertEqual(result, "success")
        self.assertEqual(call_count, 3)

    def test_retry_exhausted(self) -> None:
        from api_retry import with_retry
        from googleapiclient.errors import HttpError

        def always_fail():
            resp = MagicMock()
            resp.status = 500
            raise HttpError(resp, b"server error")

        with patch("api_retry.time.sleep"):
            with self.assertRaises(HttpError):
                with_retry(always_fail, max_retries=2, backoff_base=0.01)

    def test_non_retriable_error_raises_immediately(self) -> None:
        from api_retry import with_retry
        from googleapiclient.errors import HttpError

        call_count = 0

        def not_found():
            nonlocal call_count
            call_count += 1
            resp = MagicMock()
            resp.status = 404
            raise HttpError(resp, b"not found")

        with patch("api_retry.time.sleep"):
            with self.assertRaises(HttpError):
                with_retry(not_found, max_retries=3)
        self.assertEqual(call_count, 1)


class TestInsertImage(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_creds = MagicMock()
        with patch("slides_api.build") as mock_build:
            self.mock_slides = MagicMock()
            self.mock_drive = MagicMock()
            mock_build.side_effect = lambda api, version, credentials: (
                self.mock_slides if api == "slides" else self.mock_drive
            )
            self.client = SlidesClient(self.mock_creds)

    def test_insert_image_returns_object_id(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        obj_id = self.client.insert_image("pres-1", "slide-1", "https://example.com/img.png")
        self.assertTrue(obj_id.startswith("img_"))

    def test_insert_image_sends_create_image_request(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        self.client.insert_image("pres-1", "slide-1", "https://example.com/img.png", 1, 2, 4, 3)
        # Verify batchUpdate was called
        self.mock_slides.presentations().batchUpdate.assert_called()

    def test_insert_image_custom_position(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        obj_id = self.client.insert_image(
            "pres-1", "slide-1", "https://example.com/img.png",
            x=2, y=3, width=6, height=4,
        )
        self.assertIsNotNone(obj_id)


class TestSetBackgroundImage(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_creds = MagicMock()
        with patch("slides_api.build") as mock_build:
            self.mock_slides = MagicMock()
            self.mock_drive = MagicMock()
            mock_build.side_effect = lambda api, version, credentials: (
                self.mock_slides if api == "slides" else self.mock_drive
            )
            self.client = SlidesClient(self.mock_creds)

    def test_set_background_image(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        self.client.set_background_image("pres-1", "slide-1", "https://example.com/bg.png")
        self.mock_slides.presentations().batchUpdate.assert_called()

    def test_set_background_color(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        self.client.set_background_color("pres-1", "slide-1", {"red": 0.1, "green": 0.2, "blue": 0.3})
        self.mock_slides.presentations().batchUpdate.assert_called()


class TestCreateShape(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_creds = MagicMock()
        with patch("slides_api.build") as mock_build:
            self.mock_slides = MagicMock()
            self.mock_drive = MagicMock()
            mock_build.side_effect = lambda api, version, credentials: (
                self.mock_slides if api == "slides" else self.mock_drive
            )
            self.client = SlidesClient(self.mock_creds)

    def test_create_shape_returns_id(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        obj_id = self.client.create_shape("pres-1", "slide-1")
        self.assertTrue(obj_id.startswith("shape_"))

    def test_create_shape_with_text_and_fill(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        obj_id = self.client.create_shape(
            "pres-1", "slide-1",
            shape_type="ROUND_RECTANGLE",
            text="Hello World",
            fill_color={"red": 0.2, "green": 0.5, "blue": 0.8},
            bold=True,
        )
        self.assertTrue(obj_id.startswith("shape_"))

    def test_create_shape_no_fill_no_text(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        obj_id = self.client.create_shape("pres-1", "slide-1", shape_type="ELLIPSE")
        self.assertIsNotNone(obj_id)


class TestCreateConnector(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_creds = MagicMock()
        with patch("slides_api.build") as mock_build:
            self.mock_slides = MagicMock()
            self.mock_drive = MagicMock()
            mock_build.side_effect = lambda api, version, credentials: (
                self.mock_slides if api == "slides" else self.mock_drive
            )
            self.client = SlidesClient(self.mock_creds)

    def test_create_connector_returns_id(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        obj_id = self.client.create_connector("pres-1", "slide-1", "shape_a", "shape_b")
        self.assertTrue(obj_id.startswith("conn_"))

    def test_create_connector_with_custom_style(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        obj_id = self.client.create_connector(
            "pres-1", "slide-1", "shape_a", "shape_b",
            connector_type="CURVED",
            line_color={"red": 1.0, "green": 0.0, "blue": 0.0},
            weight=3.0,
            dash_style="DASH",
            end_arrow="STEALTH_ARROW",
        )
        self.assertTrue(obj_id.startswith("conn_"))


class TestCreateLine(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_creds = MagicMock()
        with patch("slides_api.build") as mock_build:
            self.mock_slides = MagicMock()
            self.mock_drive = MagicMock()
            mock_build.side_effect = lambda api, version, credentials: (
                self.mock_slides if api == "slides" else self.mock_drive
            )
            self.client = SlidesClient(self.mock_creds)

    def test_create_line_returns_id(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        obj_id = self.client.create_line("pres-1", "slide-1", 1, 1, 5, 3)
        self.assertTrue(obj_id.startswith("line_"))

    def test_create_line_with_arrow(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        obj_id = self.client.create_line(
            "pres-1", "slide-1", 1, 1, 5, 1,
            end_arrow="OPEN_ARROW", weight=2.0,
        )
        self.assertTrue(obj_id.startswith("line_"))


class TestGroupElements(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_creds = MagicMock()
        with patch("slides_api.build") as mock_build:
            self.mock_slides = MagicMock()
            self.mock_drive = MagicMock()
            mock_build.side_effect = lambda api, version, credentials: (
                self.mock_slides if api == "slides" else self.mock_drive
            )
            self.client = SlidesClient(self.mock_creds)

    def test_group_elements_returns_id(self) -> None:
        self.mock_slides.presentations().batchUpdate().execute.return_value = {}
        group_id = self.client.group_elements("pres-1", "slide-1", ["shape_a", "shape_b"])
        self.assertTrue(group_id.startswith("grp_"))


class TestGetSlideIds(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_creds = MagicMock()
        with patch("slides_api.build") as mock_build:
            self.mock_slides = MagicMock()
            self.mock_drive = MagicMock()
            mock_build.side_effect = lambda api, version, credentials: (
                self.mock_slides if api == "slides" else self.mock_drive
            )
            self.client = SlidesClient(self.mock_creds)

    def test_get_slide_ids(self) -> None:
        self.mock_slides.presentations().get().execute.return_value = {
            "slides": [
                {
                    "objectId": "slide-1",
                    "pageElements": [{
                        "objectId": "title-1",
                        "shape": {
                            "placeholder": {"type": "TITLE"},
                            "text": {
                                "textElements": [
                                    {"textRun": {"content": "Slide One"}}
                                ]
                            },
                        },
                    }],
                },
                {
                    "objectId": "slide-2",
                    "pageElements": [],
                },
            ]
        }
        result = self.client.get_slide_ids("pres-1")
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["slide_id"], "slide-1")
        self.assertEqual(result[0]["title"], "Slide One")
        self.assertEqual(result[1]["slide_id"], "slide-2")
        self.assertEqual(result[1]["title"], "")


class TestFinalizeWithGoogleSlides(unittest.TestCase):
    """Test finalize_deck with create_google_slides flag (mocked API)."""

    def setUp(self) -> None:
        # Import the server module
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "google_slides_hitl_mcp_server",
            SCRIPTS_DIR / "google_slides_hitl_mcp_server.py",
        )
        self.server = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = self.server
        spec.loader.exec_module(self.server)
        self.server.PROJECTS.clear()

        # Set up a project ready to finalize
        self.pid = self.server.start_project("API Test Deck")["project_id"]
        answers = {
            "audience": "Engineers",
            "outcome": "Learn API",
            "key_points": ["Architecture", "Implementation"],
            "proof": ["benchmark data"],
            "brand_style": "Corporate",
            "constraints": "5 slides",
            "visual_preferences": ["diagrams"],
            "review_preferences": "Self review",
        }
        self.server.save_interview_answers(self.pid, answers)
        self.server.generate_blueprint(self.pid)
        for slide in self.server.PROJECTS[self.pid].blueprint:
            self.server.draft_slide(self.pid, slide.slide_number)
            self.server.review_slide(self.pid, slide.slide_number, "approve")

    def test_finalize_without_google_slides(self) -> None:
        result = self.server.finalize_deck(self.pid, create_google_slides=False)
        self.assertEqual(result["status"], "finalized")
        self.assertNotIn("presentation_id", result)

    def test_finalize_with_google_slides_no_credentials(self) -> None:
        """When credentials aren't configured, should return error gracefully."""
        # Reset finalized flag to allow re-finalize
        self.server.PROJECTS[self.pid].finalized = False
        result = self.server.finalize_deck(self.pid, create_google_slides=True)
        self.assertEqual(result["status"], "finalized")
        # Should have an error since no credentials are configured
        self.assertIn("google_slides_error", result)


if __name__ == "__main__":
    unittest.main()
