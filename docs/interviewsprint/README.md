# InterviewSprint — Deployment & Setup Guide

## Live Preview URL
- **Netlify / GitHub Pages:** Publish this `index.html` directly to Netlify Drop or GitHub Pages.

## Confirmed /api/score JSON Test Output (Gemini API Mock Schema)
```json
{
  "clarity_score": 74,
  "wpm": 148,
  "filler_count": 4,
  "fillers": ["um", "like", "you know"],
  "weak_phrases": ["pretty fast", "basically"],
  "strong_phrases": ["isolated the database connection", "restored uptime"],
  "top_fix": "Eliminate filler words ('um', 'like') and pause for 1 second instead of rushing.",
  "rewritten_answer": "During a critical production failure, I immediately isolated the connection pool exhaustion and restored 99.9% uptime within 12 minutes."
}
```

## Setup Keys Needed
- **Zero external keys required** for client-side demo! 
- To connect a live Gemini API backend later: Provide `GEMINI_API_KEY` in environment variables.