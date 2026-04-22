"""
STEP 1 — Literature market check.
Searches PubMed + OpenAlex for existing reviews and recent papers.
Returns: existing_reviews, recent_papers, market_saturation score.
"""
from __future__ import annotations
import os
import sys
import time
from typing import Optional
from Bio import Entrez
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from scripts.openalex_client import OpenAlexClient, reconstruct_abstract
from models import Paper

Entrez.email = os.getenv("ENTREZ_EMAIL", "research@munich-scout.local")


def run(research_area: str, year_from: int = 2020) -> dict:
    """
    Returns:
        existing_reviews: list[Paper]   — reviews already published
        recent_papers: list[Paper]      — all recent papers in area
        saturation: float               — 0=empty field, 1=saturated
        summary: str                    — human-readable market summary
    """
    print(f"\n[STEP 1] Literature market check: '{research_area}'")

    client = OpenAlexClient(email=os.getenv("ENTREZ_EMAIL", "research@munich-scout.local"))

    # 1a. Find existing reviews (OpenAlex)
    print("  → Searching for existing reviews (OpenAlex)...")
    raw_reviews = client.check_existing_reviews(research_area, year_from=year_from)
    existing_reviews = [_oa_to_paper(r) for r in raw_reviews if _oa_to_paper(r)]
    print(f"  → {len(existing_reviews)} existing reviews found ({year_from}+)")

    # 1b. Recent papers overall (OpenAlex)
    print("  → Searching recent papers (OpenAlex)...")
    raw_papers = client.search_works(
        search=research_area,
        filter_params={"publication_year": f">{year_from-1}", "has_abstract": "true"},
        sort="cited_by_count:desc",
        max_results=150,
    )
    recent_papers = [_oa_to_paper(p) for p in raw_papers if _oa_to_paper(p)]
    print(f"  → {len(recent_papers)} recent papers found")

    # 1c. PubMed check for reviews
    print("  → PubMed review check...")
    pubmed_reviews = _pubmed_review_search(research_area, year_from)
    print(f"  → {len(pubmed_reviews)} PubMed reviews found")

    # Merge + deduplicate
    all_reviews = _dedup(existing_reviews + pubmed_reviews)
    saturation = min(1.0, len(all_reviews) / 10.0)  # 10+ reviews = saturated

    summary = _build_summary(research_area, all_reviews, recent_papers, saturation)
    print(f"  → Saturation score: {saturation:.1f}/1.0")
    print(f"  → {summary[:120]}...")

    return {
        "existing_reviews": all_reviews,
        "recent_papers": recent_papers,
        "saturation": saturation,
        "summary": summary,
    }


def _pubmed_review_search(topic: str, year_from: int) -> list[Paper]:
    try:
        query = f'("{topic}"[Title/Abstract]) AND "Review"[Publication Type] AND ("{year_from}"[Date - Publication]:"{year_from + 10}"[Date - Publication])'
        handle = Entrez.esearch(db="pubmed", term=query, retmax=50, sort="relevance")
        record = Entrez.read(handle)
        handle.close()
        pmids = record["IdList"]
        if not pmids:
            return []
        time.sleep(0.35)
        handle = Entrez.efetch(db="pubmed", id=",".join(pmids[:30]), rettype="xml", retmode="xml")
        records = Entrez.read(handle)
        handle.close()
        papers = []
        for rec in records.get("PubmedArticle", []):
            p = _pubmed_to_paper(rec)
            if p:
                papers.append(p)
        return papers
    except Exception as e:
        print(f"  PubMed error: {e}")
        return []


def _oa_to_paper(r: dict) -> Optional[Paper]:
    try:
        title = r.get("title") or ""
        if not title:
            return None
        abstract = reconstruct_abstract(r.get("abstract_inverted_index") or {})
        if not abstract:
            return None
        authors = [
            a.get("author", {}).get("display_name", "")
            for a in r.get("authorships", [])[:8]
            if a.get("author", {}).get("display_name")
        ]
        institutions = list({
            inst.get("display_name", "")
            for a in r.get("authorships", [])
            for inst in a.get("institutions", [])
            if inst.get("display_name")
        })
        doi = r.get("doi", "")
        if doi and doi.startswith("https://doi.org/"):
            doi = doi[16:]
        journal = (r.get("primary_location") or {}).get("source", {}).get("display_name", "") or ""
        return Paper(
            title=title, authors=authors, year=r.get("publication_year") or 2000,
            abstract=abstract, doi=doi or None,
            openalex_id=r.get("id", ""), journal=journal,
            keywords=[k.get("display_name", "") for k in r.get("keywords", [])],
            citation_count=r.get("cited_by_count", 0),
            institutions=institutions,
        )
    except Exception:
        return None


def _pubmed_to_paper(rec: dict) -> Optional[Paper]:
    try:
        article = rec["MedlineCitation"]["Article"]
        title = str(article.get("ArticleTitle", ""))
        abstract_list = article.get("Abstract", {}).get("AbstractText", [])
        abstract = " ".join(str(a) for a in abstract_list) if abstract_list else ""
        if not title or not abstract:
            return None
        pmid = str(rec["MedlineCitation"]["PMID"])
        authors = []
        for auth in article.get("AuthorList", []):
            last = auth.get("LastName", "")
            fore = auth.get("ForeName", "")
            if last:
                authors.append(f"{last} {fore}".strip())
        pub_date = article.get("Journal", {}).get("JournalIssue", {}).get("PubDate", {})
        year_str = pub_date.get("Year", pub_date.get("MedlineDate", "2000")[:4])
        year = int(str(year_str)[:4])
        journal = str(article.get("Journal", {}).get("Title", ""))
        doi = None
        for loc in rec.get("PubmedData", {}).get("ArticleIdList", []):
            if str(loc.attributes.get("IdType", "")) == "doi":
                doi = str(loc)
        return Paper(
            title=title, authors=authors, year=year, abstract=abstract,
            doi=doi, pmid=pmid, journal=journal,
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        )
    except Exception:
        return None


def _dedup(papers: list[Paper]) -> list[Paper]:
    seen_doi, seen_title, result = {}, {}, []
    for p in papers:
        if p.doi and p.doi in seen_doi:
            continue
        key = p.title.lower()[:60]
        if key in seen_title:
            continue
        if p.doi:
            seen_doi[p.doi] = True
        seen_title[key] = True
        result.append(p)
    return result


def _build_summary(topic: str, reviews: list[Paper], papers: list[Paper], saturation: float) -> str:
    level = "saturated" if saturation > 0.7 else "moderate" if saturation > 0.3 else "open"
    top_reviews = sorted(reviews, key=lambda p: p.citation_count, reverse=True)[:3]
    top_str = "; ".join(f"{p.short_ref()} ({p.citation_count} citations)" for p in top_reviews)
    return (
        f"Field '{topic}' has {len(reviews)} reviews since {2020} "
        f"(saturation: {level}). "
        f"Top reviews: {top_str or 'none found'}. "
        f"{len(papers)} total recent papers in corpus."
    )
