"""Conversation layer: small talk, utilities, safety, follow-up resolution and routing.

Routes
    smalltalk  greetings, thanks, 'who are you', 'what can you do', …   (answered instantly)
    utility    today's date / time, simple arithmetic                   (answered instantly)
    crisis     self-harm language                                        (supportive reply + helplines)
    legal      the law library answers it                               (RAG)
    partial    clearly legal, but the library only partly covers it     (RAG + honest gap)
    general    not a legal question                                     (AI engine, or Wikipedia offline)
"""
from __future__ import annotations

import ast
import datetime as dt
import operator
import re
from dataclasses import dataclass

from .retrieval import expansion, lexical

FOUNDER = "Himaksh Sharma"
_LEXICON_STEMS = {lexical.stem(w) for w in expansion.LEGAL_LEXICON}

_N = lambda s: re.sub(r"\s+", " ", re.sub(r"[^\w\s'%+\-*/().×÷^]", " ", s.lower())).strip()  # noqa: E731

SMALLTALK = {
    "greeting": r"(hi+|hello+|hey+|hii+|hola|namaste|namaskar|hey there|hi there|hello there|good (morning|afternoon|evening|day)|yo|greetings|sup|wassup|what'?s up)( (lawtrace|there|buddy|friend|bot))?",
    "how_are_you": r"(how are (you|u)|how r u|how'?s it going|how are things|how do you do|kaise ho|kya haal hai|how have you been|how is your day|how'?s your day)( today| doing)?",
    "thanks": r"(thanks?( you)?( so much| a lot| very much)?|thank u|thx|ty|tysm|dhanyavaa?d|dhanyawaa?d|shukriya|thanks lawtrace|great,? thanks|ok thanks|okay thanks)",
    "bye": r"(bye+|goodbye|good bye|see (you|ya)( later| soon)?|good night|take care|alvida|tata|cya|talk (to you )?later|that'?s all)",
    "identity": r"(who are (you|u)|what are you|what is your name|what'?s your name|your name|are you (a )?(bot|robot|human|ai|real|chatgpt|a person)|introduce yourself|tell me about yourself)",
    "capabilities": r"(what can (you|u) do( for me)?|what can (you|u) help( me)? with|what do you do|help|help me|how (do|can) i use (this|you|lawtrace|this app)|how does (this|lawtrace) work|what is lawtrace|features|what are your features|guide me|menu|start|what all can you do|what should i ask( you)?)",
    "creator": r"(who (made|created|built|developed|designed|founded|owns) (you|this|lawtrace|this app|this website|this project)|who is (your|the) (creator|founder|developer|maker|owner)|who'?s behind (this|lawtrace)|founder|creator)",
    "compliment": r"((you are|you'?re|this is|that'?s|that was|lawtrace is) (great|awesome|amazing|good|helpful|smart|nice|cool|brilliant|excellent|perfect|very helpful|so helpful)|good job|well done|nice|awesome|great|cool|wow|perfect|excellent|love it|love this)",
    "ack": r"(ok+|okay|okk|hmm+|alright|got it|fine|sure|yes|yeah|yep|no|nope|k|right|i see|understood|noted)",
    "insult": r"((you are|you'?re|this is|lawtrace is) (useless|stupid|dumb|bad|terrible|wrong|bakwas)|useless|bakwas)",
}
_SMALLTALK_RE = {k: re.compile(rf"^{v}[\s!.?]*$") for k, v in SMALLTALK.items()}
_GREETING_PREFIX = re.compile(r"^(hi+|hello+|hey+|namaste|good (morning|afternoon|evening))[\s,!.]+", re.I)

CRISIS = re.compile(
    r"\b(kill myself|killing myself|end my life|ending my life|want to die|wanna die|suicidal|take my (own )?life|"
    r"hurt myself|harm myself|self[- ]harm|cut myself|no reason to live|don'?t want to live|better off dead|"
    r"khud ?kushi|aatmahatya|आत्महत्या|मरना चाहता|मरना चाहती)\b", re.I)

