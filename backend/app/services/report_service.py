"""Local PDF audit summary. Never print original field values."""
import pymupdf as pdf
from app.schemas.ledger import SavedShare


def report(number: int, share: SavedShare) -> bytes:
    """Paginate long reviews and keep the complete output digest."""
    rows = [
        f"Disclosure #{number}    |    {share.shared_at.isoformat()}",
        f"Recipient: {share.recipient[:75]}",
        f"Purpose: {share.purpose[:75]}",
        f"Cumulative risk: {share.risk_before} before / {share.risk_after} after",
        "Synthetic population estimates only. No anonymity guarantee.",
        f"Selected original values checked by re-extraction: {share.verified}",
        "Output SHA-256", share.output_sha256,
        "Review checklist / DPDP Act 2023 and GDPR",
        "[ ] Confirm the purpose and applicable lawful basis.",
        "[ ] Check notice, data minimisation, retention and access controls.",
        "[ ] Review residual identifiers and intended recipient before release.",
        "Review prompts only. This report does not certify compliance.",
        "Field decisions",
    ]
    rows.extend(f"{i}. {e.kind}  /  {e.action}" for i, e in enumerate(share.entities, 1))
    with pdf.open() as doc:
        for start in range(0, len(rows), 35):
            page = doc.new_page()
            page.insert_text((42, 55), "MosaicGuard   /   Disclosure review", fontsize=20,
                             color=(.08, .19, .36))
            for i, row in enumerate(rows[start:start+35]):
                page.insert_text((42, 95+i*20), row, fontsize=10)
        return doc.tobytes(deflate=True)
