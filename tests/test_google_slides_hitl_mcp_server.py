import importlib.util
import pathlib
import sys
import unittest

MODULE_PATH = (
    pathlib.Path(__file__).resolve().parents[1]
    / "skills"
    / "google-slides-hitl-mcp"
    / "scripts"
    / "google_slides_hitl_mcp_server.py"
)
SPEC = importlib.util.spec_from_file_location("google_slides_hitl_mcp_server", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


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
        answers = {
            "audience": "Executives",
            "outcome": "Approve plan",
            "key_points": ["Problem", "Solution"],
            "proof": ["Q4 growth 22%"],
            "brand_style": "Corporate",
            "constraints": "10 slides",
            "visual_preferences": ["charts"],
            "review_preferences": "Manager approval",
        }
        MODULE.save_interview_answers(self.project_id, answers)
        blueprint = MODULE.generate_blueprint(self.project_id)
        self.assertEqual(len(blueprint["slides"]), 2)

        MODULE.review_slide(self.project_id, 1, "approve", "")
        MODULE.review_slide(self.project_id, 2, "skip", "")

        result = MODULE.finalize_deck(self.project_id)
        self.assertEqual(result["status"], "finalized")


if __name__ == "__main__":
    unittest.main()
