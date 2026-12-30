# LAWTRACE

[![CI](https://github.com/Himakshsharma/LAWTRACE/actions/workflows/ci.yml/badge.svg)](https://github.com/Himakshsharma/LAWTRACE/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Streamlit](https://img.shields.io/badge/Streamlit-app-FF4B4B)
![License](https://img.shields.io/badge/license-MIT-green)

**Live app:** [lawtrace.streamlit.app](https://lawtrace.streamlit.app)

*Founded and created by **Himaksh Sharma**.*

**One place for Indian law.** Talk to LAWTRACE the way you'd talk to a person: *"my boss hasn't paid my salary"*, *"someone hacked my Instagram"*, *"what is res judicata?"*, *"and what's the punishment for it?"*. It finds the exact law, explains it in plain words with citations, gives you steps to act, and shows how it found the answer.

![Entrance](assets/screenshot-gate.png)

## What's inside

| Section | What it does |
|---|---|
| **Ask** | A conversational legal assistant. It handles greetings and follow-up questions, understands everyday language, Hindi and Hinglish, answers legal questions from its library with citations, and answers any other question through its free AI engine (no key or sign-up). A **trace** panel shows each step of the search. Exam-ready mode adds old-law equivalents and cases to cite. |
| **Library** | 29 bare acts with plain-language notes, 24 step-by-step guides for everyday problems, 38 landmark cases on a timeline, the IPC/CrPC/Evidence Act → BNS/BNSS/BSA converter (103 mappings), Latin maxims and a 90-term glossary. |
| **Tools** | **Chat with a document**: upload a judgment, act or contract and ask questions with page citations. **Draft a letter**: 8 ready templates (RTI, police complaint, cheque-bounce notice, deposit refund, salary demand, consumer notice, senior-citizen maintenance). **Simplify a clause** and **check an agreement** for unfair terms. |
| **Study** | Auto-generated practice quizzes and a notebook of saved answers you can export. |
| **About** | Architecture, the evaluation lab (with ablation study), data sources and AI engine setup. |

![Ask page with trace](assets/screenshot-ask.png)

## How it works

```
Question (English / Hindi / Hinglish)
 → small talk · crisis safety · date & arithmetic           (answered instantly)
 → follow-up resolution with conversation memory            ("what's the punishment for it?")
 → language bridge + everyday-to-legal term expansion        ("salary" → wages, employer …)
 → explicit reference resolver                               (IPC 420 → BNS 318, "section 144", Article 21)
 → 4 retrieval lanes: BM25 · TF-IDF · LSA · expansion lane   (+ optional neural embeddings)
 → weighted reciprocal rank fusion → rerank → MMR diversity → confidence tier
 → route: legal | partial | general
 → answer: free AI engine grounded in retrieved sources (failover across models), or offline composer
 → citation verifier (flags any section the AI cites that wasn't retrieved)
```

- **532 searchable documents** of six types: sections, guides, concepts, cases, maxims and glossary terms.
- **Grounded:** legal answers are built only from retrieved sources; the app says when the library doesn't cover something.
- **Free AI built in, no key or sign-up:** open models on OVHcloud AI Endpoints' free anonymous tier (rotated to stay within limits), then Pollinations, then LAWTRACE's own offline engine and Wikipedia. Legal answers never depend on the AI being up.
- **Optional keys:** Gemini, Groq, OpenRouter, OpenAI or a local Ollama model, for higher limits. Not needed.
- **Safe:** crisis language gets helplines (Tele-MANAS 14416, 112) before anything else.

## Evaluation

`python -m evaluation.run_eval` scores retrieval on 113 legal questions (dev and held-out test) and routing on 133 questions including small talk and general questions. The test split was written before the v2 engine and never used for tuning; fusion weights were chosen by grid search on dev.

| Held-out test | Hit@1 | Hit@5 | MRR | Routing accuracy |
|---|---|---|---|---|
| LAWTRACE v2 (full system) | 86.0% (95% CI 74–95%) | 100% | 0.917 | 98% |

Ablation on the same test questions (Hit@1): BM25 only 86.0%, TF-IDF only 83.7%, LSA only 81.4%, v1 hybrid 83.7%, full v2 86.0%. On this curated, keyword-rich library, plain BM25 is a strong baseline and the configurations are statistically tied. No single method is best on both splits: LSA alone leads on dev (91.4%) but is last on test (81.4%), and BM25 ties on test but trails on dev (84.3%). The full v2 system is the only configuration near the top on both (dev 88.6%, test 86.0%), which is why it is the default; its other gains are in conversation handling. Full tables are in `evaluation/results.md` and the app's Evaluation lab. `--ragas` adds RAGAS faithfulness and answer relevancy when an AI key is set.

![Evaluation lab](assets/screenshot-lab.png)

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
streamlit run app.py
pytest
```

## AI engine: nothing to set up

LAWTRACE answers everything out of the box, with no API key, account or payment:

1. **OVHcloud AI Endpoints** (EU, GDPR): open models such as Mistral Small 3.2, GPT-OSS 120B and DeepSeek V4.1 Flash on the free anonymous tier (2 requests per minute per model, so LAWTRACE rotates between models).
2. **Pollinations**, a free open-source AI service, if OVHcloud is busy.
3. **LAWTRACE's offline engine** (and Wikipedia for general questions) if both are busy.

With the free engine on, the question and the matching law text are sent to the service that writes the reply; visitors can switch it off in **Ask → Settings**. Set `FREE_AI=false` to turn it off for everyone, or `FREE_AI_OVH_MODELS` to choose models.

Optional, for higher limits: add `GEMINI_API_KEY`, `GROQ_API_KEY` or `OPENROUTER_API_KEY` in Streamlit **Secrets** (or `.streamlit/secrets.toml` locally), or paste a key in **Ask → Settings** for one session.

## Add the full text of more acts

Download bare-act PDFs from [India Code](https://www.indiacode.nic.in/) into `data/raw/`, named like `Bharatiya Nyaya Sanhita__2023.pdf`, then:

```bash
python -m lawtrace.ingestion.chunker --input data/raw --output data/processed/chunks.jsonl
```

Restart the app; the new sections are searched and cited automatically.

## Project layout

```
app.py                     Streamlit app: entrance + Ask, Library, Tools, Study, About
lawtrace/conversation.py   small talk, safety, utilities, follow-up resolution, routing
lawtrace/data/             acts, sections, guides, concepts, cases, conversions, maxims, glossary (JSON)
lawtrace/retrieval/        BM25, TF-IDF, LSA, expansion, hybrid fusion + rerank + MMR
lawtrace/generation/       AI engines (free keyless lanes + optional keys), prompts, offline composer, Wikipedia, orchestrator
lawtrace/tools/            document chat, drafting studio, simplifier, clause scanner, converter + quiz
lawtrace/ingestion/        PDF parser and section-aware chunker
lawtrace/ui/               theme (CSS) and HTML components
evaluation/                eval set (dev + held-out test), metrics, ablation
tests/                     engine, tools and real-app (Streamlit AppTest) tests
```

See [CHANGELOG.md](CHANGELOG.md) for what changed in v2.

## Disclaimer

LAWTRACE gives information, not legal advice. Built-in provisions are study summaries, not the official wording; laws and their enforcement change. Check the official text on India Code, and for help with a real situation contact a lawyer or free legal aid (NALSA helpline 15100).
