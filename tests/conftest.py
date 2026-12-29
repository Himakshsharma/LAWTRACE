import os
import sys
from pathlib import Path

# Tests run offline and deterministic: no AI engine, no Wikipedia calls.
os.environ["WEB_FALLBACK"] = "false"
os.environ["LLM_PROVIDER"] = "offline"
for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY"):
    os.environ.pop(k, None)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
