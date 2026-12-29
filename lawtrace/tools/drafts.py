"""Drafting studio: fill a short form, get a ready-to-edit letter grounded in the right provisions.

Each template lists its fields and the provisions it relies on. Drafts are starting points, not legal advice.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from .. import knowledge


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    placeholder: str = ""
    long: bool = False


@dataclass(frozen=True)
class Template:
    id: str
    title: str
    use: str
    fields: tuple[Field, ...]
    body: str
    refs: tuple[str, ...]


COMMON = (Field("name", "Your full name", "Asha Verma"), Field("address", "Your address", "12 MG Road, Shimla, Himachal Pradesh 171001", True),
          Field("phone", "Phone / email", "98xxxxxx10 · asha@example.com"))

TEMPLATES: tuple[Template, ...] = (
    Template(
        "rti", "RTI application", "Ask a government office for information under the RTI Act.",
        COMMON + (Field("office", "Public authority / office", "Office of the Municipal Commissioner, Shimla"),
                  Field("subject", "Subject in one line", "Status of road repair work on MG Road"),
                  Field("questions", "Information you want (one per line)", "Copy of the work order\nAmount sanctioned and spent\nExpected completion date", True),
                  Field("fee", "Fee payment", "Indian Postal Order of ₹10 no. ____ enclosed")),
        """To,
The Public Information Officer,
{office}

Date: {date}

Subject: Application under Section 6(1) of the Right to Information Act, 2005 – {subject}

Sir/Madam,

I request the following information under the Right to Information Act, 2005:

{questions_numbered}

Fee: {fee}.

I state that I am a citizen of India. If the information is held by another public authority, kindly transfer this application under Section 6(3) within five days and inform me. Please provide the information within thirty days as required by Section 7(1).

Yours faithfully,
{name}
{address}
{phone}""",
        ("RTI-6", "RTI-7")),
    Template(
        "police", "Complaint to the police (request to register an FIR)", "Report a cognizable offence in writing to the Station House Officer.",
        COMMON + (Field("station", "Police station", "Police Station Sadar, Shimla"),
                  Field("incident_date", "Date and time of incident", "3 December 2026, around 9 pm"),
                  Field("place", "Place of incident", "Near the bus stand, Mall Road"),
                  Field("facts", "What happened (facts only)", "Two persons on a motorcycle snatched my mobile phone (Samsung, IMEI ____) and fled towards ____.", True),
                  Field("accused", "Accused (name or description, if known)", "Unknown persons, about 25 years, black motorcycle"),
                  Field("evidence", "Evidence / witnesses", "CCTV at the bus stand; witness: Ramesh, 98xxxxxx22", True)),
        """To,
The Station House Officer,
{station}

Date: {date}

Subject: Complaint regarding a cognizable offence and request to register an FIR under Section 173 of the BNSS

Sir/Madam,

1. I, {name}, resident of {address}, wish to report the following incident.
2. Date and time: {incident_date}. Place: {place}.
3. Facts: {facts}
4. Accused: {accused}.
5. Evidence and witnesses: {evidence}

These facts disclose a cognizable offence. I request you to register an FIR under Section 173 of the Bharatiya Nagarik Suraksha Sanhita, 2023, investigate the matter, and give me a free copy of the FIR.

Yours faithfully,
{name}
{phone}""",
        ("BNSS-173", "BNSS-175")),
    Template(
        "sp", "Letter to the Superintendent of Police (FIR refused)", "If the police station refuses to register your FIR.",
        COMMON + (Field("district", "District", "Shimla"), Field("station", "Police station that refused", "Police Station Sadar"),
                  Field("date_refused", "Date you approached the station", "4 December 2026"),
                  Field("facts", "What happened (brief)", "My phone was snatched on 3 December 2026 near the bus stand.", True)),
        """To,
The Superintendent of Police,
District {district}

Date: {date}

Subject: Refusal to register FIR at {station} – complaint under Section 173(4) of the BNSS

Sir/Madam,

On {date_refused}, I approached {station} to report a cognizable offence. The officer in charge refused to record my information.

Brief facts: {facts}

