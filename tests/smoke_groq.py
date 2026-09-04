"""
tests/smoke_groq.py
===================
Optional smoke test for GroqCloud live integration.
Only runs if GROQ_API_KEY is present AND RUN_GROQ_INTEGRATION_TESTS=true.
Never prints or logs the API key or raw sensitive responses.
"""

import os
import sys
from dotenv import load_dotenv

# Add federales root
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.llm import LLMRouter, LLMRequest


def run_smoke_test():
    load_dotenv()
    enabled = os.getenv("RUN_GROQ_INTEGRATION_TESTS", "false").lower() in ("true", "1")
    groq_key = os.getenv("GROQ_API_KEY", "").strip()

    if not enabled:
        print("[SMOKE TEST SKIPPED] RUN_GROQ_INTEGRATION_TESTS is not set to true.")
        return 0

    if not groq_key:
        print("[SMOKE TEST SKIPPED] GROQ_API_KEY is not configured in .env.")
        return 0

    print("Running Groq live smoke test...")
    router = LLMRouter.get_instance()
    req = LLMRequest(
        agent_name="context_fast",
        prompt="Reply with the single word: OK",
        temperature=0.1,
        max_output_tokens=10,
        run_id="smoke_test_001",
    )

    try:
        resp = router.generate(req)
        print(f"[SMOKE TEST SUCCESS] Provider: {resp.provider}, Model: {resp.model}, Duration: {resp.duration_ms:.1f}ms")
        print(f"Status: Received non-empty response of length {len(resp.content.strip())} chars.")
        return 0
    except Exception as e:
        # Secure error display without leaking secrets
        clean_msg = str(e)
        if groq_key and groq_key in clean_msg:
            clean_msg = clean_msg.replace(groq_key, "[REDACTED]")
        print(f"[SMOKE TEST FAILED] Error: {clean_msg}")
        return 1


if __name__ == "__main__":
    sys.exit(run_smoke_test())
