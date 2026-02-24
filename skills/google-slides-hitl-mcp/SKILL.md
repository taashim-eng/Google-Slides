---
name: google-slides-hitl-mcp
description: Build and run an MCP workflow that turns a detailed prompt plus an 8-question interview into visually detailed Google Slides with human-in-the-loop review at every slide. Use when users want cross-model compatibility (ChatGPT, Gemini, Claude) for slide generation.
---

# Google Slides HITL MCP

Use this skill when the user wants an agentic workflow that creates high-quality Google Slides from a long brief, asks an 8-question discovery interview, and pauses for human review per slide.

## What to produce

1. An MCP server exposing tools for: interview, outline generation, slide drafting, visual spec generation, and per-slide review gates.
2. A provider-agnostic orchestration flow that can be called by ChatGPT, Gemini, or Claude clients.
3. A review loop where each slide requires explicit human approval (`approve`, `revise`, `skip`) before deck finalization.

## Read these references first

- Interview script and data contract: `references/interview.md`
- Per-slide HITL rubric and decision policy: `references/hitl-review.md`

## Implementation workflow

1. **Collect source brief**
   - Accept a detailed prompt containing audience, goal, tone, constraints, and desired output format.
   - Store it as `project_brief`.

2. **Run the 8-question interview**
   - Ask all 8 questions in order from `references/interview.md`.
   - Save normalized answers as JSON object `interview_answers`.
   - Do not generate slides until all questions are answered or explicitly skipped.

3. **Generate a slide blueprint**
   - Produce structured plan with one object per slide:
     - `slide_number`, `title`, `core_message`, `evidence`, `visual_type`, `layout`, `speaker_notes`, `assets_needed`.
   - Keep each slide focused on one message.

4. **Draft each slide with visual detail**
   - For each slide, generate:
     - On-slide copy (headline + support text)
     - Visual spec (chart/table/diagram/photo concept)
     - Style tokens (palette, typography scale, icon style, spacing)
     - Build instructions for Google Slides API requests

5. **Human-in-the-loop gate per slide**
   - Present draft and run rubric in `references/hitl-review.md`.
   - Require one of: `approve`, `revise`, `skip`.
   - If `revise`, capture comments and regenerate that slide only.
   - Continue sequentially until all slides have terminal state.

6. **Finalize deck**
   - Apply all approved slides to deck.
   - Emit export links and a changelog of revisions.

## MCP tool surface (minimum)

Implement these MCP tools in the server:

- `start_project(project_brief)`
- `run_interview(project_id)`
- `save_interview_answers(project_id, interview_answers)`
- `generate_blueprint(project_id)`
- `draft_slide(project_id, slide_number)`
- `review_slide(project_id, slide_number, decision, feedback)`
- `finalize_deck(project_id)`

## Cross-model compatibility requirements

To support ChatGPT, Gemini, and Claude:

- Keep MCP tools model-neutral and deterministic.
- Avoid provider-specific prompt syntax inside tool contracts.
- Keep request/response schema JSON-only with explicit enums.
- Put model-specific prompting in thin adapters, not core logic.

## Starter server

Use `scripts/google_slides_hitl_mcp_server.py` as the baseline server skeleton.

## Output quality bar

- Every slide must have clear narrative role and visual rationale.
- Visual instructions must be specific enough for reproducible rendering.
- The final deck should be presentation-ready without manual restructuring.
