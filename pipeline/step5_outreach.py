"""
STEP 5 — Generate personalized outreach letters.
One letter per researcher, referencing their actual recent papers.
"""
from __future__ import annotations
import os
import sys
import anthropic
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from models import Researcher, ResearchGap, OutreachLetter

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

SENDER_PROFILE = """Background: Biomedical physics, laser diagnostics, medical imaging,
biophotonics, translational research. Interests: OCT, LIF spectroscopy, THz,
phase-contrast imaging, photoacoustics, FLASH radiotherapy dosimetry."""


def run(gap_researcher_pairs: list[dict], output_dir: str = "output") -> list[OutreachLetter]:
    print("\n[STEP 5] Generating outreach letters...")
    os.makedirs(output_dir, exist_ok=True)
    letters = []

    seen_researchers: set[str] = set()

    for pair in gap_researcher_pairs:
        gap: ResearchGap = pair["gap"]
        researchers: list[Researcher] = pair["researchers"]

        for researcher in researchers:
            if researcher.relevance_score < 4.0:
                continue
            # One letter per researcher (best gap match)
            if researcher.name in seen_researchers:
                continue
            seen_researchers.add(researcher.name)

            letter = _generate_letter(researcher, gap)
            letters.append(letter)

            safe_name = researcher.name.replace(" ", "_").replace("/", "_")
            path = os.path.join(output_dir, f"letter_{safe_name}.txt")
            _save_letter(letter, path)

    print(f"  → {len(letters)} letters generated")
    return letters


def _generate_letter(researcher: Researcher, gap: ResearchGap) -> OutreachLetter:
    recent_papers_str = "\n".join(
        f"  - {p.title} ({p.year}, {p.journal or 'N/A'})"
        for p in researcher.recent_papers[:3]
    ) or "  (no recent papers found)"

    skills_str = "\n".join(
        f"  - [{s}]: {r}"
        for s, r in zip(gap.matched_skills, gap.matched_skill_reasons)
    ) or "  (computational analysis)"

    prompt = f"""Write a personalized academic outreach email from a researcher seeking collaboration.

**Sender profile:** {SENDER_PROFILE}

**Recipient:** {researcher.name}
**Institution:** {researcher.institution} — {researcher.department or 'N/A'}

**Their recent papers (reference these specifically):**
{recent_papers_str}

**Research gap we identified:**
{gap.description}

**What we could contribute together:**
{gap.opportunity}

**Computational tools we would bring:**
{skills_str}

**Why this researcher is relevant:**
{researcher.relevance_reason}

Write a 300-word email that:
- Opens by referencing ONE of their specific recent papers (not generically)
- Explains the gap concisely (2-3 sentences)
- Proposes a concrete collaboration (data sharing → joint paper)
- Ends with a low-commitment ask (15-min call or email exchange)
- Tone: peer-to-peer, not applicant-to-supervisor

Output format:
Subject: [subject line]

[email body]"""

    try:
        response = client.messages.create(
            model="claude-opus-4-6",
            max_tokens=700,
            messages=[{"role": "user", "content": prompt}],
        )
        text = next((b.text for b in response.content if b.type == "text"), "")

        # Extract subject line
        subject = "Research collaboration inquiry"
        body = text
        if text.startswith("Subject:"):
            lines = text.split("\n", 2)
            subject = lines[0].replace("Subject:", "").strip()
            body = "\n".join(lines[2:]).strip() if len(lines) > 2 else text

        return OutreachLetter(
            recipient=researcher,
            gap=gap,
            letter_body=body,
            subject_line=subject,
        )
    except Exception as e:
        return OutreachLetter(
            recipient=researcher, gap=gap,
            letter_body=f"[Generation failed: {e}]",
            subject_line="Research collaboration inquiry",
        )


def _save_letter(letter: OutreachLetter, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"To: {letter.recipient.name}\n")
        f.write(f"Institution: {letter.recipient.institution} / {letter.recipient.department or 'N/A'}\n")
        f.write(f"Relevance score: {letter.recipient.relevance_score:.1f}/10\n")
        f.write(f"Subject: {letter.subject_line}\n")
        f.write(f"\nGap: {letter.gap.description}\n")
        f.write(f"Matched skills: {', '.join(letter.gap.matched_skills)}\n")
        f.write("\n" + "─" * 60 + "\n\n")
        f.write(letter.letter_body)
        f.write("\n")
    print(f"  → Saved: {path}")
