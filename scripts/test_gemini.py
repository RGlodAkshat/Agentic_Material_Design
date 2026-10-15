"""Send a small example prompt using the repo's .env and Vertex ADC."""
import argparse
import sys

from check_llm_access import main as check_llm


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", default="What is a neural network? Explain simply and give one example, in under 200 words.")
    args = parser.parse_args()
    return check_llm(["--prompt", args.prompt])


if __name__ == "__main__":
    # Keep generated Unicode readable in PowerShell, including redirected output.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
