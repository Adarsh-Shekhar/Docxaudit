"""Labeled synthetic contract set for accuracy evaluation (Phase 31.1).

Everything here is synthetic (C-8, R-3): no real third-party contract text.
Each document lists clauses in contract order; `obligation_type=None` marks a
deliberate non-obligation ("negative") used to measure the false-positive
rate. Rendering (numbering, DOCX/PDF layout) lives in `eval.fixtures`, so the
labels stay independent of layout quirks.

Kinds of labels:
- per-document ids are stable (`<doc>-<nn>`) and used for deterministic mock
  behavior and report drill-downs;
- `text` is the clause body WITHOUT the rendered number prefix; matching
  normalizes whitespace, so PDF line wrapping does not matter.
"""
from __future__ import annotations

from dataclasses import dataclass

DATASET_VERSION = "2026-12-07.1"

RENEWAL = "renewal"
TERMINATION = "termination_notice"
PAYMENT = "payment_trigger"
EVIDENCE = "evidence_compliance"
OTHER = "other"


@dataclass(frozen=True, slots=True)
class ClauseLabel:
    """One ground-truth clause. `obligation_type=None` means not an obligation."""

    id: str
    text: str
    obligation_type: str | None
    note: str = ""


@dataclass(frozen=True, slots=True)
class EvalDocument:
    """One synthetic contract plus its labels."""

    id: str
    title: str
    fmt: str  # "docx" | "pdf"
    clauses: tuple[ClauseLabel, ...]


def _c(id_: str, text: str, type_: str | None, note: str = "") -> ClauseLabel:
    return ClauseLabel(id=id_, text=text, obligation_type=type_, note=note)


