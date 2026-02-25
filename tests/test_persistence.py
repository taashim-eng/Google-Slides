import importlib.util
import pathlib
import shutil
import sys
import unittest

# Add scripts dir to path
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

import persistence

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

# Use a temp data dir for tests
TEST_DATA_DIR = pathlib.Path(__file__).resolve().parent / "test_data"


class TestPersistence(unittest.TestCase):
    def setUp(self) -> None:
        MODULE.PROJECTS.clear()
        # Override data dir for isolation
        self._original_data_dir = persistence.DATA_DIR
        persistence.DATA_DIR = TEST_DATA_DIR
        if TEST_DATA_DIR.exists():
            shutil.rmtree(TEST_DATA_DIR)

    def tearDown(self) -> None:
        persistence.DATA_DIR = self._original_data_dir
        if TEST_DATA_DIR.exists():
            shutil.rmtree(TEST_DATA_DIR)

    def test_save_and_load_project(self) -> None:
        pid = MODULE.start_project("Persistence test")["project_id"]
        MODULE.save_interview_answers(pid, VALID_ANSWERS)
        MODULE.generate_blueprint(pid)

        # Verify file was created
        json_path = TEST_DATA_DIR / f"{pid}.json"
        self.assertTrue(json_path.exists())

        # Load it back
        data = persistence.load_project(pid)
        self.assertIsNotNone(data)
        self.assertEqual(data["project_id"], pid)
        self.assertEqual(len(data["blueprint"]), 4)

    def test_load_nonexistent_project(self) -> None:
        result = persistence.load_project("nonexistent")
        self.assertIsNone(result)

    def test_persistence_survives_restart(self) -> None:
        """Simulate server restart by clearing PROJECTS and reloading."""
        pid = MODULE.start_project("Restart test")["project_id"]
        MODULE.save_interview_answers(pid, VALID_ANSWERS)
        MODULE.generate_blueprint(pid)

        # "Restart" — clear in-memory state
        MODULE.PROJECTS.clear()
        self.assertEqual(len(MODULE.PROJECTS), 0)

        # Reload from disk
        MODULE._load_persisted_projects()
        self.assertIn(pid, MODULE.PROJECTS)
        project = MODULE.PROJECTS[pid]
        self.assertEqual(len(project.blueprint), 4)
        self.assertIsNotNone(project.interview_answers)

    def test_load_all_projects(self) -> None:
        pid1 = MODULE.start_project("Project 1")["project_id"]
        pid2 = MODULE.start_project("Project 2")["project_id"]

        all_projects = persistence.load_all_projects()
        self.assertEqual(len(all_projects), 2)
        self.assertIn(pid1, all_projects)
        self.assertIn(pid2, all_projects)

    def test_delete_project(self) -> None:
        pid = MODULE.start_project("Delete test")["project_id"]
        json_path = TEST_DATA_DIR / f"{pid}.json"
        self.assertTrue(json_path.exists())

        persistence.delete_project(pid)
        self.assertFalse(json_path.exists())


if __name__ == "__main__":
    unittest.main()
