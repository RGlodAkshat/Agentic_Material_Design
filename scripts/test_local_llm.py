"""Small real local inference and tool-call round-trip check; no cloud or FE run."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from local_sim.agent import declaration
from local_sim.local_llm import OllamaProvider


def main():
    provider = OllamaProvider(ROOT)
    status = provider.status()
    print(json.dumps(status), flush=True)
    if not status["configured"]:
        return 1
    tools = [declaration("demo_status", "Read the local demo status before answering. Takes no arguments.")]
    messages = [{"role": "user", "parts": [{"text": "Call demo_status, then tell me its returned status in one sentence."}]}]
    response = provider.generate(messages, "Use the requested tool. Do not invent its result. Keep your final answer brief.", tools)
    if not response["calls"] or response["calls"][0]["name"] != "demo_status":
        print("Local model did not request the expected tool; check its template/runtime.", flush=True)
        return 1
    messages.extend([response["content"], {"role": "user", "parts": [{"function_response": {
        "name": "demo_status", "response": {"status": "LOCAL_TOOL_OK_742"}}}]}])
    answer = provider.generate(messages, "State the returned status exactly. No further tools.", tools, final=True)
    print(answer["text"], flush=True)
    print(json.dumps(answer["performance"]), flush=True)
    return 0 if "LOCAL_TOOL_OK_742" in answer["text"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
