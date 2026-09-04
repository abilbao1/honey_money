import os
import sys
import argparse
from datetime import datetime, timezone
# Add project root to PYTHONPATH
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
import json
import warnings
import pandas as pd
from dotenv import load_dotenv

warnings.filterwarnings("ignore", message="Direct use of automatic function calling.*")

# Import Pydantic schemas, Validator and unified LLM abstraction
from src.orchestration.fast_schemas import ContextFastSchema, SynthesizerFastSchema
from src.llm import LLMRouter, LLMRequest
from src.orchestration.validator_runner import (
    ValidatorRunner,
    _extract_issues,
    _should_validate,
    load_critical_fields_from_strategy,
)

STRATEGY_FILE_MAP = {
    "MID_LARGE": "mid_large.json",
    "SMALL": "small_cap.json",
    "MID_LARGE_COMPOUNDER": "mid_large.json",
    "SMALL_CAP_ASYMMETRY": "small_cap.json",
}


def load_agent_instructions(agent_name):
    path = f".agents/agents/{agent_name}/agent.md"
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
        parts = content.split('---')
        if len(parts) >= 3:
            return parts[2].strip()
        return content


class StrategyMismatchError(Exception):
    """Raised when the Parquet strategy_id does not match the orchestrator's strategy_id."""
    pass


