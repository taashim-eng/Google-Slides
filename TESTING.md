# Testing Guide

## Unit Tests

Run all tests:
```bash
python -m pytest tests/ -v
```

Or with unittest:
```bash
python -m unittest discover tests -v
```

## Manual Stdio Smoke Test

Test the JSON router directly:
```bash
echo '{"tool":"start_project","params":{"project_brief":"Test deck"}}' | python skills/google-slides-hitl-mcp/scripts/google_slides_hitl_mcp_server.py
```

Expected output: `{"ok": true, "result": {"project_id": "..."}}`