_DATE_Q = re.compile(r"^(what('?s| is) (the )?(date|day|time)( today| now| right now)?( in india)?|today'?s date|(tell me )?(the )?current (date|time)|what day is (it|today)|aaj (ki )?(date|tareekh)( kya hai)?)\s*\??$")
_MATH_Q = re.compile(r"^(what is|what'?s|calculate|compute|solve|find)?\s*([\d\s.+\-*/()%×÷^x]+|\d+(\.\d+)?\s*%\s*of\s*\d+(\.\d+)?)\s*\??$")

PRONOUN = re.compile(r"\b(it|this|that|these|those|they|them|their|its|he|she|him|her|same|such|above|there|ye|yeh|isme|uska|iska)\b", re.I)
CONNECTOR = re.compile(r"^(and|also|but|so|then|what about|how about|and what|what if|and if|tell me more|more|explain more|elaborate|why|ok and|okay and|aur|or what|any exceptions?)\b", re.I)
_DUMMY_IT = re.compile(r"\b(is|was|will|would) it (legal|illegal|lawful|unlawful|allowed|ok|okay|possible|a crime|an offence|an offense|true|mandatory|compulsory|necessary|safe|wrong|right)\b", re.I)
QUESTION_WORDS = set(("what which who whom whose when where why how can could should would will is are do does did may might shall "
                      "tell explain give show me i my mine you your please go get make take send need want know happen apply "
                      "approach use pay much many long").split())
# Generic 'aspects' of a topic: asking about these continues the earlier topic rather than starting a new one.
ASPECTS = set(lexical.tokenize(
    "punishment punish penalty fine jail sentence bail court appeal time limit deadline days day procedure process steps "
    "step file filing notice document documents fee fees cost right rights exception exceptions exempt waive waived waiver "
    "waiting period legal law section old new equivalent example examples meaning case cases remedy remedies option options "
    "evidence proof form format online offline compensation amount maximum minimum"))


@dataclass
class Resolution:
    query: str                     # what we search with
    followup: bool = False
    context: str = ""              # earlier topic we merged in
    greeting_prefix: bool = False


def smalltalk_kind(text: str) -> str | None:
    t = _N(text)
    if not t:
        return "ack"
    if len(t.split()) > 9:
        return None
    for kind, rx in _SMALLTALK_RE.items():
        if rx.match(t):
            return kind
    return None


def strip_greeting(text: str) -> tuple[str, bool]:
    m = _GREETING_PREFIX.match(text.strip())
    if m and len(text.strip()[m.end():].split()) >= 2:
        return text.strip()[m.end():], True
    return text, False


def is_crisis(text: str) -> bool:
    return bool(CRISIS.search(text))


def content_tokens(text: str) -> list[str]:
    return [t for t in lexical.tokenize(text) if t not in QUESTION_WORDS]


def resolve(question: str, history: list[dict], idf: dict | None = None) -> Resolution:
    """Merge a follow-up ('what is the punishment for it?') with the earlier topic."""
    q, greeted = strip_greeting(question)
    prev = next((m for m in reversed(history or []) if m.get("role") == "user" and m.get("route") in ("legal", "partial", None)), None)
    if not prev:
        return Resolution(q, greeting_prefix=greeted)
    prev_q = prev.get("resolved") or prev.get("content", "")
    prev_ctx = prev_q + " " + " ".join(prev.get("topics", []))
    prev_tok = set(lexical.tokenize(prev_ctx))
    toks = content_tokens(q)
    new_topic = [t for t in toks if t not in prev_tok and t not in ASPECTS
                 and (t in _LEXICON_STEMS or (idf or {}).get(t, 0) >= 5.0)]
    definite = bool(re.search(r"\b(the|that|this|those)\s+\w+", q, re.I))
    follow = False
    if CONNECTOR.search(q.strip()):
        follow = True
    elif new_topic:
        follow = False
    elif PRONOUN.search(_DUMMY_IT.sub(" ", q)) and len(toks) <= 5:
        follow = True
    elif definite and len(toks) <= 5:
        follow = True
    elif len(toks) <= 2 or (len(toks) <= 3 and any(t in ASPECTS or t in prev_tok for t in toks)):
        follow = True
    if not follow:
        return Resolution(q, greeting_prefix=greeted)
    return Resolution(f"{q} {prev_q}".strip(), followup=True, context=prev_q, greeting_prefix=greeted)