class FastOrchestrator:
    def __init__(self, strategy_id: str, run_id: str = ""):
        load_dotenv()
        self.router = LLMRouter.get_instance()
        self.context_cfg = self.router.config.resolve_agent_config("context_fast")
        self.synth_cfg = self.router.config.resolve_agent_config("synthesizer_fast")
        self.context_model = self.context_cfg.model
        self.synth_model = self.synth_cfg.model
        self.strategy_id = strategy_id
        self.run_id = run_id or f"fast_run_{strategy_id.lower()}_{datetime.now().strftime('%Y%m%d')}"

        # Load strategy config
        strategy_file = STRATEGY_FILE_MAP.get(strategy_id.upper(), f"{strategy_id.lower()}.json")
        strategy_path = os.path.join(os.path.dirname(__file__), "../../config/strategies", strategy_file)
        if not os.path.exists(strategy_path):
            raise FileNotFoundError(f"Strategy file not found at: {strategy_path}")

        with open(strategy_path, 'r', encoding='utf-8') as f:
            self.strategy_json = json.load(f)

        self.context_sys_prompt = load_agent_instructions("context_fast")
        self.synth_sys_prompt = load_agent_instructions("synthesizer_fast")
        self.critical_fields = load_critical_fields_from_strategy(self.strategy_json)

        # Validator runner instance
        self.validator_runner = ValidatorRunner(
            run_id=self.run_id,
            output_base="data/runs",
            strategy_json=self.strategy_json,
        )

    def validate_strategy_match(self, df: pd.DataFrame) -> None:
        """Verify that the Parquet strategy_id matches this orchestrator's strategy_id.

        Raises StrategyMismatchError if there is a mismatch, preventing cross-strategy
        contamination (e.g., running MID_LARGE orchestrator on small-cap Parquet).
        """
        if "strategy_id" not in df.columns:
            print(
                f"[WARNING] Parquet has no 'strategy_id' column. "
                f"Cannot verify strategy match. Running as '{self.strategy_id}'."
            )
            return

        parquet_strategies = df["strategy_id"].dropna().unique().tolist()
        if not parquet_strategies:
            print(
                f"[WARNING] Parquet 'strategy_id' column is all-null. "
                f"Running as '{self.strategy_id}'."
            )
            return

        canonical = self.strategy_json.get("strategy_id", self.strategy_id)
        mismatches = [s for s in parquet_strategies if s != canonical]
        if mismatches:
            raise StrategyMismatchError(
                f"Parquet contains strategy_id(s) {mismatches} but orchestrator "
                f"expects '{canonical}'. Aborting to prevent cross-strategy contamination."
            )

    def validate_baseline(self, ticker: str, baseline_str: str):
        try:
            baseline = json.loads(baseline_str)
            if "valuation_metrics" not in baseline and "implied_expectations" not in baseline:
                return None, f"[{ticker}] BLOCKED: Falta reverse DCF / implied_expectations."

            # PLAUSIBILITY CHECK: CONSENSUS_SCALE_ANOMALY
            bm = baseline.get("business_metrics", {})
            revenue_ttm = bm.get("revenue")
            ce = baseline.get("consensus_estimates", {})
            consensus_revenue_y1 = (ce.get("rev_1y") or {}).get("value")

            if revenue_ttm and consensus_revenue_y1:
                try:
                    rev_ttm_val = float(revenue_ttm)
                    cons_y1_val = float(consensus_revenue_y1)
                    if cons_y1_val > 5.0 * rev_ttm_val or cons_y1_val < 0.2 * rev_ttm_val:
                        return None, (
                            f"[{ticker}] BLOCKED: CONSENSUS_SCALE_ANOMALY "
                            f"(Consensus Y1 {cons_y1_val:.0f} vs TTM {rev_ttm_val:.0f})"
                        )
                except ValueError:
                    pass

            return baseline, None
        except Exception as e:
            return None, f"[{ticker}] SKIP: JSON cuantitativo inválido ({str(e)})."

    def _build_lineage(self, ticker: str, row: pd.Series, run_id: str) -> dict:
        """Build the lineage envelope injected into every output JSON."""
        return {
            "ticker": ticker,
            "run_id": run_id,
            "strategy_id": self.strategy_json.get("strategy_id", self.strategy_id),
            "strategy_version": self.strategy_json.get("strategy_version", str(row.get("strategy_version", "1.0"))),
            "data_cutoff": str(row.get("data_cutoff", "UNKNOWN")),
            "context_model": self.context_model,
            "synth_model": self.synth_model,
            "schema_version": "1.0",
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_or_run_validation(self, ticker: str, row: pd.Series, original_baseline: dict) -> dict:
        """Ensure validation record exists for ticker. Returns validation result dict."""
        val_path = os.path.join("data/runs", self.run_id, "validation", f"{ticker}.json")
        if os.path.exists(val_path):
            with open(val_path, "r", encoding="utf-8") as f:
                return json.load(f)

        company_name = row.get("company_name", ticker)
        issues = _extract_issues(ticker, row, self.critical_fields)

        if not _should_validate(row, issues):
            clean_result = {
                "ticker": ticker,
                "overall_status": "VALIDATED",
                "validated_fields": [],
                "summary": "Clean baseline. No critical issues or warnings detected.",
                "original_baseline": original_baseline,
                "validated_baseline": original_baseline,
                "_lineage": {
                    "run_id": self.run_id,
                    "ticker": ticker,
                    "validator_model": self.validator_runner.model,
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "issues_count": 0,
                },
            }
            os.makedirs(os.path.dirname(val_path), exist_ok=True)
            with open(val_path, "w", encoding="utf-8") as f:
                json.dump(clean_result, f, indent=2, ensure_ascii=False)
            return clean_result

        print(f"[{ticker}] Running Validator Agent ({len(issues)} issues flagged)...")
        return self.validator_runner.validate_ticker(ticker, company_name, issues, original_baseline)

    def run_single(self, ticker: str, row: pd.Series, output_dir: str, lineage: dict):
        """Ejecuta la pipeline FAST (Validator -> Context -> Synthesizer) con escrituras atómicas."""
        raw_qb = row.get("quantitative_baseline", "{}")
        original_baseline, err = self.validate_baseline(ticker, raw_qb)
        if err:
            print(err)
            return

        ticker_dir = os.path.join(output_dir, ticker)
        os.makedirs(ticker_dir, exist_ok=True)

        # 1. VALIDATION STEP
        val_record = self.get_or_run_validation(ticker, row, original_baseline)
        val_status = val_record.get("overall_status", "VALIDATED")

        if val_status == "INVALID":
            print(f"[{ticker}] BLOCKED: Validator assigned status INVALID. Skipping downstream agents.")
            blocked_payload = {
                "_lineage": lineage,
                "ticker": ticker,
                "status": "BLOCKED",
                "validation_summary": val_record.get("summary", ""),
            }
            with open(os.path.join(ticker_dir, "blocked_by_validator.json"), "w", encoding="utf-8") as f:
                json.dump(blocked_payload, f, indent=2, ensure_ascii=False)
            return

        validated_baseline = val_record.get("validated_baseline") or original_baseline
        validated_fields = val_record.get("validated_fields", [])

        print(f"\n[{ticker}] VALIDADO ({val_status}). Iniciando Fase FAST...")

        # 2. CONTEXT FAST
        print(f"[{ticker}] -> Context FAST Agent ({self.context_cfg.provider} / {self.context_model})...")
        context_prompt = (
            f"TICKER: {ticker}\n"
            f"STRATEGY: {self.strategy_id}\n"
            f"DATA_CUTOFF: {lineage.get('data_cutoff', 'UNKNOWN')}\n"
            f"VALIDATION STATUS: {val_status}\n"
            f"VALIDATED ADJUSTMENTS / EVIDENCE:\n{json.dumps(validated_fields, indent=2)}\n"
            f"BASELINE CUANTITATIVO VALIDADO:\n{json.dumps(validated_baseline, indent=2)}\n"
            f"BASELINE CUANTITATIVO ORIGINAL:\n{json.dumps(original_baseline, indent=2)}\n"
            f"Construye el Context FAST en estricto formato JSON acorde al esquema definido."
        )

        try:
            context_req = LLMRequest(
                agent_name="context_fast",
                system_instruction=self.context_sys_prompt,
                prompt=context_prompt,
                temperature=0.2,
                response_schema=ContextFastSchema,
                run_id=self.run_id,
            )
            context_response = self.router.generate(context_req)
            if context_response.structured_data:
                context_result = context_response.structured_data.model_dump()
            else:
                context_result = json.loads(context_response.content)
            lineage["context_provider"] = context_response.provider
            lineage["context_model"] = context_response.model
            lineage["context_fallback"] = context_response.is_fallback
            lineage["context_requested_model"] = context_response.requested_model
            lineage["context_actual_model"] = context_response.actual_model
            lineage["context_model_fallback_used"] = context_response.model_fallback_used
            lineage["context_provider_fallback_used"] = context_response.provider_fallback_used
            lineage["context_fallback_reason"] = context_response.fallback_reason
        except Exception as e:
            print(f"[{ticker}] ERROR en Context FAST: {e}")
            context_result = {"error": str(e)}

        # Atomic write for context_fast.json
        context_output = {"_lineage": lineage, **context_result}
        tmp_context_path = os.path.join(ticker_dir, "context_fast.json.tmp")
        final_context_path = os.path.join(ticker_dir, "context_fast.json")
        with open(tmp_context_path, "w", encoding='utf-8') as f:
            json.dump(context_output, f, indent=2, ensure_ascii=False)

        if "error" in context_result:
            error_log_path = os.path.join(ticker_dir, "context_fast_error.json")
            os.replace(tmp_context_path, error_log_path)
            print(f"[{ticker}] Context FAST error preserved at {error_log_path}. Synthesizer blocked.")
            return

        os.replace(tmp_context_path, final_context_path)

        # 3. SYNTHESIZER FAST
        print(f"[{ticker}] -> Synthesizer FAST Agent ({self.synth_cfg.provider} / {self.synth_model})...")
        synth_prompt = (
            f"TICKER: {ticker}\n"
            f"STRATEGY: {self.strategy_id}\n"
            f"DATA_CUTOFF: {lineage.get('data_cutoff', 'UNKNOWN')}\n"
            f"STRATEGY_RULES:\n{json.dumps(self.strategy_json, indent=2)}\n"
            f"BASELINE CUANTITATIVO VALIDADO:\n{json.dumps(validated_baseline, indent=2)}\n"
            f"CONTEXT FAST:\n{json.dumps(context_result, indent=2)}\n"
            f"Construye el Synthesizer FAST y emite el Veredicto en estricto formato JSON."
        )

        try:
            synth_req = LLMRequest(
                agent_name="synthesizer_fast",
                system_instruction=self.synth_sys_prompt,
                prompt=synth_prompt,
                temperature=0.1,
                response_schema=SynthesizerFastSchema,
                run_id=self.run_id,
            )
            synth_response = self.router.generate(synth_req)
            if synth_response.structured_data:
                synth_result = synth_response.structured_data.model_dump()
            else:
                synth_result = json.loads(synth_response.content)
            lineage["synth_provider"] = synth_response.provider
            lineage["synth_model"] = synth_response.model
            lineage["synth_fallback"] = synth_response.is_fallback
            lineage["synth_requested_model"] = synth_response.requested_model
            lineage["synth_actual_model"] = synth_response.actual_model
            lineage["synth_model_fallback_used"] = synth_response.model_fallback_used
            lineage["synth_provider_fallback_used"] = synth_response.provider_fallback_used
            lineage["synth_fallback_reason"] = synth_response.fallback_reason
        except Exception as e:
            print(f"[{ticker}] ERROR en Synthesizer FAST: {e}")
            synth_result = {"error": str(e)}

        # Atomic write for synthesizer_fast.json and summary.md
        synth_output = {"_lineage": lineage, **synth_result}
        tmp_synth_path = os.path.join(ticker_dir, "synthesizer_fast.json.tmp")
        final_synth_path = os.path.join(ticker_dir, "synthesizer_fast.json")
        with open(tmp_synth_path, "w", encoding='utf-8') as f:
            json.dump(synth_output, f, indent=2, ensure_ascii=False)

        if "error" in synth_result:
            error_synth_path = os.path.join(ticker_dir, "synthesizer_fast_error.json")
            os.replace(tmp_synth_path, error_synth_path)
            print(f"[{ticker}] Synthesizer FAST error preserved at {error_synth_path}.")
            return

        os.replace(tmp_synth_path, final_synth_path)

        summary_md = synth_result.get("summary_markdown", "Sin resumen markdown.")
        tmp_summary_path = os.path.join(ticker_dir, "synthesizer_fast_summary.md.tmp")
        final_summary_path = os.path.join(ticker_dir, "synthesizer_fast_summary.md")
        with open(tmp_summary_path, "w", encoding='utf-8') as f:
            f.write(summary_md)
        os.replace(tmp_summary_path, final_summary_path)

        print(f"[{ticker}] FAST COMPLETE. Guardado de forma atómica en {ticker_dir}")

    def prepare_batch_jsonl(self, df: pd.DataFrame, batch_output_path: str):
        """Genera un archivo JSONL para enviar las empresas por Batch API a Context FAST."""
        print(f"Preparando Batch JSONL en {batch_output_path}...")

        with open(batch_output_path, 'w', encoding='utf-8') as f:
            for idx, row in df.iterrows():
                ticker = row['ticker']
                baseline, err = self.validate_baseline(ticker, row.get('quantitative_baseline', '{}'))
                if err:
                    print(err)
                    continue

                context_prompt = (
                    f"TICKER: {ticker}\n"
                    f"STRATEGY: {self.strategy_id}\n"
                    f"DATA_CUTOFF: {row.get('data_cutoff', 'UNKNOWN')}\n"
                    f"BASELINE CUANTITATIVO:\n{json.dumps(baseline, indent=2)}\n"
                    f"Construye el Context FAST en estricto formato JSON acorde al esquema definido."
                )

                request_body = {
                    "id": f"context_{ticker}",
                    "request": {
                        "model": f"models/{self.context_model}",
                        "contents": [{"parts": [{"text": context_prompt}]}],
                        "systemInstruction": {"parts": [{"text": self.context_sys_prompt}]},
                        "generationConfig": {
                            "responseMimeType": "application/json",
                            "temperature": 0.2
                        }
                    }
                }
                f.write(json.dumps(request_body) + "\n")

        print("JSONL generado. Usa `client.batches.create(file=...)` para lanzarlo.")


def _parse_args():
    parser = argparse.ArgumentParser(description="Investment OS — FAST Orchestrator")
    parser.add_argument(
        "--parquet", "-p",
        required=False,
        default="",
        help="Path to enriched Parquet file. Defaults to investment_os outputs for the given strategy."
    )
    parser.add_argument(
        "--output", "-o",
        required=False,
        default="",
        help="Output folder for run artifacts. Defaults to data/runs/fast_run_<strategy>_<date>."
    )
    parser.add_argument(
        "--run-id", "-r",
        required=False,
        default="",
        help="Explicit Run ID (e.g. fast_run_001). Defaults to folder name."
    )
    parser.add_argument(
        "--strategy", "-s",
        required=False,
        default="MID_LARGE",
        choices=["MID_LARGE", "SMALL"],
        help="Strategy to run (MID_LARGE or SMALL). Must match the Parquet strategy_id."
    )
    parser.add_argument(
        "--ticker", "-t",
        required=False,
        default="",
        help="Run only this ticker. If omitted, runs all tickers in the Parquet."
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()

    # Resolve paths
    _REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../"))
    _STRATEGY_PARQUET_MAP = {
        "MID_LARGE": os.path.join(_REPO_ROOT, "investment_os", "outputs", "candidates_enriched_mid-large.parquet"),
        "SMALL": os.path.join(_REPO_ROOT, "investment_os", "outputs", "candidates_enriched_small.parquet"),
    }

    parquet_file = args.parquet or _STRATEGY_PARQUET_MAP.get(args.strategy, "")
    if not parquet_file or not os.path.exists(parquet_file):
        print(f"ERROR: Parquet not found at '{parquet_file}'. Use --parquet to specify path.")
        sys.exit(1)

    run_date = datetime.now().strftime("%Y%m%d")
    run_id = args.run_id or f"fast_run_{args.strategy.lower()}_{run_date}"
    output_folder = args.output or os.path.join(
        os.path.dirname(__file__), "../../data/runs", run_id
    )
    os.makedirs(output_folder, exist_ok=True)

    orchestrator = FastOrchestrator(args.strategy, run_id=run_id)
    df = pd.read_parquet(parquet_file)

    # Validate strategy match before processing anything
    orchestrator.validate_strategy_match(df)

    if args.ticker:
        df = df[df["ticker"] == args.ticker]
        if df.empty:
            print(f"ERROR: Ticker '{args.ticker}' not found in Parquet.")
            sys.exit(1)

    print(f"Processing {len(df)} tickers under run_id '{run_id}'. Output: {output_folder}")

    for idx, row in df.iterrows():
        ticker = row["ticker"]
        lineage = orchestrator._build_lineage(ticker, row, run_id)
        orchestrator.run_single(ticker, row, output_folder, lineage)

    print(f"\nFAST run complete. Artifacts in: {output_folder}")
