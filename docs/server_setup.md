# Linux workstation deployment

The simulation website is installed at
`/home/akshat/Agentic_Material_Design` on `akshat@10.110.1.54`.
It runs in the `tpms` tmux session, bound to server loopback port 8765. The initial
small deployment check used two CPU solver threads; the later detailed-mesh
comparison used eight. The current launcher uses sixteen. Python, meshing, OpenCourant execution and conversion
run on the server. Your laptop browser displays the interface, plots and WebGL
animation. The server also runs Qwen3.5-35B-A3B (Q4_K_M) through a private
Ollama endpoint for Agent chat. Manual simulations do not require the LLM.

## Open the running server website

After SSH login, start the complete stack from any directory:

```bash
bash ~/Agentic_Material_Design/scripts/start_server.sh
```

The launcher starts the website with **16 CPU solver threads** and starts or
reuses the local GPU Ollama service with **Qwen3.5 35B-A3B**. Both run inside
tmux and survive logout. It verifies the native solver, downloaded model and
Agent configuration. Repeating it reuses healthy services and does not submit
jobs, restart services or interrupt a study. If an existing website has a
different thread/model configuration, it reports the mismatch and leaves it
running; change that configuration only after its work has finished.

For first-time dependency, solver and LLM installation, use
`bash ~/Agentic_Material_Design/scripts/start_server.sh --setup` with internet
enabled and the website stopped. Existing `.env` files are preserved. The
launcher passes its local-provider settings directly to the website process;
no credentials or cloud LLM are needed. `--help` lists options.

The optional `TPMS_LLM_GPU` selects a GPU for a newly started Ollama service.
`TPMS_JOBS_ROOT` selects a separate jobs directory for an independent workspace;
normally leave it unset. The normal website uses port 8765; `--port` can choose
another loopback port without changing the default workspace automatically.

The initial setup leaves a private forwarding helper running on this Windows
laptop. Open **http://localhost:8876**. If that address already works, do not
start another tunnel on the same port.

After closing the tunnel or restarting the laptop, run this in PowerShell and
enter your Linux account password when prompted:

```powershell
ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -L 127.0.0.1:8876:127.0.0.1:8765 akshat@10.110.1.54
```

Keep that terminal open. Visit **http://localhost:8876/setup** to create a case.
The different laptop/server ports are supported: requests must use a loopback
Host and a matching browser Origin. Other browser origins remain rejected.
The server is not listening publicly. Campus network/VPN connectivity to its
private address is required.

## View the server terminal or restart after a server reboot

Connect in another PowerShell terminal:

```powershell
ssh akshat@10.110.1.54
```

Then, on Linux:

```bash
tmux ls
tail -n 40 ~/tpms-website.log
```

The website's standard output and HTTP logs go to `~/tpms-website.log`.
Each simulation has its own solver logs in its saved job directory and in
the website's **Show terminal** dialog. The initial dependency/solver setup log
is `~/tpms-setup.log`.

Attach with `tmux attach -t tpms`. Press **Ctrl+B, then D** to detach while
leaving the process running. Disconnecting the laptop tunnel does not stop the
server or its current simulation. A server reboot does stop tmux; start again
with the command below only when the `tpms` session is absent:

```bash
tmux new-session -d -s tpms -c /home/akshat/Agentic_Material_Design 'exec .venv/bin/python -u -m local_sim.web --threads 16 --port 8765 >> /home/akshat/tpms-website.log 2>&1'
```

Reopening the tunnel then restores laptop access to saved results. If a worker
was interrupted by a reboot, its existing interruption handling applies; it is
not silently resumed or labelled successful.

## Server LLM and Agent chat

Open **http://localhost:8876/agent** and select **Qwen3.5 35B-A3B · Server
(Q4_K_M)** in the model menu. It is the server default. Start with **Auto ·
direct**; **Reasoning · slower** enables extended model reasoning. Public answer
text streams into the chat; tool activity and simulation study cards use the
same existing interface. Saved runs and imported files remain on this server.
Select a saved run before asking about it. Research mode is unavailable with
this provider; it does not silently fall back to Gemini.

The server-only `.env` contains no Google credentials or IITB internet token:

```dotenv
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:35b
OLLAMA_CONTEXT_LENGTH=32768
OLLAMA_TIMEOUT_SECONDS=300
```

The laptop's separate `.env` and 4B installation are unchanged. Model
availability is checked separately: the server's selector marks the 4B model
unavailable unless that model is also downloaded there.

Ollama is installed without sudo in `~/.local/opt/ollama`; model files are in
`~/.local/share/ollama/models`. The checked-in setup script pins Ollama v0.40.6
and verifies the archive SHA-256 published in the official GitHub release.
Ollama verifies downloaded model blobs. Installation on a fresh Linux x86_64
account requires an authenticated internet connection:

```bash
cd ~/Agentic_Material_Design
bash scripts/setup_server_llm.sh
```

The `tpms-ollama` tmux session binds only `127.0.0.1:11434`, disables Ollama
cloud features, disables the Vulkan fallback, and selects physical GPU 0 by its
UUID for CUDA inference. Only one model/request is loaded
at a time, with a 32K token context. The FEM solver now uses sixteen CPU
threads. These tmux sessions survive SSH logout but do not restart after a
server reboot. If `tmux ls` shows no `tpms-ollama`, start it before the website:

```bash
cd ~/Agentic_Material_Design
tmux new-session -d -s tpms-ollama -c "$PWD" 'exec bash scripts/start_server_llm.sh >> /home/akshat/tpms-ollama.log 2>&1'
```

Inspect runtime status or check a real tool-call round trip:

```bash
~/.local/opt/ollama/bin/ollama ps
nvidia-smi
tail -n 40 ~/tpms-ollama.log
.venv/bin/python scripts/test_local_llm.py
```

