"""
Munich Research Scout v2 — Profile-driven, no topic needed.

Usage:
    python main.py                        # uses profile.py
    python main.py --year-from 2019       # broader time window
    python main.py --top-labs 5           # more researchers per gap
    python main.py --subfields 3          # how many sub-fields to explore
"""
from __future__ import annotations
import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent / ".env", override=True)
sys.path.insert(0, str(Path(__file__).parent))

from profile import PROFILE
from pipeline import step0_explore, step1_literature, step2_gaps, step3_skill_match, step4_lab_finder, step5_outreach


def run(year_from: int = 2020, top_labs: int = 3, max_subfields: int = 4) -> None:
    out_dir = "output"
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")

    print(f"\n{'='*60}")
    print(f"MUNICH RESEARCH SCOUT v2")
    print(f"Profile: {PROFILE['background']}")
    print(f"Targets: {', '.join(PROFILE['target_institutions'])}")
    print(f"{'='*60}")

    # ── STEP 0: Explore field from profile ───────────────────────────────────
    subfields = step0_explore.run(PROFILE, year_from=year_from, max_subfields=max_subfields)

    all_gaps = []
    all_pairs = []
    all_letters = []

    for subfield in subfields:
        slug = subfield.lower().replace(" ", "_")[:40]
        sub_out = f"{out_dir}/{slug}"
        os.makedirs(sub_out, exist_ok=True)

        print(f"\n{'─'*60}")
        print(f"SUB-FIELD: {subfield}")
        print(f"{'─'*60}")

        # ── STEP 1: Literature check ──────────────────────────────────────────
        lit = step1_literature.run(subfield, year_from=year_from)

        if lit["saturation"] > 0.85:
            print(f"  ⚠ Field broadly saturated ({lit['saturation']:.1f}) — searching for niches within it")

        # ── STEP 2: Gap analysis ──────────────────────────────────────────────
        gaps = step2_gaps.run(
            research_area=subfield,
            existing_reviews=lit["existing_reviews"],
            recent_papers=lit["recent_papers"],
            saturation=lit["saturation"],
            market_summary=lit["summary"],
        )
        if not gaps:
            print("  No gaps found — skipping")
            continue

        # ── STEP 3: Skill matching ────────────────────────────────────────────
        gaps = step3_skill_match.run(gaps)
        all_gaps.extend(gaps)

        # ── STEP 4: Lab finder ────────────────────────────────────────────────
        pairs = step4_lab_finder.run(gaps, top_n=top_labs, subfield=subfield)
        all_pairs.extend(pairs)

        # ── STEP 5: Outreach letters ──────────────────────────────────────────
        letters = step5_outreach.run(pairs, output_dir=sub_out)
        all_letters.extend(letters)

    # ── Final report ─────────────────────────────────────────────────────────
    report = {
        "profile": PROFILE["background"],
        "timestamp": timestamp,
        "subfields_explored": subfields,
        "total_gaps": len(all_gaps),
        "total_researchers": sum(len(p["researchers"]) for p in all_pairs),
        "total_letters": len(all_letters),
        "gaps": [
            {
                "description": g.description,
                "opportunity": g.opportunity,
                "risk_level": g.risk_level,
                "matched_skills": g.matched_skills,
            }
            for g in all_gaps
        ],
        "top_contacts": [
            {
                "name": l.recipient.name,
                "institution": l.recipient.institution,
                "department": l.recipient.department,
                "relevance": l.recipient.relevance_score,
                "gap": l.gap.description,
                "subject": l.subject_line,
            }
            for l in sorted(all_letters, key=lambda l: l.recipient.relevance_score, reverse=True)
        ],
    }

    report_path = f"{out_dir}/report_{timestamp}.json"
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"DONE")
    print(f"  Sub-fields explored:  {len(subfields)}")
    print(f"  Research gaps found:  {len(all_gaps)}")
    print(f"  Researchers matched:  {sum(len(p['researchers']) for p in all_pairs)}")
    print(f"  Outreach letters:     {len(all_letters)}")
    print(f"\n  Top contacts:")
    for c in report["top_contacts"][:5]:
        print(f"  → {c['name']} ({c['institution']}) — score {c['relevance']:.1f}/10")
        print(f"     {c['gap'][:70]}...")
    print(f"\n  Full report: {report_path}")
    print(f"{'='*60}\n")


def main():
    parser = argparse.ArgumentParser(
        description="Munich Research Scout — profile-driven gap finder"
    )
    parser.add_argument("--year-from", type=int, default=2020)
    parser.add_argument("--top-labs", type=int, default=3)
    parser.add_argument("--subfields", type=int, default=4,
                        help="How many sub-fields to explore (default: 4)")
    args = parser.parse_args()
    run(year_from=args.year_from, top_labs=args.top_labs, max_subfields=args.subfields)


if __name__ == "__main__":
    main()
