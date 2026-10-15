"""Check configured ADC and make one bounded Vertex Gemini inference request.

Run with the repo's .venv Python. No credentials are printed or copied to .env.
No simulations, cloud resources, API enablement or billing settings are changed.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def emit(stage, status, **fields):
    print(json.dumps({"stage": stage, "status": status, **fields}), flush=True)


def safe_error(error):
    """Keep diagnostics useful without exposing credential-bearing strings."""
    message = str(getattr(error, "message", None) or error)
    message = re.sub(r"(?i)(Bearer\s+)[^\s\"']+", r"\1[REDACTED]", message)
    message = re.sub(r"(?i)((?:access_token|refresh_token|client_secret|api_key)[\s\"']*[:=][\s\"']*)[^\s\"'&,}]+", r"\1[REDACTED]", message)
    message = re.sub(r"ya29\.[A-Za-z0-9._-]+", "[REDACTED]", message)
    return message[:1500]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--adc-only", action="store_true", help="Check and refresh ADC without model inference")
    parser.add_argument("--prompt", help="Send a custom prompt and print the full generated text")
    args = parser.parse_args(argv)
    if args.prompt is not None and (not args.prompt.strip() or args.adc_only):
        parser.error("--prompt must be nonempty and cannot be combined with --adc-only")
    try:
        from dotenv import load_dotenv
        import google.auth
        from google.auth.transport.requests import Request
        from google import genai
        from google.genai import errors, types
    except ImportError:
        emit("dependencies", "missing", message="Install requirements-llm.txt with this environment's Python.")
        return 1

    if not args.env_file.is_file():
        emit("configuration", "missing", message="Create .env from .env.example or supply --env-file.")
        return 1
    # Explicit process settings take precedence, as they should on hosted systems.
    load_dotenv(args.env_file, override=False, interpolate=False)
    infrastructure_project = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
    project = os.environ.get("GENAI_GOOGLE_CLOUD_PROJECT", "").strip() or infrastructure_project
    quota_project = os.environ.get("GOOGLE_CLOUD_QUOTA_PROJECT", "").strip() or project
    location = os.environ.get("GOOGLE_CLOUD_LOCATION", "").strip()
    model = os.environ.get("GEMINI_MODEL", "").strip()
    if not project or not location or not model or project == "your-project-id" or model == "your-gemini-model-id":
        emit("configuration", "invalid", message="Set GENAI_GOOGLE_CLOUD_PROJECT (or GOOGLE_CLOUD_PROJECT), GOOGLE_CLOUD_LOCATION and GEMINI_MODEL.")
        return 1
    if os.environ.get("LLM_AUTH_METHOD", "adc").lower() != "adc" or os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "true").lower() != "true":
        emit("configuration", "invalid", message="This checker requires Vertex AI with ADC.")
        return 1
    try:
        timeout_s = float(os.environ.get("LLM_REQUEST_TIMEOUT_SECONDS", "30"))
        if not 1 <= timeout_s <= 120:
            raise ValueError
    except ValueError:
        emit("configuration", "invalid", message="LLM_REQUEST_TIMEOUT_SECONDS must be between 1 and 120.")
        return 1
    emit("configuration", "loaded", project=project, infrastructure_project=infrastructure_project,
         quota_project=quota_project, location=location, model=model, authentication="ADC")

    def bounded_request(*request_args, **request_kwargs):
        request_kwargs.setdefault("timeout", timeout_s)
        return transport(*request_args, **request_kwargs)

    transport = Request()
    try:
        try:
            credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"],
                                                 quota_project_id=quota_project, request=bounded_request)
        except google.auth.exceptions.DefaultCredentialsError as error:
            emit("adc", "not_found", message=safe_error(error), next_step="Run gcloud auth application-default login locally. Do not share the ADC file or tokens.")
            return 2
        try:
            credentials.refresh(bounded_request)
        except google.auth.exceptions.GoogleAuthError as error:
            emit("adc", "refresh_failed", message=safe_error(error), next_step="Reauthenticate the intended ADC identity locally, then retry.")
            return 3
        emit("adc", "refreshed", credential_type=type(credentials).__name__)
        if args.adc_only:
            emit("inference", "not_tested", message="ADC refresh alone does not prove Vertex permissions, model access, billing or API enablement.")
            return 0
        started = time.monotonic()
        if args.prompt is not None:
            print("\nPrompt:\n" + args.prompt + "\n\nWaiting for Gemini...", flush=True)
        try:
            with genai.Client(vertexai=True, project=project, location=location, credentials=credentials,
                              http_options=types.HttpOptions(api_version="v1", timeout=int(timeout_s * 1000),
                                                             retry_options=types.HttpRetryOptions(attempts=1))) as client:
                response = client.models.generate_content(
                    model=model, contents=args.prompt if args.prompt is not None else "Reply with exactly LLM_ACCESS_OK. No other text.",
                    config=types.GenerateContentConfig(max_output_tokens=1024 if args.prompt is not None else 256, temperature=0))
            # Read only generated text parts; ignore reasoning/tool/media payloads.
            text = "".join(part.text or "" for candidate in (response.candidates or [])[:1]
                           for part in (candidate.content.parts if candidate.content else []) or []
                           if not part.thought).strip()
            usage = response.usage_metadata
            if args.prompt is not None:
                if not text:
                    emit("inference", "no_text", message="The request returned no answer text; inspect the finish reason or increase the output budget.",
                         finish_reason=str(response.candidates[0].finish_reason) if response.candidates else None)
                    return 6
                print("\nGemini response:\n\n" + text + "\n", flush=True)
            emit("inference", "accessible", elapsed_seconds=round(time.monotonic() - started, 2),
                 **({"response":text[:200], "expected_reply_received":text == "LLM_ACCESS_OK"} if args.prompt is None else {}),
                 prompt_tokens=usage.prompt_token_count if usage else None,
                 total_tokens=usage.total_token_count if usage else None,
                 message="Live inference accepted for this exact project, location, model and ADC identity.")
            return 0
        except errors.APIError as error:
            code = error.code
            hints = {400:"Inspect the model/request error; no settings were changed.",
                     401:"Check ADC identity, expiry and any authentication policy.",
                     403:"Check the reported reason: IAM, Vertex API enablement, billing or organization policy may block access.",
                     404:"Check the exact model ID and its availability in this project/location. No fallback model was used.",
                     429:"Check quota or capacity and retry later."}
            if code == 403 and "dunning" in str(getattr(error, "message", "")).lower():
                hints[403] = ("Google reports a project/billing eligibility restriction. Project billing can still show enabled. "
                              "Ask the billing administrator or Google Cloud Support to investigate the exact dunning denial. "
                              "Signing in again or installing packages will not resolve that provider decision. "
                              "The model's availability has not yet been established.")
            emit("inference", "rejected", http_status=code, message=safe_error(error),
                 next_step=hints.get(code,"Inspect the provider error and retry after resolving it."))
            return 4
        except Exception as error:
            emit("inference", "connection_failed", error_type=type(error).__name__, message=safe_error(error))
            return 5
    finally:
        transport.session.close()


if __name__ == "__main__":
    sys.exit(main())
