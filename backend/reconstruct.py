"""Rebuild an attested evidence package from its records and recompute its commitment.

This is the documented packaging process (spec/canonicalization/v1.md,
sections 3 and 4) run outside TALA: take the package's project, milestone and
document records, build the payload, encode it canonically and hash it. The
result can then be compared with the commitment recorded on Stellar
(attestation_lookup.py).

The records come from a snapshot: the JSON a verifier saved from TALA's public
API (or any other copy of the records). Nothing here talks to a database.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PackageScope:
    """The records one package is built from, and what could not be found."""

    package: dict
    project: dict | None
    milestone: dict | None
    documents: list[dict]
    missing_document_ids: list[str] = field(default_factory=list)
    missing_milestone_id: str | None = None

    @property
    def complete(self) -> bool:
        return (self.project is not None and not self.missing_document_ids
                and self.missing_milestone_id is None)


def scope_from_snapshot(package: dict, project_record: dict) -> PackageScope:
    """Collect a package's records from a project snapshot.

    `project_record` has the shape of TALA's public GET /api/projects/{id}:
    {"project": {...}, "milestones": [...], "evidence": [...]}. Documents are
    looked up by the identifiers the package lists, in that order; any that
    the snapshot does not hold are reported, not skipped silently.
    """
    project = project_record.get("project")
    if project is not None and project.get("id") != package.get("project_id"):
        project = None

    milestone = None
    missing_milestone = None
    if package.get("milestone_id"):
        milestones = {m["id"]: m for m in project_record.get("milestones", [])}
        milestone = milestones.get(package["milestone_id"])
        if milestone is None:
            missing_milestone = package["milestone_id"]

    evidence = {e["id"]: e for e in project_record.get("evidence", [])}
    documents, missing = [], []
    for doc_id in package.get("document_ids", []):
        if doc_id in evidence:
            documents.append(evidence[doc_id])
        else:
            missing.append(doc_id)

    return PackageScope(package=package, project=project, milestone=milestone,
                        documents=documents, missing_document_ids=missing,
                        missing_milestone_id=missing_milestone)
