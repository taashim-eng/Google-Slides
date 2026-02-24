# 8-Question Interview

Ask these questions in order. Store answers under the matching keys.

1. `audience`
   - Who is the primary audience, and what do they already know?
2. `outcome`
   - What decision or action should this deck drive?
3. `key_points`
   - What are the 3-5 non-negotiable points that must be included?
4. `proof`
   - What evidence, metrics, case studies, or references should be used?
5. `brand_style`
   - What brand/style requirements apply (colors, tone, fonts, logo rules)?
6. `constraints`
   - What constraints exist (time, legal, compliance, confidentiality, slide count)?
7. `visual_preferences`
   - What visual formats do you prefer (charts, diagrams, timelines, product screenshots)?
8. `review_preferences`
   - How should human review work (who approves, turnaround speed, revision strictness)?

## JSON contract

```json
{
  "audience": "string",
  "outcome": "string",
  "key_points": ["string"],
  "proof": ["string"],
  "brand_style": "string",
  "constraints": "string",
  "visual_preferences": ["string"],
  "review_preferences": "string"
}
```