Under Section 173(4) of the Bharatiya Nagarik Suraksha Sanhita, 2023, I am sending the substance of this information to you in writing. I request that you investigate the matter yourself or direct a subordinate officer to do so, and ensure that an FIR is registered. My original complaint is enclosed.

Yours faithfully,
{name}
{address}
{phone}""",
        ("BNSS-173",)),
    Template(
        "cheque", "Cheque bounce demand notice (Section 138)", "Send within 30 days of the bank's return memo.",
        COMMON + (Field("drawer", "Person who gave the cheque", "Mr. Rohan Mehta, 45 Lake View, Chandigarh"),
                  Field("cheque_no", "Cheque number and date", "No. 004512 dated 1 November 2026"),
                  Field("bank", "Drawer's bank", "State Bank of India, Sector 17 branch"),
                  Field("amount", "Cheque amount (₹)", "75,000"),
                  Field("debt", "What the cheque was for", "repayment of a loan given on 15 June 2026"),
                  Field("memo_date", "Date of bank's return memo", "8 November 2026"),
                  Field("reason", "Reason for return", "Funds insufficient")),
        """NOTICE UNDER SECTION 138 OF THE NEGOTIABLE INSTRUMENTS ACT, 1881

To,
{drawer}

Date: {date}

Sir/Madam,

1. You issued cheque {cheque_no}, drawn on {bank}, for ₹{amount} in my favour towards {debt}.
2. I presented the cheque for payment. It was returned unpaid with the remark "{reason}", as informed by my bank's return memo dated {memo_date}.
3. I hereby demand payment of ₹{amount} within fifteen (15) days of receipt of this notice.
4. If you fail to pay within this period, I shall be constrained to file a criminal complaint under Section 138 read with Section 142 of the Negotiable Instruments Act, 1881, at your risk as to costs and consequences.

{name}
{address}
{phone}""",
        ("NI-138", "NI-142")),
    Template(
        "deposit", "Security deposit refund notice to landlord", "Ask for your deposit back after vacating.",
        COMMON + (Field("landlord", "Landlord's name and address", "Mr. S. Kapoor, 7 Hill Road, Shimla"),
                  Field("premises", "Rented premises", "Flat 3B, Pine Residency, Shimla"),
                  Field("deposit", "Deposit amount (₹)", "36,000"),
                  Field("vacated", "Date you vacated and handed over keys", "30 November 2026"),
                  Field("deductions", "Deductions you accept, if any", "None; the flat was handed over in good condition")),
        """To,
{landlord}

Date: {date}

Subject: Refund of security deposit for {premises}

Sir/Madam,

I was your tenant at {premises}. I paid a security deposit of ₹{deposit}. I vacated the premises and handed over vacant possession and keys on {vacated}.

Deductions I accept: {deductions}.

A security deposit is held only against actual dues or damage. I request you to refund ₹{deposit} (less any accepted deductions) within fifteen days of this letter, by bank transfer to my account. If it is not refunded, I will have to pursue legal remedies, including a civil claim, at your cost.

Yours sincerely,
{name}
{address}
{phone}""",
        ("MTA-11", "ICA-74")),
    Template(
        "salary", "Unpaid salary demand letter", "Ask your employer for pending wages or final dues.",
        COMMON + (Field("employer", "Employer name and address", "XYZ Services Pvt. Ltd., Sector 5, Gurugram"),
                  Field("designation", "Your designation and employee ID", "Sales Executive, EMP-1043"),
                  Field("period", "Months / dues unpaid", "September and October 2026 salary, and full and final settlement"),
                  Field("amount", "Total amount due (₹)", "64,000"),
                  Field("last_day", "Last working day (if you left)", "31 October 2026")),
        """To,
The HR Manager / Director,
{employer}

Date: {date}

Subject: Payment of pending wages – {designation}

Sir/Madam,

I worked with your organisation as {designation}. My last working day was {last_day}. The following dues remain unpaid: {period}, totalling ₹{amount}.

Under Section 17 of the Code on Wages, 2019, monthly wages must be paid before the seventh day of the following month, and dues on resignation or removal within two working days. I request you to pay ₹{amount} within seven days of this letter.

