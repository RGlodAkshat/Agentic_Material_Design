# Local Qwen agent on Windows

The Agent model dropdown supports **Qwen3.5 4B · Local (Q4_K_M)** through Ollama.
It uses the existing Python tools for memory, files, saved-run inspection, plots,
comparisons, diagnosis, simulation batches, cancellation and finite iterative
optimisation. Selecting this model never falls back to Gemini or refreshes ADC.
Local research mode is disabled; attach documents or use saved evidence instead.

## Streaming in chat

Local Qwen and Gemini chat responses use their native streaming APIs. Public
answer text appears progressively in chat with formatted Markdown, a pulsing
activity dot and a writing cursor. The animation respects reduced-motion settings;
it does not delay generated text with an artificial typewriter effect.

The browser receives Server-Sent Events from the existing turn worker. Refreshing
the page, switching chats and returning, or reconnecting does not resend the prompt
or start another simulation. If that connection fails, the chat uses short JSON
polls to recover the same live text. Scrolling upward to read does not force the
view back to the bottom. **Stop response** closes generation at the next received
chunk, preserves received public text and clearly marks it incomplete. While the
model is loading, processing context or thinking, a waiting indicator remains;
streaming reduces the wait for the first readable text, not inference time itself.

Only public text is streamed. Private thinking and unfinished function arguments
are excluded. Tool calls are buffered, validated and executed only after the model
response completes. Stream errors or truncated tool responses do not execute
partial calls. Previously completed tools and independent campaign workers retain
their existing cancellation behaviour.