For chat-only testing, ask “Explain a neural network in two sentences.” Then
attach a completed run and ask “Read the attached run, report its measured
metrics and numerical checks, and plot its recorded force against time. Do not
run another simulation.” Simulations require the existing review/approval or
**Run within limits** permission; choosing a local LLM does not bypass those
limits. Mechanical interpretation guidance is loaded from
`docs/agent_mechanics.md`; it is conditional guidance, not experimental proof.

Installation was checked on 19 October 2026: Q4_K_M, 32,768 context tokens,
41/41 model layers on CUDA, and approximately 22.2 GB reported model VRAM. A
real tool-call round trip passed. Browser checks observed public streamed
answer updates, read the saved `4459b292edf7` impact run, called its plot and
diagnosis tools, and rendered the history chart inline with no browser errors
or simulation submissions. Warm examples took approximately 2.3 seconds for
chat and 4.4 seconds for run analysis; these are individual observations, not
response-time guarantees. First loading/CUDA initialisation takes longer.
Verification files are in `results/server_llm_20261019/`. All 247 local unit
tests passed; the 31 focused Linux tests passed with four optional cloud-SDK
tests skipped.

## First installation on a fresh Linux account

Transfer a clean copy of the current working source through SSH file transfer.
Exclude `.env`, credential files, `.git`, Windows `.venv`, `.tools`, caches and
generated `runs`. The initial deployment included current uncommitted source
changes and retained the repository's curated reference results. Its source
manifest records SHA-256 hashes.

For downloads, authenticate the server's IITB internet connection yourself:

```bash
curl --location-trusted --user YOUR_LDAP_ID "https://internet-sso.iitb.ac.in/login.php" > /dev/null
```

Enter the internet access token at curl's password prompt. It is not the Linux
account password. Do not put tokens in source, shell commands or shared logs.
The original laptop `.env` and its access token were not transferred.

From the copied repository:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt
.venv/bin/python -m pip check
.venv/bin/python -m local_sim setup
```

Python 3.12.3 and all pinned requirements were installed successfully on this
machine. Setup selects the Linux x86-64 OpenCourant package and checks its
pinned SHA-256 before extraction. No sudo, GUI, Node, Gemini SDK or model
download was needed. Installed simulation runs do not require internet access.

Use the CPU for the current FEM solver. Changing its thread count requires
restarting the website when its worker is idle. Neither the original two-thread
setting nor the later eight-thread setting is a measured optimum. The
LLM and parallel campaign execution remain separate future work.

## Verified first browser-submitted simulation

On 18 October 2026 (Asia/Kolkata), one unchanged **Gyroid quick impact** case
was selected in the browser, taken through all six input steps, preflighted,
and submitted through **Run simulation**. No additional native simulation was
started during the deployment check.

| Recorded item | Value |
| --- | --- |
| Run ID | `4459b292edf7` |
| Results URL | `http://localhost:8876/results?run=4459b292edf7` |
| Specimen | 20 x 20 x 20 mm, one cell per axis, six samples per cell |
| Shell thickness | 0.5 mm |
| Material | Assumed PLA, unchanged example |
| Impactor | 0.1 kg, 10 mm drop height, 4 ms physical duration |
| Mesh | 236 specimen nodes, 368 shell triangles |
| Solver target | Native `linux64`, OpenCourant `latest-20261011`, two threads |
| Starter / Engine exit codes | Both 0 |
| Native Engine wall time | 12.6584 s |
| Peak contact force | 103.5075 N |
| Maximum compression | 0.1836808 mm |
| Peak internal energy | 0.008648212 J |
| Rebound coefficient | 0.90338049 |
| Recorded output | 2,000 history samples; 31 animation frames |
| Numerical status | `checks_incomplete`: five checks passed; convergence unavailable |

This verifies deployment and execution, not experimental accuracy or fracture
resistance. The coarse example has no convergence study. All numerical check
statuses and the existing reviewed Starter warning remain in its saved evidence.

Evidence is retained on the server:

```text
/home/akshat/Agentic_Material_Design/runs/web/4459b292edf7/run/
    request.json, case.json, mesh.json, metadata.json, execution.json
    starter.log, engine.log, events.jsonl, history.csv
    summary.json, animation.json.gz, report.html
```

Microsoft Edge browser automation exercised actual submission, progress,
terminal logs, selected inputs, force/displacement and energy plots, numerical
checks, WebGL rendering and animation playback through the SSH tunnel. No
browser errors were recorded. Refreshing the result URL reopened the saved run
without resubmission. The origin-guard HTTP integration suite passed 14 tests.

Disk space used by model weights is zero; no local or cloud LLM was enabled.
Models and `/data` access are unnecessary for this initial simulation setup.

## Detailed eight-thread baseline

The subsequent browser-submitted run `ca01348dc50d` used the predeclared sample-7
titanium-gyroid compression case at 48 samples per cell (11,620 nodes and
22,336 shell triangles), with eight solver threads. It completed successfully;
Engine wall time was 3,182.313 s and total server job time 3,200.731 s.
The measured apparent modulus was 0.725743 GPa versus the approximately
1.080 GPa digitised reference, a -32.80% difference. All six available checks
passed; convergence remains unavailable. No full validation is claimed.

Open [the saved result](http://localhost:8876/results?run=ca01348dc50d),
[the two-page PDF](../results/server_comparison_20261018/Gyroid_Server_Comparison_8_Threads.pdf)
or [benchmark/evidence notes](../results/server_comparison_20261018/README.md).
The server remains configured for eight threads. Later thread-scaling runs must
keep the physical case, mesh, integration/output settings and solver build fixed.
