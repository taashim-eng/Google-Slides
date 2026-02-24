# Per-Slide HITL Review Rubric

Use this rubric for every drafted slide before marking it approved.

## Checks

1. **Narrative clarity**
   - Is the core message obvious in <5 seconds?
2. **Audience fit**
   - Is language and depth appropriate for the target audience?
3. **Evidence integrity**
   - Are claims backed by the provided proof?
4. **Visual quality**
   - Does the visual choice strengthen the message?
5. **Brand compliance**
   - Does styling match constraints and brand guidance?
6. **Actionability**
   - Does the slide support the deck's intended outcome?

## Decision states

- `approve`: Slide is accepted, no further edits.
- `revise`: Slide needs changes; include actionable feedback.
- `skip`: Slide intentionally excluded from final deck.

## Review payload

```json
{
  "decision": "approve | revise | skip",
  "feedback": "string",
  "requested_changes": ["string"],
  "reviewer": "string",
  "timestamp": "ISO-8601"
}
```

## Regeneration rule

If `decision` is `revise`, regenerate only that slide while preserving approved slides unchanged.
