"""
STEP 4 — Find active TUM/LMU researchers working on the gap topic.
Uses OpenAlex ROR-based institution filtering — no extra API key needed.
"""
from __future__ import annotations
import os
import sys
import anthropic
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from scripts.openalex_client import OpenAlexClient, ROR, reconstruct_abstract
from models import Paper, Researcher, ResearchGap

client_ai = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


def run(gaps: list[ResearchGap], top_n: int = 3, subfield: str = "") -> list[dict]:
    """
    For each gap, find the top TUM/LMU researchers.
    Returns list of {gap, researchers} dicts.
    """
    print("\n[STEP 4] Finding active TUM/LMU researchers...")
    oa = OpenAlexClient(email=os.getenv("ENTREZ_EMAIL", "research@munich-scout.local"))
    results = []

    for gap in gaps:
        print(f"\n  Gap: {gap.description[:70]}...")
        researchers = []

        # Extract broad search keywords from gap + subfield (not the full gap sentence)
        search_topic = _extract_search_topic(gap, subfield)
        print(f"    Search topic: '{search_topic}'")

        for inst_name, ror_id in ROR.items():
            print(f"    Searching {inst_name}...")
            works = oa.get_institution_researchers(
                ror_id=ror_id,
                topic=search_topic,
                year_from=2019,
                max_results=40,
            )
            for work in works:
                for authorship in work.get("authorships", []):
                    # Only keep authors at this institution
                    inst_ids = [
                        i.get("ror", "")
                        for i in authorship.get("institutions", [])
                    ]
                    if not any(ror_id in iid for iid in inst_ids):
                        continue

                    author = authorship.get("author", {})
                    name = author.get("display_name", "")
                    oa_id = author.get("id", "")
                    if not name or not oa_id:
                        continue

                    # Avoid duplicates
                    if any(r.openalex_id == oa_id for r in researchers):
                        continue

                    paper = _work_to_paper(work)
                    dept = _extract_department(authorship)

                    researchers.append(Researcher(
                        name=name,
                        institution=inst_name,
                        openalex_id=oa_id,
                        recent_papers=[paper] if paper else [],
                        department=dept,
                        h_index=0,
                    ))

        # Score and rank researchers by relevance to gap
        if researchers:
            researchers = _score_researchers(researchers, gap, oa)
            researchers = sorted(researchers, key=lambda r: r.relevance_score, reverse=True)[:top_n]
            print(f"    → Top {len(researchers)} researchers:")
            for r in researchers:
                print(f"       {r.name} ({r.institution}, {r.department or 'N/A'})")
                print(f"       Score: {r.relevance_score:.1f} — {r.relevance_reason[:80]}")

        results.append({"gap": gap, "researchers": researchers})

    return results


def _score_researchers(
    researchers: list[Researcher],
    gap: ResearchGap,
    oa: OpenAlexClient,
) -> list[Researcher]:
    """Use LLM to score researcher relevance to the gap."""
    if not researchers:
        return []

    # Build researcher summaries
    summaries = []
    for i, r in enumerate(researchers):
        papers_str = "; ".join(p.title[:60] for p in r.recent_papers[:3])
        summaries.append(f"[{i}] {r.name} ({r.institution}/{r.department or 'N/A'}): {papers_str}")

    prompt = f"""Rate each researcher's relevance to this research gap:

Gap: {gap.description}
Opportunity: {gap.opportunity}

Researchers:
{chr(10).join(summaries)}

For each researcher, give:
- relevance_score: 0-10
- reason: one sentence why they are or aren't relevant

Respond ONLY with JSON:
{{"scores": [{{"index": 0, "score": 8.5, "reason": "..."}}]}}"""

    try:
        response = client_ai.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}],
        )
        import json, re
        text = next((b.text for b in response.content if b.type == "text"), "")
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            raw = match.group(0)
            # Escape unescaped quotes inside string values
            raw = re.sub(r'(?<=: ")([^"]*)"([^"]*)"([^"]*?)(?=")', r'\1\2\3', raw)
            data = json.loads(raw)
            for s in data.get("scores", []):
                idx = s.get("index", 0)
                if 0 <= idx < len(researchers):
                    researchers[idx].relevance_score = float(s.get("score", 0))
                    researchers[idx].relevance_reason = s.get("reason", "")
    except Exception as e:
        print(f"    Scoring error: {e}")

    return researchers


def _extract_search_topic(gap: ResearchGap, subfield: str = "") -> str:
    """
    Extract 3-5 broad keywords for institution search.
    Uses the subfield name + gap's related papers as anchor.
    """
    # Try to pull meaningful nouns from the subfield name
    import re
    if subfield:
        # Remove phrases like "deep learning", "for", "with", "using"
        stopwords = {"for", "with", "using", "based", "of", "the", "and", "in", "a", "an",
                     "no", "systematic", "computational", "framework", "study", "evaluation"}
        words = re.findall(r'\b[a-zA-Z]{4,}\b', subfield)
        keywords = [w for w in words if w.lower() not in stopwords][:5]
        if len(keywords) >= 2:
            return " ".join(keywords)
    # Fallback: first meaningful noun phrases from gap description
    words = re.findall(r'\b[a-zA-Z]{5,}\b', gap.description)
    stopwords = {"computational", "framework", "systematic", "proposed", "published",
                 "existing", "method", "study", "review", "analysis", "there", "which"}
    keywords = [w for w in words if w.lower() not in stopwords][:4]
    return " ".join(keywords) if keywords else "biophotonics medical imaging"


def _work_to_paper(work: dict) -> Paper | None:
    try:
        title = work.get("title") or ""
        abstract = reconstruct_abstract(work.get("abstract_inverted_index") or {})
        if not title:
            return None
        doi = work.get("doi", "")
        if doi and doi.startswith("https://doi.org/"):
            doi = doi[16:]
        authors = [
            a.get("author", {}).get("display_name", "")
            for a in work.get("authorships", [])[:5]
        ]
        journal = (work.get("primary_location") or {}).get("source", {}).get("display_name", "") or ""
        return Paper(
            title=title,
            authors=[a for a in authors if a],
            year=work.get("publication_year") or 2000,
            abstract=abstract,
            doi=doi or None,
            journal=journal,
            citation_count=work.get("cited_by_count", 0),
        )
    except Exception:
        return None


def _extract_department(authorship: dict) -> str | None:
    for inst in authorship.get("institutions", []):
        name = inst.get("display_name", "")
        if name and ("TU Munich" in name or "Ludwig" in name or "Helmholtz" in name):
            return inst.get("display_name")
        if name:
            return name
    return None
