"""Query understanding: everyday words → legal vocabulary, and the *kind* of question.

People don't ask "What does Section 17 of the Code on Wages provide?". They ask
"my boss isn't paying me". This module bridges that gap before retrieval.
"""
from __future__ import annotations

import re

# (pattern on the lower-cased query, legal terms appended to the search query)
LAY_TO_LEGAL: list[tuple[str, str]] = [
    (r"\b(steal|stole|stolen|stealing|chori|pickpocket)\w*", "theft"),
    (r"\b(snatch)\w*", "snatching theft"),
    (r"\b(rob|robbed|robbery|loot)\w*", "robbery"),
    (r"\b(kill|killed|killing|murdered)\b", "murder culpable homicide"),
    (r"\b(beat|beaten|beating|slap|slapped|punch|punched|hit me|attacked|assaulted|maarpeet)\w*", "hurt assault criminal force"),
    (r"\b(threat|threaten|threatening|threatened|dhamki)\w*", "criminal intimidation threat"),
    (r"\b(cheat|cheated|cheating|scam|scammed|fraud|duped|con|conned|dhokha)\w*", "cheating fraud"),
    (r"\b(hack|hacked|hacker|hacking)\w*", "hacking unauthorised access account"),
    (r"\b(instagram|facebook|whatsapp|twitter|telegram|snapchat|social media|online|internet|website|app)\b", "online cyber"),
    (r"\b(upi|otp|net banking|credit card|debit card|bank account|paytm|gpay|phonepe)\b", "online fraud bank cyber"),
    (r"\b(fake profile|fake account|impersonat\w*|pretend\w*)", "impersonation cheating by personation"),
    (r"\b(nude|intimate|private (photo|pic|video)s?|morph\w*|leak\w*|sextortion|blackmail\w*)", "private images privacy obscene extortion"),
    (r"\b(salary|wage|wages|pay ?check|stipend|tankhwah|payment of salary)\b", "wages payment employer"),
    (r"\b(boss|employer|company|office|hr|manager|workplace|job)\b", "employer employment"),
    (r"\b(fired|terminated|sacked|laid off|resign\w*)", "termination employment final dues"),
    (r"\b(landlord|house ?owner|tenant|rent|rented|lease|flat owner|pg)\b", "landlord tenant rent tenancy"),
    (r"\b(deposit|advance)\b", "security deposit"),
    (r"\b(evict\w*|vacate|throw\w* (me )?out|thrown out)", "eviction notice"),
    (r"\b(husband|wife|spouse|in-?laws|sasural|marital|married)\b", "marriage spouse domestic"),
    (r"\b(divorce|separation|separate|talaq|split up)\b", "divorce"),
    (r"\b(dowry|dahej)\b", "dowry"),
    (r"\b(maintenance|alimony|kharcha|gujara)\b", "maintenance"),
    (r"\b(custody)\b", "custody children"),
    (r"\b(bike|scooter|car|driving|drive|drove|traffic|challan|helmet|seat ?belt|licen[cs]e|dl|vehicle|motorcycle|two wheeler)\b", "motor vehicle traffic driving"),
    (r"\b(drunk|drink and drive|alcohol)\b", "drunk driving alcohol"),
    (r"\b(accident|crash|collision)\b", "accident motor vehicle compensation"),
    (r"\b(cheque|check bounce\w*|cheque bounce\w*|bounced)\b", "cheque dishonour bounce"),
    (r"\b(harass\w*|eve ?teas\w*|catcall\w*|lewd|groping|touch\w* me)", "harassment sexual harassment"),
    (r"\b(stalk\w*|following me|follows me)", "stalking"),
    (r"\b(child|children|kid|kids|minor|son|daughter|boy|girl) (is |was |being )?(abused|molested|touched)", "child sexual abuse pocso report"),
    (r"\b(minor|underage|under 18|juvenile|teenager)\b", "child juvenile minor"),
    (r"\b(old parents|elderly|senior citizen|aged parents|old age|parents are old|my parents)\b", "senior citizen parents maintenance"),
    (r"\b(property|land|plot|house|flat|ancestral|inheritance|inherit|will|succession|share in)\b", "property succession inheritance"),
    (r"\b(father died|mother died|passed away|died without)", "succession inheritance intestate"),
    (r"\b(arrest\w*|police took|detain\w*|custody|lock-?up|jail|picked up by police)", "arrest custody police rights"),
    (r"\b(bail|jamanat|zamanat)\b", "bail"),
    (r"\b(fir|police complaint|complaint to police|report to police|thana)\b", "FIR police complaint register"),
    (r"\b(lawyer|advocate|vakil|legal help|cannot afford|free legal)\b", "legal aid lawyer"),
    (r"\b(refund|defective|faulty|warranty|replacement|delivery|amazon|flipkart|shopkeeper|seller|product)\b", "consumer refund defective deficiency"),
    (r"\b(information from government|government office|pio)\b", "RTI information"),
    (r"\b(data|privacy|personal information|spam calls?)\b", "personal data privacy"),
    (r"\b(caste|casteist|dalit|adivasi)\b", "scheduled caste atrocity"),
    (r"\b(fake news|rumou?r|misinformation|false news)\b", "false statements public mischief rumour"),
    (r"\b(defam\w*|reputation|lies about me|spreading lies)", "defamation reputation"),
    (r"\b(borrowed|lent|loan|owes me|not returning (my )?money|recover money)\b", "money lent recovery debt suit limitation"),
    (r"\b(court marriage|love marriage|inter ?caste|inter ?religion|interfaith)\b", "special marriage act court marriage"),
    (r"\b(suicide)\b", "suicide"),
    (r"\b(false case|fake case|false complaint|false fir|falsely accused|falsely implicated|fake fir|false 498a)", "quash false FIR anticipatory bail inherent powers"),
    (r"\b(defend myself|self[- ]defen[cs]e|protect myself|defend my)", "private defence"),
    (r"\b(protest|rally|gathering)\b", "assembly protest"),
    (r"\b(gift deed|gifted)\b", "gift transfer property"),
    (r"\b(contract|agreement|signed)\b", "contract agreement"),
    (r"\b(time limit|deadline|how long|how many days|within how)\b", "time limit days"),
]