DOCUMENTS: tuple[EvalDocument, ...] = (
    EvalDocument(
        id="acme-cloud",
        title="Acme Cloud Services Agreement",
        fmt="docx",
        clauses=(
            _c("acme-01", "Definitions. \"Services\" means the hosted platform and related support described in Exhibit A.", None),
            _c("acme-02", "Term and Renewal. This Agreement begins on January 1, 2026 and renews automatically for successive twelve (12) month periods unless either party gives sixty (60) days' prior written notice of non-renewal.", RENEWAL),
            _c("acme-03", "Fees. Client shall pay a monthly subscription fee of $4,500.00, invoiced in advance and due within thirty (30) days of receipt.", PAYMENT),
            _c("acme-04", "Termination for Convenience. Either party may terminate this Agreement for any reason upon ninety (90) days' prior written notice.", TERMINATION),
            _c("acme-05", "Security Certification. Vendor shall maintain a current SOC 2 Type II report and provide a copy to Client within ten (10) business days of each annual request.", EVIDENCE),
            _c("acme-06", "Renewal Notice. Vendor shall provide written notice of the renewal date at least sixty (60) days before the end of the current term.", RENEWAL),
            _c("acme-07", "Assignment. Neither party may assign this Agreement without the other party's prior written consent, except to an affiliate.", OTHER),
            _c("acme-08", "Late Payment. Overdue amounts accrue interest at one and one-half percent (1.5%) per month until paid.", PAYMENT),
            _c("acme-09", "Service Levels. Vendor shall deliver a quarterly uptime report within fifteen (15) days after each calendar quarter ends.", EVIDENCE),
            _c("acme-10", "Data Return. Upon termination, Vendor shall return or destroy Client data within thirty (30) days.", OTHER),
            _c("acme-11", "Governing Law. This Agreement shall be governed by the laws of the State of Delaware, without regard to conflict-of-law rules.", None),
            _c("acme-12", "Entire Agreement. This Agreement, including all exhibits, constitutes the entire agreement between the parties.", None),
            _c("acme-13", "Severability. If any provision is held unenforceable, the remaining provisions shall continue in full force.", None),
            _c("acme-14", "Counterparts. This Agreement may be executed in counterparts, including by electronic signature.", None),
        ),
    ),
    EvalDocument(
        id="northwind-logistics",
        title="Northwind Logistics Master Services Agreement",
        fmt="pdf",
        clauses=(
            _c("north-01", "Definitions. \"Effective Date\" means the date both parties sign this Agreement.", None),
            _c("north-02", "Initial Term. The initial term is two (2) years from the Effective Date and renews for successive one (1) year periods unless either party provides forty-five (45) days' written notice before the term ends.", RENEWAL),
            _c("north-03", "Invoicing. Northwind shall invoice monthly, and Client shall pay each undisputed invoice within fifteen (15) days of receipt.", PAYMENT),
            _c("north-04", "Late Charges. A service charge of one and one-half percent (1.5%) per month applies to amounts more than thirty (30) days past due.", PAYMENT),
            _c("north-05", "Termination for Cause. Client may terminate this Agreement if Northwind fails to cure a material breach within thirty (30) days after written notice.", TERMINATION),
            _c("north-06", "Termination for Insolvency. Either party may terminate immediately upon the other's bankruptcy or appointment of a receiver.", TERMINATION),
            _c("north-07", "Insurance. Northwind shall maintain commercial general liability coverage of at least $1,000,000 per occurrence and deliver a certificate of insurance before work begins and annually thereafter.", EVIDENCE),
            _c("north-08", "Compliance Certificate. Northwind shall provide an annual written certification of compliance with applicable safety regulations by January 31 of each year.", EVIDENCE),
            _c("north-09", "Subcontractors. Northwind shall remain responsible for any subcontractor's performance and shall require each subcontractor to comply with this Agreement.", OTHER),
            _c("north-10", "Confidentiality. Each party shall protect the other's confidential information using reasonable care and shall not disclose it to third parties.", OTHER),
            _c("north-11", "Independent Contractors. The parties are independent contractors and not employees, agents, or partners.", None),
            _c("north-12", "Force Majeure. Neither party shall be liable for delays caused by events beyond its reasonable control.", None),
            _c("north-13", "Survival. Sections 6, 8, and 9 survive termination or expiration of this Agreement.", None),
            _c("north-14", "Notices. Notices under this Agreement may be delivered by email with confirmation of receipt.", None),
        ),
    ),
    EvalDocument(
        id="harbor-analytics",
        title="Harbor Analytics Software License",
        fmt="docx",
        clauses=(
            _c("harbor-01", "Definitions. \"Software\" means the object code and documentation supplied by Harbor.", None),
            _c("harbor-02", "License Term. The license term is one (1) year and renews automatically for additional one (1) year terms unless either party gives thirty (30) days' written notice of non-renewal.", RENEWAL),
            _c("harbor-03", "License Fees. Licensee shall pay the annual license fee of $18,000 within thirty (30) days of the invoice date.", PAYMENT),
            _c("harbor-04", "Material Breach. Either party may terminate this Agreement upon ten (10) days' written notice if the other party fails to cure a material breach.", TERMINATION),
            _c("harbor-05", "Usage Reporting. Licensee shall provide a written usage report to Harbor within fourteen (14) days after each calendar quarter.", EVIDENCE),
            _c("harbor-06", "Audit Right. Harbor may audit Licensee's use of the software once per year upon fourteen (14) days' prior written notice.", OTHER),
            _c("harbor-07", "Renewal Reminder. Harbor shall send a renewal reminder at least sixty (60) days before the end of the then-current term.", RENEWAL),
            _c("harbor-08", "Taxes. Licensee shall pay all applicable sales and use taxes associated with the license, excluding taxes on Harbor's income.", PAYMENT),
            _c("harbor-09", "Insurance. Harbor shall maintain professional liability insurance of not less than $2,000,000 and furnish proof of coverage annually.", EVIDENCE),
            _c("harbor-10", "Restrictions. Licensee shall not sublicense, rent, or transfer the software to any third party without Harbor's written consent.", OTHER),
            _c("harbor-11", "Governing Law. This Agreement is governed by the laws of the State of Washington.", None),
            _c("harbor-12", "Headings. Section headings are for convenience only and do not affect interpretation.", None),
            _c("harbor-13", "No Waiver. Failure to enforce a provision shall not waive the right to enforce it later.", None),
            _c("harbor-14", "Entire Agreement. This Agreement supersedes all prior proposals and understandings.", None),
        ),
    ),
    EvalDocument(
        id="pinecrest-facilities",
        title="Pinecrest Facilities Management Agreement",
        fmt="pdf",
        clauses=(
            _c("pine-01", "Definitions. \"Premises\" means the buildings listed in Schedule 1.", None),
            _c("pine-02", "Term. This Agreement runs for one (1) year and renews for successive quarterly periods unless either party gives thirty (30) days' written notice of termination before the period ends.", RENEWAL),
            _c("pine-03", "Quarterly Fees. Client shall pay the quarterly service fee within forty-five (45) days of receiving a correct invoice.", PAYMENT),
            _c("pine-04", "Convenience Termination. Either party may terminate this Agreement on thirty (30) days' written notice.", TERMINATION),
            _c("pine-05", "Fire Safety. Pinecrest shall obtain a fire safety inspection certificate each year and deliver a copy to Client within five (5) business days of issuance.", EVIDENCE),
            _c("pine-06", "Staff Screening. Pinecrest shall provide annual background-check attestations for all on-site staff.", EVIDENCE),
            _c("pine-07", "Incident Reporting. Pinecrest shall notify Client of any material safety incident within twenty-four (24) hours.", OTHER),
            _c("pine-08", "Fee Adjustment. Pinecrest may adjust fees once per year by written notice at least sixty (60) days before the adjustment takes effect.", OTHER),
            _c("pine-09", "Site Access. Client shall provide Pinecrest with safe access to the premises during scheduled service hours.", OTHER),
            _c("pine-10", "Additional Work. Client shall pay for approved additional work within thirty (30) days of invoice.", PAYMENT),
            _c("pine-11", "Independent Contractor. Pinecrest is an independent contractor.", None),
            _c("pine-12", "Insurance Notices. Certificates may be sent by email to the address in Schedule 2.", None),
            _c("pine-13", "Severability. Invalid provisions are severed and the rest remains effective.", None),
            _c("pine-14", "Force Majeure. Performance is excused during events beyond reasonable control.", None),
        ),
    ),
    EvalDocument(
        id="cedar-health",
        title="Cedar Health Vendor Agreement",
        fmt="docx",
        clauses=(
            _c("cedar-01", "Definitions. \"Protected Health Information\" has the meaning given under HIPAA.", None),
            _c("cedar-02", "Term and Renewal. This Agreement has an initial term of one (1) year and renews for successive one (1) year terms unless either party gives ninety (90) days' written notice of non-renewal.", RENEWAL),
            _c("cedar-03", "Payment Terms. Cedar shall pay undisputed invoices within sixty (60) days of receipt.", PAYMENT),
            _c("cedar-04", "Immediate Termination. Either party may terminate immediately upon a material breach of applicable health privacy law.", TERMINATION),
            _c("cedar-05", "Termination for Convenience. Either party may terminate on sixty (60) days' written notice.", TERMINATION),
            _c("cedar-06", "HIPAA Attestation. Vendor shall provide an annual HIPAA security attestation by December 31 of each year.", EVIDENCE),
            _c("cedar-07", "Insurance. Vendor shall maintain cyber liability insurance of at least $3,000,000 and provide a certificate annually.", EVIDENCE),
            _c("cedar-08", "Incident Notification. Vendor shall report any suspected privacy or security incident to Cedar within twenty-four (24) hours.", OTHER),
            _c("cedar-09", "Workforce Training. Vendor shall train its workforce on privacy and security at least once per year.", OTHER),
            _c("cedar-10", "Audit Costs. Vendor shall bear the cost of any audit required due to Vendor's breach, payable within thirty (30) days of invoice.", PAYMENT),
            _c("cedar-11", "Governing Law. This Agreement is governed by the laws of the State of Minnesota.", None),
            _c("cedar-12", "Independent Contractors. The parties are independent contractors.", None),
            _c("cedar-13", "Survival. Confidentiality obligations survive termination.", None),
            _c("cedar-14", "Counterparts. This Agreement may be signed in counterparts.", None),
        ),
    ),
    EvalDocument(
        id="summit-construction",
        title="Summit Construction Subcontract",
        fmt="pdf",
        clauses=(
            _c("summit-01", "Definitions. \"Work\" means the scope described in Exhibit B.", None),
            _c("summit-02", "Subcontract Term. This Subcontract begins on March 1, 2026 and renews annually unless either party gives thirty (30) days' written notice before the renewal date.", RENEWAL),
            _c("summit-03", "Progress Payments. Contractor shall pay each approved progress invoice within twenty (20) days of receipt.", PAYMENT),
            _c("summit-04", "Retainage. Contractor shall release retainage within thirty (30) days after final acceptance of the work.", PAYMENT),
            _c("summit-05", "Termination for Convenience. Contractor may terminate this Subcontract for convenience on fifteen (15) days' written notice.", TERMINATION),
            _c("summit-06", "Termination for Default. Contractor may terminate if Subcontractor fails to cure a default within ten (10) days after written notice.", TERMINATION),
            _c("summit-07", "Lien Waivers. Subcontractor shall provide a conditional lien waiver with each payment application and an unconditional waiver upon final payment.", EVIDENCE),
            _c("summit-08", "Insurance. Subcontractor shall maintain builder's risk and general liability insurance and provide certificates before mobilization and annually.", EVIDENCE),
            _c("summit-09", "Safety Compliance. Subcontractor shall comply with all site safety rules and promptly report accidents to Contractor.", OTHER),
            _c("summit-10", "Warranty. Subcontractor shall correct defective work within fourteen (14) days after written notice.", OTHER),
            _c("summit-11", "Governing Law. This Subcontract is governed by the laws of the State of Texas.", None),
            _c("summit-12", "Independent Contractor. Subcontractor is an independent contractor.", None),
            _c("summit-13", "Force Majeure. Delay caused by weather or labor disputes excuses performance.", None),
            _c("summit-14", "Entire Agreement. This Subcontract and its exhibits are the complete agreement.", None),
        ),
    ),
    EvalDocument(
        id="bluebird-marketing",
        title="Bluebird Marketing Retainer",
        fmt="docx",
        clauses=(
            _c("blue-01", "Definitions. \"Campaign\" means the marketing activities described in a statement of work.", None),
            _c("blue-02", "Retainer Term. This retainer renews month to month unless either party gives fourteen (14) days' written notice of termination.", RENEWAL),
            _c("blue-03", "Monthly Retainer. Client shall pay the monthly retainer of $6,000 on the first business day of each month.", PAYMENT),
            _c("blue-04", "Expenses. Client shall reimburse approved expenses within twenty (20) days of receiving receipts.", PAYMENT),
            _c("blue-05", "Termination. Either party may terminate this retainer on thirty (30) days' written notice.", TERMINATION),
            _c("blue-06", "Performance Reports. Bluebird shall deliver a written campaign performance report by the fifth (5th) business day of each month.", EVIDENCE),
            _c("blue-07", "Brand Guidelines. Bluebird shall use Client's brand assets only in accordance with the current brand guidelines.", OTHER),
            _c("blue-08", "Approvals. Bluebird shall obtain Client approval before publishing any public campaign.", OTHER),
            _c("blue-09", "Confidentiality. Bluebird shall keep Client's marketing plans confidential and shall not disclose them to competitors.", OTHER),
            _c("blue-10", "Scope Review. The parties shall review the scope of services at least sixty (60) days before each anniversary of the Effective Date.", OTHER),
            _c("blue-11", "Independent Contractor. Bluebird is an independent contractor.", None),
            _c("blue-12", "Governing Law. This retainer is governed by the laws of the State of New York.", None),
            _c("blue-13", "No Waiver. A delay in enforcement does not waive any right.", None),
            _c("blue-14", "Severability. Unenforceable provisions are severed.", None),
        ),
    ),
    EvalDocument(
        id="vertex-dpa",
        title="Vertex Data Processing Addendum",
        fmt="pdf",
        clauses=(
            _c("vertex-01", "Definitions. \"Personal Data\" has the meaning given in the underlying agreement.", None),
            _c("vertex-02", "Addendum Term. This Addendum remains in effect for the term of the underlying agreement and renews with it unless terminated as provided here.", RENEWAL),
            _c("vertex-03", "Termination for Processor Breach. Controller may terminate this Addendum on sixty (60) days' written notice if Processor materially breaches its data protection obligations and fails to cure.", TERMINATION),
            _c("vertex-04", "Data Processing Fees. Controller shall pay the annual data processing fee within thirty (30) days of invoice.", PAYMENT),
            _c("vertex-05", "Certifications. Processor shall maintain ISO 27001 certification and provide a current certificate annually.", EVIDENCE),
            _c("vertex-06", "Audit Report. Processor shall deliver a SOC 2 report or equivalent independent audit report each year within thirty (30) days of publication.", EVIDENCE),
            _c("vertex-07", "Breach Notification. Processor shall notify Controller of any personal data breach without undue delay and in any event within seventy-two (72) hours.", OTHER),
            _c("vertex-08", "Data Deletion. Upon termination, Processor shall delete all Controller personal data within thirty (30) days and certify deletion in writing.", OTHER),
            _c("vertex-09", "Subprocessor List. Processor shall publish and maintain a current list of subprocessors and notify Controller of changes.", EVIDENCE),
            _c("vertex-10", "Training. Processor shall ensure personnel with access to personal data complete privacy training at least annually.", OTHER),
            _c("vertex-11", "Order of Precedence. This Addendum controls over conflicting terms in the underlying agreement.", None),
            _c("vertex-12", "Governing Law. This Addendum is governed by the laws of the State of California.", None),
            _c("vertex-13", "Assignment. This Addendum may be assigned together with the underlying agreement.", None),
            _c("vertex-14", "Counterparts. This Addendum may be executed electronically.", None),
        ),
    ),
)


OBLIGATION_TYPES: tuple[str, ...] = (RENEWAL, TERMINATION, PAYMENT, EVIDENCE, OTHER)


def label_index() -> dict[str, ClauseLabel]:
    """All labels by id (used by the simulated provider and reports)."""
    return {clause.id: clause for doc in DOCUMENTS for clause in doc.clauses}


def dataset_counts() -> dict[str, int]:
    """Document/positive/negative counts, handy for tests and report headers."""
    documents = len(DOCUMENTS)
    positives = sum(1 for d in DOCUMENTS for c in d.clauses if c.obligation_type is not None)
    negatives = sum(1 for d in DOCUMENTS for c in d.clauses if c.obligation_type is None)
    by_type = {
        type_: sum(1 for d in DOCUMENTS for c in d.clauses if c.obligation_type == type_)
        for type_ in OBLIGATION_TYPES
    }
    return {
        "documents": documents,
        "clauses": positives + negatives,
        "obligations": positives,
        "negatives": negatives,
        **by_type,
    }
