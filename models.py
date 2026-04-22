from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Paper:
    title: str
    authors: list[str]
    year: int
    abstract: str
    doi: Optional[str] = None
    pmid: Optional[str] = None
    openalex_id: Optional[str] = None
    journal: Optional[str] = None
    keywords: list[str] = field(default_factory=list)
    url: Optional[str] = None
    citation_count: int = 0
    relevance_score: float = 0.0
    institutions: list[str] = field(default_factory=list)

    def cite_key(self) -> str:
        first = (self.authors[0].split()[-1] if self.authors else "Unknown")
        return f"{first}{self.year}"

    def short_ref(self) -> str:
        first = (self.authors[0].split()[-1] if self.authors else "Unknown")
        if len(self.authors) > 2:
            return f"{first} et al. ({self.year})"
        elif len(self.authors) == 2:
            second = self.authors[1].split()[-1]
            return f"{first} & {second} ({self.year})"
        return f"{first} ({self.year})"

    def bibtex(self) -> str:
        authors_str = " and ".join(self.authors[:5])
        doi_line = f"  doi = {{{self.doi}}},\n" if self.doi else ""
        return (
            f"@article{{{self.cite_key()},\n"
            f"  title = {{{self.title}}},\n"
            f"  author = {{{authors_str}}},\n"
            f"  year = {{{self.year}}},\n"
            f"  journal = {{{self.journal or 'Unknown'}}},\n"
            f"{doi_line}}}\n"
        )


@dataclass
class ResearchGap:
    description: str
    evidence: list[str]
    opportunity: str
    risk_level: str
    related_papers: list[str]
    matched_skills: list[str] = field(default_factory=list)
    matched_skill_reasons: list[str] = field(default_factory=list)


@dataclass
class Researcher:
    name: str
    institution: str
    orcid: Optional[str] = None
    openalex_id: Optional[str] = None
    recent_papers: list[Paper] = field(default_factory=list)
    email_hint: Optional[str] = None
    department: Optional[str] = None
    h_index: int = 0
    relevance_score: float = 0.0
    relevance_reason: str = ""


@dataclass
class OutreachLetter:
    recipient: Researcher
    gap: ResearchGap
    letter_body: str
    subject_line: str
