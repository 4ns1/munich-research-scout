"""
STEP 0 — Profile-driven field exploration.
No topic input needed. Reads user profile, finds what TUM/LMU/HMGU
researchers are actively publishing, then identifies the most
promising sub-fields to investigate for gaps.
"""
from __future__ import annotations
import json
import os
import re
import sys
import anthropic
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from scripts.openalex_client import OpenAlexClient, ROR, reconstruct_abstract
from models import Paper

client_ai = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


def run(profile: dict, year_from: int = 2021, max_subfields: int = 4) -> list[str]:
    """
    1. Search OpenAlex for TUM/LMU/HMGU papers matching the profile
    2. Extract active sub-fields via LLM
    3. Return top sub-fields as research_area strings for Step 1

    Returns: list of specific research areas to investigate
    """
    print("\n[STEP 0] Exploring field based on your profile...")
    print(f"  Background: {profile['background']}")

    oa = OpenAlexClient(email=os.getenv("ENTREZ_EMAIL", "research@munich-scout.local"))

    # Search each institution for papers matching profile interests
    all_works = []
    for inst_name in profile.get("target_institutions", ["TUM", "LMU"]):
        ror_id = ROR.get(inst_name)
        if not ror_id:
            continue
        # Use the broad background as search term
        broad_query = " ".join(profile["interests"][:4])
        print(f"  → Scanning {inst_name} publications ({year_from}+)...")
        works = oa.get_institution_researchers(
            ror_id=ror_id,
            topic=broad_query,
            year_from=year_from,
            max_results=80,
        )
        all_works.extend(works)
        print(f"     {len(works)} papers found at {inst_name}")

    if not all_works:
        print("  No works found — falling back to profile interests")
        return profile["interests"][:max_subfields]

    # Build a summary of what Munich is actually publishing
    munich_summary = _summarize_works(all_works[:60])

    # Use LLM to identify the most promising sub-fields
    subfields = _identify_subfields(profile, munich_summary, max_subfields)

    print(f"\n  Identified {len(subfields)} sub-fields to investigate:")
    for i, sf in enumerate(subfields, 1):
        print(f"    {i}. {sf}")

    return subfields


def _summarize_works(works: list[dict]) -> str:
    lines = []
    for w in works[:60]:
        title = w.get("title") or ""
        year = w.get("publication_year") or ""
        concepts = [c.get("display_name", "") for c in w.get("concepts", [])[:3]]
        abstract = reconstruct_abstract(w.get("abstract_inverted_index") or {})[:150]
        if title:
            lines.append(f"• {title} ({year}) [{', '.join(concepts)}]\n  {abstract}")
    return "\n\n".join(lines[:40])


def _identify_subfields(profile: dict, munich_summary: str, max_subfields: int) -> list[str]:
    prompt = f"""You are analyzing what researchers at TUM/LMU/HMGU Munich are currently publishing,
and identifying the most promising specific sub-fields that match a researcher's profile.

**Researcher profile:**
Background: {profile['background']}
Interests: {', '.join(profile['interests'])}
Methods: {', '.join(profile.get('methods', []))}
Goal: {profile['goal']}

**What Munich researchers are currently publishing (sample):**
{munich_summary}

---

Based on the overlap between the researcher's profile and Munich's active research,
identify {max_subfields} HIGHLY SPECIFIC research niches that:
1. Match the researcher's background and methods
2. Are actively researched at TUM/LMU/HMGU (evidenced above)
3. Are narrow enough that fewer than 5 review papers likely exist on this EXACT topic
   BAD (too broad): "optical coherence tomography", "laser spectroscopy", "THz spectroscopy"
   GOOD (specific niche): "line-field confocal OCT for basal cell carcinoma margin delineation",
   "autofluorescence-guided LIF spectroscopy for intraoperative glioma detection",
   "THz reflectometry for burn wound depth assessment",
   "grating-based X-ray phase contrast CT for ex-vivo breast tissue virtual histology"

Return ONLY valid JSON:
{{
  "subfields": [
    {{
      "area": "specific research area string for literature search",
      "rationale": "why this is a promising match (one sentence)"
    }}
  ]
}}"""

    try:
        response = client_ai.messages.create(
            model="claude-opus-4-6",
            max_tokens=8000,
            thinking={"type": "adaptive"},
            messages=[{"role": "user", "content": prompt}],
        )
        text = next((b.text for b in response.content if b.type == "text"), "")
        data = json.loads(_extract_json(text))
        subfields = []
        for sf in data.get("subfields", []):
            area = sf.get("area", "")
            rationale = sf.get("rationale", "")
            if area:
                subfields.append(area)
                print(f"  → {area}")
                print(f"     {rationale}")
        return subfields[:max_subfields]
    except Exception as e:
        print(f"  Subfield identification error: {e}")
        # Fallback: use profile interests directly
        return profile["interests"][:max_subfields]


def _extract_json(text: str) -> str:
    match = re.search(r"\{[\s\S]*\}", text)
    return match.group(0) if match else text