PROCEDURAL = re.compile(
    r"\b(how (do|can|to|should)|what (should|can|do) i do|what to do|steps?|process|procedure|where (do|can|to) i|"
    r"help me|i want to|i need to|can i (file|complain|report|get|claim|recover|sue)|my |me |someone|somebody|i was|i am being|i got)\b", re.I)
DEFINITIONAL = re.compile(r"\b(what is|what are|what's|meaning|define|definition|explain|difference|vs\.?|versus|concept|doctrine|matlab)\b", re.I)
PENALTY = re.compile(r"\b(punish\w*|penalty|fine|jail|sentence|saza|imprisonment)\b", re.I)
CASE = re.compile(r"\b(case|judgment|judgement|landmark|held|v\.|vs\.? state|supreme court ruled|verdict)\b", re.I)


def expand(query: str) -> tuple[str, list[str]]:
    """Return (expanded query, list of added legal terms)."""
    low = query.lower()
    added: list[str] = []
    for pat, terms in LAY_TO_LEGAL:
        if re.search(pat, low) and terms not in added:
            added.append(terms)
    return (query + " " + " ".join(added)).strip() if added else query, added


def question_kind(query: str) -> str:
    """procedural | definitional | penalty | case | general  (used for document-type priors)."""
    if CASE.search(query) and not PENALTY.search(query):
        return "case"
    if PENALTY.search(query):
        return "penalty"
    if DEFINITIONAL.search(query) and not re.search(r"\b(my|me|i)\b", query, re.I):
        return "definitional"
    if PROCEDURAL.search(query):
        return "procedural"
    return "general"


# Document-type priors by question kind (added to the fused score).
TYPE_PRIOR = {
    "procedural": {"guide": 0.020, "section": 0.004, "concept": 0.0, "case": -0.004, "maxim": -0.006, "term": -0.006},
    "definitional": {"concept": 0.014, "term": 0.006, "maxim": 0.008, "section": 0.004, "case": 0.002, "guide": -0.002},
    "penalty": {"section": 0.012, "guide": 0.0, "concept": -0.004, "case": -0.006, "maxim": -0.008, "term": -0.008},
    "case": {"case": 0.022, "concept": 0.004, "section": 0.0, "guide": -0.004, "maxim": -0.004, "term": -0.006},
    "general": {"section": 0.004, "guide": 0.004, "concept": 0.002, "case": 0.0, "maxim": -0.004, "term": -0.006},
}


# Words that signal a question is about law (used by the router to tell legal from general questions).
LEGAL_LEXICON = set("""
law laws legal legally illegal unlawful lawful act acts section sections case cases article articles clause rule rules court courts
judge judges judgment judgement verdict tribunal magistrate police fir complaint bail arrest arrested custody jail prison
crime crimes criminal offence offense offences punishment punishable penalty fine fined sentence rights right
lawyer advocate vakil sue suing notice petition writ appeal evidence witness constitution constitutional fundamental
ipc crpc bns bnss bsa rti cpa pocso posh contract agreement property tenant landlord rent lease divorce marriage
married dowry maintenance alimony custody consumer refund cheque salary wages employer employee harassment fraud
cheating theft murder rape assault accident challan licence license insurance cyber hacked privacy defamation
inheritance will succession ancestral eviction deposit void voidable liability negligence tort injunction decree
plaintiff defendant accused victim prosecution acquittal conviction charge sheet chargesheet cognizable bailable
summons warrant affidavit stamp registration deed gift sale mortgage arbitration mediation lok adalat legal aid
parliament amendment ordinance president governor supreme high district sessions doctrine maxim precedent ratio
allowed permitted entitled claim compensation damages penalty protection order abuse violence stalking kidnapping
trafficking forgery extortion robbery dacoity mischief trespass nuisance sedition hate speech
""".split())
