import importlib.util
import pathlib
import sys
import unittest

# Add scripts dir to path so persistence module can be found
SCRIPTS_DIR = (
    pathlib.Path(__file__).resolve().parents[1]
    / "skills"
    / "google-slides-hitl-mcp"
    / "scripts"
)
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

MODULE_PATH = SCRIPTS_DIR / "google_slides_hitl_mcp_server.py"
SPEC = importlib.util.spec_from_file_location("google_slides_hitl_mcp_server", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

VALID_ANSWERS = {
    "audience": "Executives",
    "outcome": "Approve plan",
    "key_points": ["Problem", "Solution"],
    "proof": ["Q4 growth 22%"],
    "brand_style": "Corporate",
    "constraints": "10 slides",
    "visual_preferences": ["charts"],
    "review_preferences": "Manager approval",
}


class TestGoogleSlidesHitlMcpServer(unittest.TestCase):
    def setUp(self) -> None:
        MODULE.PROJECTS.clear()
        self.project_id = MODULE.start_project("Detailed launch prompt")["project_id"]

    def test_run_interview_returns_8_questions(self) -> None:
        result = MODULE.run_interview(self.project_id)
        self.assertEqual(len(result["questions"]), 8)

    def test_requires_all_interview_keys(self) -> None:
        with self.assertRaises(ValueError):
            MODULE.save_interview_answers(self.project_id, {"audience": "leaders"})

    def test_happy_path_finalize(self) -> None:
        MODULE.save_interview_answers(self.project_id, VALID_ANSWERS)
        blueprint = MODULE.generate_blueprint(self.project_id)
        # Title slide + 2 content slides + closing slide = 4
        self.assertEqual(len(blueprint["slides"]), 4)

        for slide in blueprint["slides"]:
            MODULE.draft_slide(self.project_id, slide["slide_number"])
            MODULE.review_slide(self.project_id, slide["slide_number"], "approve", "")

        result = MODULE.finalize_deck(self.project_id)
        self.assertEqual(result["status"], "finalized")
        self.assertEqual(result["slides_approved"], 4)


class TestErrorPaths(unittest.TestCase):
    def setUp(self) -> None:
        MODULE.PROJECTS.clear()
        self.project_id = MODULE.start_project("Test project")["project_id"]

    def test_run_interview_missing_project(self) -> None:
        with self.assertRaises(KeyError):
            MODULE.run_interview("nonexistent-id")

    def test_save_answers_missing_project(self) -> None:
        with self.assertRaises(KeyError):
            MODULE.save_interview_answers("nonexistent-id", VALID_ANSWERS)

    def test_generate_blueprint_no_answers(self) -> None:
        with self.assertRaises(ValueError):
            MODULE.generate_blueprint(self.project_id)

    def test_draft_slide_invalid_number(self) -> None:
        MODULE.save_interview_answers(self.project_id, VALID_ANSWERS)
        MODULE.generate_blueprint(self.project_id)
        with self.assertRaises(StopIteration):
            MODULE.draft_slide(self.project_id, 99)

    def test_review_slide_invalid_decision(self) -> None:
        MODULE.save_interview_answers(self.project_id, VALID_ANSWERS)
        MODULE.generate_blueprint(self.project_id)
        MODULE.draft_slide(self.project_id, 1)
        with self.assertRaises(ValueError):
            MODULE.review_slide(self.project_id, 1, "reject")

    def test_finalize_deck_unresolved_slides(self) -> None:
        MODULE.save_interview_answers(self.project_id, VALID_ANSWERS)
        MODULE.generate_blueprint(self.project_id)
        MODULE.draft_slide(self.project_id, 1)
        with self.assertRaises(ValueError):
            MODULE.finalize_deck(self.project_id)


class TestRevisionCycle(unittest.TestCase):
    def setUp(self) -> None:
        MODULE.PROJECTS.clear()
        self.project_id = MODULE.start_project("Revision test")["project_id"]
        MODULE.save_interview_answers(self.project_id, VALID_ANSWERS)
        MODULE.generate_blueprint(self.project_id)

    def test_revision_cycle(self) -> None:
        # Draft slide 2 (first content slide)
        result = MODULE.draft_slide(self.project_id, 2)
        self.assertEqual(result["slide_number"], 2)

        # Revise it
        result = MODULE.review_slide(
            self.project_id, 2, "revise", "needs more data",
            requested_changes=["add Q4 metrics"],
        )
        self.assertEqual(result["status"], "needs_revision")

        # Re-draft after revision — should incorporate feedback
        result = MODULE.draft_slide(self.project_id, 2)
        self.assertIn("needs more data", result["content"]["body_text"])

        # Approve the revised version
        result = MODULE.review_slide(self.project_id, 2, "approve")
        self.assertEqual(result["status"], "approved")

        # Verify revision history has 2 entries
        project = MODULE.PROJECTS[self.project_id]
        slide = next(s for s in project.blueprint if s.slide_number == 2)
        self.assertEqual(len(slide.revisions), 2)
        self.assertEqual(slide.revisions[0]["decision"], "revise")
        self.assertEqual(slide.revisions[0]["feedback"], "needs more data")
        self.assertEqual(slide.revisions[0]["requested_changes"], ["add Q4 metrics"])
        self.assertEqual(slide.revisions[1]["decision"], "approve")


class TestStdioRouter(unittest.TestCase):
    def setUp(self) -> None:
        MODULE.PROJECTS.clear()

    def test_unknown_tool(self) -> None:
        result = MODULE.handle_request({"tool": "fake_tool"})
        self.assertFalse(result["ok"])
        self.assertIn("unknown tool", result["error"])

    def test_missing_tool_key(self) -> None:
        result = MODULE.handle_request({})
        self.assertFalse(result["ok"])
        self.assertIn("unknown tool: None", result["error"])

    def test_start_project_via_router(self) -> None:
        result = MODULE.handle_request({
            "tool": "start_project",
            "params": {"project_brief": "Test via router"},
        })
        self.assertTrue(result["ok"])
        self.assertIn("project_id", result["result"])

    def test_error_propagation(self) -> None:
        result = MODULE.handle_request({
            "tool": "run_interview",
            "params": {"project_id": "nonexistent"},
        })
        self.assertFalse(result["ok"])
        self.assertIn("nonexistent", result["error"])


class TestBlueprintRichness(unittest.TestCase):
    def setUp(self) -> None:
        MODULE.PROJECTS.clear()
        self.project_id = MODULE.start_project("Rich blueprint test")["project_id"]

    def test_blueprint_includes_title_and_closing_slides(self) -> None:
        MODULE.save_interview_answers(self.project_id, VALID_ANSWERS)
        blueprint = MODULE.generate_blueprint(self.project_id)
        slides = blueprint["slides"]
        # Title + 2 content + closing = 4
        self.assertEqual(len(slides), 4)
        # First slide is title
        self.assertEqual(slides[0]["layout"], "full_visual")
        # Last slide is closing
        self.assertIn("Next Steps", slides[-1]["title"])

    def test_blueprint_evidence_mapping(self) -> None:
        answers = dict(VALID_ANSWERS)
        answers["key_points"] = ["Q4 performance review", "Future plans"]
        answers["proof"] = ["Q4 growth 22%", "2027 roadmap draft"]
        MODULE.save_interview_answers(self.project_id, answers)
        blueprint = MODULE.generate_blueprint(self.project_id)
        slides = blueprint["slides"]
        # Content slide 1 (index 1) should have Q4 evidence
        q4_slide = slides[1]
        self.assertTrue(any("Q4" in e for e in q4_slide["evidence"]))

    def test_blueprint_visual_type_from_preferences(self) -> None:
        answers = dict(VALID_ANSWERS)
        answers["visual_preferences"] = ["diagrams", "timelines"]
        MODULE.save_interview_answers(self.project_id, answers)
        blueprint = MODULE.generate_blueprint(self.project_id)
        # Content slides with evidence should have diagram visual_type
        content_slides = [s for s in blueprint["slides"] if s.get("evidence")]
        for s in content_slides:
            self.assertEqual(s["visual_type"], "diagram")

    def test_blueprint_speaker_notes_generated(self) -> None:
        MODULE.save_interview_answers(self.project_id, VALID_ANSWERS)
        blueprint = MODULE.generate_blueprint(self.project_id)
        for slide in blueprint["slides"]:
            self.assertTrue(len(slide["speaker_notes"]) > 0)


class TestDraftSlideContext(unittest.TestCase):
    def setUp(self) -> None:
        MODULE.PROJECTS.clear()
        self.project_id = MODULE.start_project("Draft context test")["project_id"]
        MODULE.save_interview_answers(self.project_id, VALID_ANSWERS)
        MODULE.generate_blueprint(self.project_id)

    def test_draft_slide_uses_brand_style(self) -> None:
        result = MODULE.draft_slide(self.project_id, 2)
        style = result["visual_spec"]["style_tokens"]
        # Corporate brand should have navy-blue
        self.assertIn("navy", style["palette"].lower())

    def test_draft_slide_includes_content(self) -> None:
        result = MODULE.draft_slide(self.project_id, 2)
        self.assertIn("headline", result["content"])
        self.assertIn("body_text", result["content"])
        self.assertIn("speaker_notes", result["content"])

    def test_draft_slide_sets_status_to_in_review(self) -> None:
        result = MODULE.draft_slide(self.project_id, 2)
        self.assertEqual(result["status"], "in_review")


class TestReviewPayload(unittest.TestCase):
    def setUp(self) -> None:
        MODULE.PROJECTS.clear()
        self.project_id = MODULE.start_project("Review payload test")["project_id"]
        MODULE.save_interview_answers(self.project_id, VALID_ANSWERS)
        MODULE.generate_blueprint(self.project_id)
        MODULE.draft_slide(self.project_id, 2)

    def test_review_payload_structure(self) -> None:
        MODULE.review_slide(
            self.project_id, 2, "revise",
            feedback="too wordy",
            requested_changes=["shorten body text", "add chart"],
            reviewer="manager",
        )
        project = MODULE.PROJECTS[self.project_id]
        slide = next(s for s in project.blueprint if s.slide_number == 2)
        rev = slide.revisions[0]
        self.assertEqual(rev["decision"], "revise")
        self.assertEqual(rev["feedback"], "too wordy")
        self.assertEqual(rev["requested_changes"], ["shorten body text", "add chart"])
        self.assertEqual(rev["reviewer"], "manager")
        self.assertTrue(len(rev["timestamp"]) > 0)


class TestUtilityTools(unittest.TestCase):
    def setUp(self) -> None:
        MODULE.PROJECTS.clear()

    def test_list_projects(self) -> None:
        MODULE.start_project("Project A")
        MODULE.start_project("Project B")
        result = MODULE.list_projects()
        self.assertEqual(len(result["projects"]), 2)

    def test_get_project_status(self) -> None:
        pid = MODULE.start_project("Status test")["project_id"]
        MODULE.save_interview_answers(pid, VALID_ANSWERS)
        MODULE.generate_blueprint(pid)
        result = MODULE.get_project_status(pid)
        self.assertFalse(result["finalized"])
        self.assertTrue(result["has_interview"])
        self.assertEqual(len(result["slides"]), 4)


if __name__ == "__main__":
    unittest.main()
