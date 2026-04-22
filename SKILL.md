# Munich Research Scout

Autonomous research gap finder for TUM/LMU Munich.

## What it does

1. **Literature check** — searches PubMed + OpenAlex for existing reviews to measure field saturation
2. **Gap analysis** — uses Claude with extended thinking to identify specific, unaddressed research gaps
3. **Skill matching** — maps each gap to tools from [K-Dense-AI/claude-scientific-skills](https://github.com/K-Dense-AI/claude-scientific-skills)
4. **Lab finder** — uses OpenAlex ROR institution filtering to find active TUM/LMU/HMGU researchers working on the gap
5. **Outreach letters** — generates personalized emails referencing the researcher's actual recent papers

## Usage

```bash
python main.py "biophotonics skin cancer diagnostics"
python main.py "THz spectroscopy tissue characterization" --year-from 2019
python main.py "FLASH radiotherapy dosimetry" --top-labs 5
```

## Output

```
output/<slug>/
├── report_TIMESTAMP.json     ← gaps, matched skills, researchers
└── letter_PI_Name.txt        ← personalized outreach per researcher
```

## APIs required

| API | Key needed | Cost |
|-----|-----------|------|
| Anthropic | Yes | ~$1-2/run |
| PubMed/Entrez | Email only | Free |
| OpenAlex | None | Free |

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Add ANTHROPIC_API_KEY to .env
python main.py "your research area"
```
