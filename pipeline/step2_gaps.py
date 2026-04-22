"""
STEP 2 — Gap analysis via LLM.
Identifies concrete research gaps from the literature corpus.
"""
from __future__ import annotations
import json
import os
import sys
import re
import anthropic
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from models import Paper, ResearchGap

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


def run(
    research_area: str,
    existing_reviews: list[Paper],
    recent_papers: list[Paper],
    saturation: float,
    market_summary: str,
) -> list[ResearchGap]:
    print("\n[STEP 2] Identifying research gaps (LLM + extended thinking)...")

    corpus = _build_corpus(existing_reviews[:10], recent_papers[:40])

    prompt = f"""You are an expert scientific researcher performing a rigorous gap analysis.

**Research area:** {research_area}
**Market context:** {market_summary}
**Field saturation:** {saturation:.1f}/1.0 (0=empty, 1=saturated)

**Existing reviews (already published — do NOT propose these):**
{_format_reviews(existing_reviews[:10])}

**Recent papers in the field:**
{corpus}

---

Identify 4–6 SPECIFIC research gaps that:
1. Are NOT already covered by the existing reviews listed above
2. Can be addressed with computational methods or data analysis (no new wet-lab experiments needed)
3. Are clinically or translationally relevant
4. Would make a publishable original contribution

For each gap, be CONCRETE: name the specific method, disease, or comparison that is missing.
Avoid vague gaps like "more research is needed".

Respond ONLY with valid JSON:
{{
  "gaps": [
    {{
      "description": "Specific one-sentence gap description",
      "evidence": ["Which papers imply this gap and how"],
      "opportunity": "Exactly what a new paper could contribute",
      "risk_level": "low|medium|high",
      "related_papers": ["Author Year", "Author Year"]
    }}
  ]
}}"""

    try:
        response = client.messages.create(
            model="claude-opus-4-6",
            max_tokens=8000,
            thinking={"type": "adaptive"},
            messages=[{"role": "user", "content": prompt}],
        )
        text = next((b.text for b in response.content if b.type == "text"), "")
        data = json.loads(_extract_json(text))
        gaps = []
        for g in data.get("gaps", []):
            gaps.append(ResearchGap(
                description=g.get("description", ""),
                evidence=g.get("evidence", []),
                opportunity=g.get("opportunity", ""),
                risk_level=g.get("risk_level", "medium"),
                related_papers=g.get("related_papers", []),
            ))
        print(f"  → {len(gaps)} gaps identified")
        for g in gaps:
            print(f"     [{g.risk_level.upper()}] {g.description[:90]}...")
        return gaps
    except Exception as e:
        print(f"  Gap analysis error: {e}")
        return []


def _build_corpus(reviews: list[Paper], papers: list[Paper]) -> str:
    lines = []
    for p in papers[:40]:
        snippet = p.abstract[:200].replace("\n", " ")
        lines.append(f"• {p.short_ref()} — {p.title[:80]}\n  {snippet}...")
    return "\n\n".join(lines)


def _format_reviews(reviews: list[Paper]) -> str:
    if not reviews:
        return "  (none found)"
    return "\n".join(
        f"  - {p.short_ref()}: {p.title[:80]} [{p.citation_count} citations]"
        for p in reviews
    )


def _extract_json(text: str) -> str:
    match = re.search(r"\{[\s\S]*\}", text)
    return match.group(0) if match else text