Quick test: start a new chat and ask "Explain a neural network in eight numbered
points and give a simple example, using about 350 words." Text should grow while
**Stop response** is visible. Refresh during generation to check reconnection,
then try stopping another long reply. Native API references:
[Ollama streaming](https://docs.ollama.com/api/streaming) and
[Google Gen AI streaming](https://googleapis.github.io/python-genai/#generate-content-synchronous-streaming).

## Install once

From the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_local_llm.ps1
```

The helper downloads the official pinned Ollama Windows installer (0.40.4),
checks its SHA-256 against the official release, verifies its Windows signature,
installs it, downloads `qwen3.5:4b-q4_K_M`, and tests a real tool-call round trip.
Existing cloud settings are preserved. Installer and model downloads need the
internet; subsequent local chat and simulation use do not require GCP.
The model download is approximately 3.3 GB; the runtime and running context need
additional disk/memory. Installer files stay in ignored `.tools/` and model files
are managed by Ollama under the Windows user profile.

## Start the complete application

Use the same one-command launcher as before:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1 -Restart -Threads 1
```

Open **http://localhost:8765/agent**. The launcher also starts the local Ollama
service if needed. `-Restart` reloads an idle existing backend after updates;
it refuses to interrupt active simulations, campaigns or model responses.
For normal subsequent sessions, the flag is optional. Keep the website terminal
open. Local inference may warm up more slowly on its first message. One CPU
thread performed better for these tiny demo meshes in this machine check;
larger meshes should be timed separately. This setting controls the FE solver,
not the local model's GPU acceleration.

The ignored `.env` contains:

```dotenv
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:4b-q4_K_M
OLLAMA_CONTEXT_LENGTH=16384
OLLAMA_TIMEOUT_SECONDS=180
```

No API key is required. The endpoint must be loopback HTTP. Remote endpoints,
redirects and proxy forwarding are rejected. Keep the service on localhost.
The model is pinned to this tag; the UI cannot change the endpoint or permissions.
The launcher-created runtime permits one loaded model and one parallel inference.

Choose **Auto · direct** for a demo. **Fast · no thinking** also disables extended
thinking, with a smaller response budget. **Reasoning · slower** enables thinking
and a larger output budget; it does not map to a Gemini reasoning level.
Public activity updates show requested actions and tool observations. Private
model thinking is not exposed as a factual execution log.

## Mechanical knowledge and memory

[`docs/agent_mechanics.md`](agent_mechanics.md) is automatically read into the
system context for every chat response, with its checksum recorded in activity.
Edit that file to maintain the project reference; no retraining is needed. It
covers units, loading, apparent modulus, force/displacement, work versus
dissipation, numerical-quality checks and bounded experiment interpretation.
Download it from **Files & memory → Mechanical interpretation guide**.

The reference describes project numerical screens, and explains why a "good"
force, stress or displacement requires an application-specific allowable.
It is not an experimental material certificate. Live run values and numerical
checks remain the evidence for each answer. User preferences remain in the
existing editable project memory, separately from this reference.

## Professor demo: exact prompts

Select the **local Qwen** entry, use **Auto · direct**, and start a new chat.
For simulation commands select **Simulations → Run within limits**. Leave the
small default limits (3 cases, 120 seconds/case, 300 seconds total) in place.
Review mode instead attaches a card requiring **Check workload → Approve & start**.

1. Memory and definitions:

   > Remember that my demo objective is to minimise peak contact force. Explain the difference between lattice stiffness and constituent Young's modulus, and why there is no universal safe contact force.

2. Real simulation:

   > Run the built-in gyroid_quick_impact example now. Use the existing example unchanged. Start one simulation within my selected limits and show its real campaign card. Do not browse the web.

   Watch the inline study card. Open **Show terminal** to inspect native logs.
   A model answer ending does not stop its independent simulation worker.

3. Results and graph:

   Attach the completed run using **Saved run**, then send:

   Selected-run inputs, scalar results and numerical-check statuses are loaded
   automatically in both **Chat** and **Run analysis** modes. You can simply ask
   "What happened in this test?" without typing its ID. Expand **Actions &
   observations** to see the run that was loaded. This is a read of saved data;
   it does not start another simulation. Plots, histories and detailed logs are
   fetched with tools when needed. A prepared or failed run is reported with its
   actual state, without inventing missing results.

   > Read the attached run. Plot contact_force_n against time_s. Report the measured peak force and maximum compression, and explain the recorded numerical checks. Do not start another simulation.

   The graph appears directly above the explanation in chat as soon as its data
   is ready. Use **Expand chart** for a larger view, or download its SVG and
   recorded data from the card. Existing saved chart replies display inline too.

4. Uploaded batch:

   Attach `examples/agent_batches/quick_impact_batch.json`, then send:

   > Run all configurations in the attached file exactly as supplied. Run them sequentially within my selected limits and attach the real study card.

5. Bounded optimisation (new chat if context becomes long):

   > Using gyroid_quick_impact as the baseline, minimise peak_contact_force_n by varying specimen.shell_wall_thickness_mm over [0.5, 0.55]. Run at most 2 simulations. Use allow_incomplete as an explicitly exploratory quality policy. Keep all other inputs fixed. Start the study within my selected limits; show the measured best eligible result when it finishes. Do not browse.

   No target is implied here. To exercise target stopping, explicitly add a
   numeric peak-force target in N appropriate to your recorded baseline. The
   controller also stops on max evaluations, time caps, patience or grid exhaustion.

6. Cancellation:

   Click the study's **Cancel study**, or ask:

   > Cancel this chat's active simulation study. Preserve its logs and completed results.

The chat's **Stop response** stops the model/tool loop; study cancellation has
its own control so already-started compute is not confused with text generation.

## Inspect local operation

In a fresh terminal:

```powershell
ollama ps
nvidia-smi
.\.venv\Scripts\python.exe -X utf8 scripts/test_local_llm.py
```

If `ollama` is not yet on the current terminal PATH, use
`& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" ps`.
`ollama ps` reports loaded context and GPU/CPU split. The LLM can use the NVIDIA
GPU while OpenCourant uses CPU threads; this does not accelerate FE physics.
Avoid concurrent games or other large GPU workloads during the demo.

When unavailable, the dropdown and chat note report the reason. Start Ollama,
rerun setup if the model is missing, then reload the page. Do not interpret an
unstarted/failed request as a completed simulation. Context and output limits
produce explicit errors; start a new chat or ask about fewer runs. There is no
silent paid fallback. A small local model can still misunderstand an instruction;
review the actual attached study inputs and results.

Official references: [model tag](https://ollama.com/library/qwen3.5:4b-q4_K_M),
[Windows runtime](https://docs.ollama.com/windows),
[tool calling](https://docs.ollama.com/capabilities/tool-calling),
[context memory](https://docs.ollama.com/context-length).

## Machine check: 16 October 2026

The installed model reports Q4_K_M, digest
`d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04`.
Ollama reported a 16,384-token context with all 3.65 GB of its loaded model/runtime
allocation in VRAM. A short warmed-up response measured about 70 generated
tokens/s; full agent replies vary with prompt length and requested tools.

All 229 automated tests passed. Real local-model checks exercised Markdown memory,
the interpretation guide, imported two-case execution, saved-run plots, diagnosis,
comparisons, a two-evaluation adaptive stop, a one-case objective-target stop,
and cancellation of an active native job. Local fast/direct and thinking modes
both produced real replies. Web research remains unavailable for local Qwen.

Browser checks on the main localhost website used Microsoft Edge at 1440×1050
and 390×844 with no application console errors. The actual browser flow selected
local Qwen, granted execution within limits, submitted the built-in impact case,
read native normal-termination logs, selected the completed saved run and opened
the generated force chart. That demo recorded approximately 103.51 N peak force,
0.18368 mm compression and 0.79943 g specimen mass. Its native engine took
approximately 8.9 seconds with one solver thread. These are operational checks,
not new experimental validation or a guarantee that every model explanation is correct.
