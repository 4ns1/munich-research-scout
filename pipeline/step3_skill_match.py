"""
STEP 3 — Match research gaps to K-Dense-AI/claude-scientific-skills.
Fetches live skill list from GitHub, then uses LLM to match.
"""
from __future__ import annotations
import json
import os
import sys
import re
import requests
import anthropic
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from models import ResearchGap

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

REPO_API = "https://api.github.com/repos/K-Dense-AI/claude-scientific-skills/contents/scientific-skills"

# Fallback skill categories if GitHub is unreachable
SKILL_CATEGORIES = {
    "medical-imaging": "Medical Imaging & Digital Pathology — DICOM, WSI analysis, radiology, segmentation, pathology",
    "healthcare-ai": "Healthcare AI & Clinical ML — EHR, physiological signals, clinical prediction, diagnosis",
    "machine-learning": "Machine Learning & AI — deep learning, time series, Bayesian methods, model interpretability",
    "data-analysis": "Data Analysis & Visualization — statistics, network analysis, publication figures, EDA",
    "clinical-research": "Clinical Research & Precision Medicine — trials, pharmacogenomics, drug safety, treatment planning",
    "bioinformatics": "Bioinformatics & Genomics — scRNA-seq, variant annotation, phylogenetics, sequence analysis",
    "proteomics": "Proteomics & Mass Spectrometry — LC-MS/MS, peptide ID, protein quantification",
    "cheminformatics": "Cheminformatics & Drug Discovery — molecular docking, ADMET, virtual screening",
    "physics": "Physics & Astronomy — symbolic math, physics computations, signal processing",
    "literature-review": "Scientific Communication — literature review, peer review, citation management, writing",
    "multi-omics": "Multi-omics & Systems Biology — pathway analysis, network biology, data integration",
    "materials-science": "Materials Science & Chemistry — crystal structure, computational chemistry",
    "engineering": "Engineering & Simulation — optimization, systems modeling, process simulation",
    "geospatial": "Geospatial Science — satellite imagery, GIS, terrain analysis",
    "lab-automation": "Laboratory Automation — liquid handling, LIMS, workflow automation",
    "protein-engineering": "Protein Engineering & Design — structure prediction, sequence design",
    "research-methodology": "Research Methodology — hypothesis generation, grant writing, brainstorming",
}


def run(gaps: list[ResearchGap]) -> list[ResearchGap]:
    print("\n[STEP 3] Matching gaps to scientific skills...")

    skills = _fetch_skills_from_github()
    skills_str = "\n".join(f"  - {k}: {v}" for k, v in skills.items())
    gaps_str = "\n".join(f"  [{i+1}] {g.description}" for i, g in enumerate(gaps))

    prompt = f"""You are matching research gaps to available computational tools/skills.

**Available skills (from K-Dense-AI/claude-scientific-skills):**
{skills_str}

**Research gaps to match:**
{gaps_str}

For each gap, identify 1–3 skills that could directly help address it computationally.
Be specific about HOW each skill would be used.

Respond ONLY with valid JSON:
{{
  "matches": [
    {{
      "gap_index": 0,
      "skills": ["skill-key-1", "skill-key-2"],
      "reasons": ["How skill 1 helps", "How skill 2 helps"]
    }}
  ]
}}"""

    try:
        response = client.messages.create(
            model="claude-opus-4-6",
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        text = next((b.text for b in response.content if b.type == "text"), "")
        data = json.loads(_extract_json(text))
        for match in data.get("matches", []):
            idx = match.get("gap_index", 0)
            if 0 <= idx < len(gaps):
                gaps[idx].matched_skills = match.get("skills", [])
                gaps[idx].matched_skill_reasons = match.get("reasons", [])

        for g in gaps:
            print(f"  → {g.description[:70]}...")
            for s, r in zip(g.matched_skills, g.matched_skill_reasons):
                print(f"       [{s}] {r[:80]}")
        return gaps
    except Exception as e:
        print(f"  Skill matching error: {e}")
        return gaps


def _fetch_skills_from_github() -> dict[str, str]:
    """Fetch live skill list from GitHub repo."""
    try:
        r = requests.get(REPO_API, timeout=10,
                         headers={"Accept": "application/vnd.github.v3+json"})
        if r.status_code == 200:
            items = r.json()
            skills = {}
            for item in items:
                if item.get("type") == "dir":
                    name = item["name"]
                    # Use fallback description if available, else use name
                    desc = SKILL_CATEGORIES.get(name, name.replace("-", " ").title())
                    skills[name] = desc
            if skills:
                print(f"  → Fetched {len(skills)} skills from GitHub")
                return skills
    except Exception as e:
        print(f"  GitHub fetch failed ({e}), using fallback skill list")
    return SKILL_CATEGORIES


def _extract_json(text: str) -> str:
    match = re.search(r"\{[\s\S]*\}", text)
    return match.group(0) if match else text
