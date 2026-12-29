# Changelog

## v2.1 — free AI built in, no key needed (December 2026)
- New **free AI engine** that needs no API key, account or payment: open models on OVHcloud AI Endpoints' anonymous tier (Mistral Small 3.2, GPT-OSS 120B, DeepSeek V4.1 Flash, Gemma 4, Qwen 3.5), rotated to stay within the free limits, with Pollinations as backup.
- Automatic failover: a rate-limited model rests and the next one answers; an unreachable server is skipped at once; if every free service is busy, LAWTRACE's offline engine answers legal questions and Wikipedia answers general ones, so the chat never breaks.
- On by default, so open conversation, creative requests and Hindi replies work for every visitor. The answer shows which model wrote it.
- Privacy switch in **Ask → Settings** turns the free engine off for a visitor; `FREE_AI=false` turns it off for the whole deployment.
- Your own key is now optional, under **Settings → Use your own API key**.
- 10 new tests for the free engine (parsing, failover, cool-downs, reasoning-tag removal, fallback).

## v2.0 — conversational RAG (December 2026)

### Conversation
- Answers greetings, thanks, "who are you", "who made you", "what can you do" and similar small talk instantly.
- Remembers the conversation: follow-ups like "what is the punishment for it?" or "which court do I go to?" are read with the earlier topic.
- Understands everyday language ("my boss isn't paying me", "someone hacked my Instagram") through an everyday-to-legal term expansion lane.
- Answers general, non-legal questions: through the AI engine when a key is set, otherwise from Wikipedia with a link.
- Handles today's date and simple arithmetic ("15% of 2000").
- Responds to crisis language with Tele-MANAS (14416) and emergency (112) helplines before anything else.
- Says honestly when the library only partly covers a question instead of refusing outright.

### RAG engine
- Searches six document types instead of one: sections, step-by-step guides, concepts, cases, maxims and glossary terms (530 documents).
- New retrievers: LSA (latent semantic analysis) and a weighted expansion lane, alongside BM25 and TF-IDF; optional neural embeddings and cross-encoder unchanged.
- Weighted reciprocal rank fusion (weights chosen by grid search on the dev split), reranking with act mentions, title matches and question-type priors, and MMR diversity.
- Recognises bare section numbers ("section 144", "498A case") and 30+ act names in references.
- Confidence tiers (high, good, weak, none) and routing between legal, partial and general answers.
- AI engine layer supports Gemini, Groq, OpenRouter, OpenAI and Ollama, with streaming, automatic model fallback, friendly errors and an offline fallback if the engine fails mid-answer.
- Visitors can use their own API key for their session ("bring your own key").
- Answers now open with a direct answer, then "What the law says", "What you can do" steps and helplines; punishment questions state the punishment.

### Law library
- 19 new acts: IT Act, DPDP Act, Negotiable Instruments Act, Transfer of Property Act, Hindu Marriage Act, Special Marriage Act, Hindu Succession Act, Domestic Violence Act, Senior Citizens Act, Dowry Prohibition Act, POCSO, SC/ST Act, Juvenile Justice Act, POSH Act, Code on Wages, Motor Vehicles Act, CPC, Limitation Act, Arbitration Act.
- About 200 new provisions, including more of the Constitution, BNS, BNSS, BSA and Contract Act (312 in total).
- 24 step-by-step guides for everyday problems (FIR refused, cyber fraud, hacked account, cheque bounce, unpaid salary, divorce, domestic violence, traffic challan, road accident, senior citizens and more), with helplines.
- 33 concept explainers (cognizable vs non-cognizable, writs, basic structure, res judicata, pith and substance …).
- 16 more landmark cases (38 in total) and 47 more old-to-new mappings (103 in total).
- Time-sensitive facts checked for currency: labour codes in force from 21 November 2025, DPDP Rules phased to May 2027, BNS 106(2) still not in force, current traffic fines.

### New features
- **Chat with a document:** upload a judgment, act or contract; get an extractive summary, cited sections, dates and amounts, and answers with page numbers.
- **Drafting studio:** 8 letter templates with legal basis, editable preview, download and optional AI polish.
- **Notebook:** save answers and guides, export as Markdown.
- **Guides library** with "Ask about this".
- Follow-up suggestion chips, "Exam notes" and "Save" actions under answers.

### Interface
- Navigation simplified from nine tabs to five sections: Ask, Library, Tools, Study, About.
- Chat-first Ask page: settings in a popover, the search trace on demand, starter questions, answer badges (source, confidence, follow-up, engine).
- AI engine status in the header; Home button replaces "Leave court".
- Design refinements from an Impeccable design review: no emoji standing in for icons (Material icons and authored SVG), no one-sided accent bars, higher contrast for small text, themed scrollbars, caret and focus ring, fixed header crowding and text truncation, phone layouts checked.

### Evaluation and quality
- Evaluation set grown from 56 to 133 questions, with a held-out test split written before v2 and never used for tuning.
- Answer-level and strict metrics, routing accuracy, bootstrap confidence intervals, and a 7-configuration ablation study, shown in the app's Evaluation lab.
- 51 tests, including real-app tests with Streamlit's AppTest; the old Streamlit stub was removed.