# ── canned replies ─────────────────────────────────────────────────────────────
CAPABILITIES = (
    "Here's what I can do:\n\n"
    "- **Answer legal questions** in plain words, citing the exact section, from the Constitution, the new criminal laws (BNS, BNSS, BSA) and 26 other Acts\n"
    "- **Help with everyday problems**: police complaints, cyber fraud, salary, rent, divorce, cheque bounce, traffic challans and more, step by step\n"
    "- **Explain concepts and cases** like res judicata, the basic structure doctrine or Kesavananda Bharati\n"
    "- **Convert old sections** (IPC 420 → BNS 318), **simplify clauses**, **check a rent agreement**, **draft letters** and **read your own PDFs**\n\n"
    "Try asking: *\"My landlord isn't returning my deposit\"* or *\"What is anticipatory bail?\"*"
)

REPLIES = {
    "greeting": "Hello! I'm LAWTRACE, your guide to Indian law. Ask me anything, from *\"Can police arrest me without a warrant?\"* to *\"What is IPC 420 now?\"*",
    "how_are_you": "I'm doing well, thanks for asking! Ready to help. What legal question is on your mind today?",
    "thanks": "You're welcome! If anything else comes up, just ask.",
    "bye": "Goodbye, and take care! Remember: for a real legal problem, free legal aid is available on the NALSA helpline **15100**.",
    "identity": f"I'm **LAWTRACE**, an AI assistant for Indian law, created by **{FOUNDER}**. I answer from a library of Indian laws and cite the exact sections, so you can check everything I say.\n\n" + CAPABILITIES,
    "capabilities": CAPABILITIES,
    "creator": f"LAWTRACE was founded and created by **{FOUNDER}** as a one-place study and research companion for Indian law students and citizens.",
    "compliment": "Thank you, that's kind of you! What would you like to explore next?",
    "ack": "Sure. Ask me your next question whenever you're ready.",
    "insult": "Sorry I missed the mark. Could you tell me what you were looking for? Rephrasing with a few more details (what happened, where, and what you want to do) helps me find the right law.",
}

CRISIS_REPLY = (
    "I'm really sorry you're feeling this way. You don't have to go through it alone.\n\n"
    "- **Tele-MANAS (free, 24×7, many languages): 14416** or 1-800-891-4416\n"
    "- **Emergency: 112**\n\n"
    "If you can, please reach out to someone you trust right now. If you'd like, you can also tell me what's going on, "
    "including any legal trouble that's weighing on you, and I'll help however I can."
)


def utility_answer(text: str) -> str | None:
    t = _N(text)
    if _DATE_Q.search(t):
        now = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30)))
        return f"It's **{now.strftime('%A, %d %B %Y')}**, {now.strftime('%I:%M %p').lstrip('0')} India time."
    m = _MATH_Q.match(t)
    if m and re.search(r"\d", t) and re.search(r"[+\-*/%×÷^x]|\bof\b", t):
        expr = m.group(2).strip()
        try:
            value = _safe_eval(expr)
        except Exception:
            return None
        shown = f"{value:,.4f}".rstrip("0").rstrip(".") if isinstance(value, float) else f"{value:,}"
        return f"**{expr} = {shown}**"
    return None


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _safe_eval(expr: str):
    pct = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", expr)
    if pct:
        return float(pct.group(1)) * float(pct.group(2)) / 100
    expr = expr.replace("×", "*").replace("÷", "/").replace("^", "**")
    expr = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "*", expr)
    node = ast.parse(expr, mode="eval").body

    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            if isinstance(n.op, ast.Pow) and abs(ev(n.right)) > 12:
                raise ValueError("exponent too large")
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("unsupported")

    return ev(node)


def route_from_trace(trace: dict) -> str:
    if trace["references"]:
        return "legal"
    if trace["legal_signal"]:
        return "legal" if trace["confidence"] in ("high", "medium") else "partial"
    return "general"


TASK_REQUEST = re.compile(r"\b(write|compose|draft|create|make|generate|translate|summari[sz]e|code|program|poem|story|essay|joke|song|lyrics|rap|email|letter|recipe|plan)\b", re.I)