If payment is not made, I will file a claim before the authority under the Code on Wages, 2019 and pursue other remedies available to me.

Yours sincerely,
{name}
{address}
{phone}""",
        ("CoW-17", "CoW-45")),
    Template(
        "consumer", "Notice to a company (consumer complaint)", "Formal notice before going to the Consumer Commission.",
        COMMON + (Field("company", "Company / seller name and address", "ABC Electronics Ltd., Customer Care, Bengaluru"),
                  Field("product", "Product or service, order no. and date", "Refrigerator model RX-200, order #88231, 2 October 2026"),
                  Field("paid", "Amount paid (₹)", "28,500"),
                  Field("problem", "What went wrong", "The refrigerator stopped cooling within 10 days. Two service visits failed to repair it.", True),
                  Field("relief", "What you want", "Replacement with a new unit or a full refund, plus ₹5,000 compensation")),
        """To,
{company}

Date: {date}

Subject: Legal notice for defective product / deficiency in service – {product}

Sir/Madam,

1. I purchased {product} for ₹{paid}.
2. {problem}
3. This amounts to a defect in goods and deficiency in service, and refusal to remedy it is an unfair trade practice under the Consumer Protection Act, 2019.
4. I call upon you to provide: {relief}, within fifteen days of this notice.

If you fail to do so, I will file a complaint before the District Consumer Disputes Redressal Commission through the e-Daakhil portal, seeking the above relief with compensation and costs.

Yours faithfully,
{name}
{address}
{phone}""",
        ("CPA-2(47)", "CPA-35", "CPA-39")),
    Template(
        "senior", "Maintenance application by a senior citizen", "Apply to the Maintenance Tribunal for monthly support.",
        COMMON + (Field("age", "Your age", "72"), Field("tribunal", "Maintenance Tribunal (usually the SDM)", "Maintenance Tribunal / Sub-Divisional Magistrate, Shimla (Urban)"),
                  Field("respondents", "Children / relatives you claim from", "Mr. Vikram Verma (son), 12 Civil Lines, Shimla"),
                  Field("facts", "Your situation", "I have no income except a small savings account. My son, who earns about ₹80,000 a month, stopped supporting me in March 2026.", True),
                  Field("amount", "Monthly maintenance claimed (₹)", "10,000")),
        """Before the {tribunal}

Application under Sections 4 and 5 of the Maintenance and Welfare of Parents and Senior Citizens Act, 2007

Applicant: {name}, aged {age} years, residing at {address}
Respondent(s): {respondents}

Date: {date}

1. I am a senior citizen and unable to maintain myself from my own earnings or property.
2. {facts}
3. The respondent(s) have sufficient means but have neglected or refused to maintain me.
4. I pray that this Tribunal order the respondent(s) to pay me a monthly maintenance of ₹{amount}, grant interim maintenance pending disposal, and pass any other order it considers fit.

{name}
{phone}""",
        ("MWPSC-4", "MWPSC-5", "MWPSC-9")),
)

BY_ID = {t.id: t for t in TEMPLATES}


def fill(template: Template, values: dict[str, str], today: dt.date | None = None) -> str:
    vals = {f.key: (values.get(f.key) or "").strip() or f"[{f.label}]" for f in template.fields}
    vals["date"] = (today or dt.date.today()).strftime("%d %B %Y").lstrip("0")
    if "questions" in vals:
        qs = [q.strip(" -•\t") for q in vals["questions"].splitlines() if q.strip()]
        vals["questions_numbered"] = "\n".join(f"{n}. {q}" for n, q in enumerate(qs, 1)) or vals["questions"]
    return template.body.format(**vals)


def missing(template: Template, values: dict[str, str]) -> list[str]:
    return [f.label for f in template.fields if not (values.get(f.key) or "").strip()]


def legal_basis(template: Template) -> list[dict]:
    return [knowledge.by_id()[r] for r in template.refs if r in knowledge.by_id()]


def filename(template: Template) -> str:
    return f"lawtrace-{re.sub(r'[^a-z0-9]+', '-', template.title.lower()).strip('-')}.txt"
