![Agent Crew](assets/cover.svg)

# Agent Crew

**Catch an outdated answer before it reaches a reader.** One local AI worker collects facts while another writes. A third checks the draft against the source and your requirements.

**[Download ZIP](../../releases/download/v1.0.0/agent-crew-1.0.0.zip)** &nbsp; · &nbsp; [SHA-256](../../releases/download/v1.0.0/SHA256SUMS.txt) &nbsp; · &nbsp; [Release notes](../../releases/tag/v1.0.0)

## Did the draft use the latest correction?

A concert update moves the entrance to Gate B but leaves ticket pickup at Gate A. Give the crew both announcements and require it to check both locations. A draft that sends everyone to B should come back for correction. A passing draft still goes to a person for a final look.

- **Change notices** — Check revised dates and unchanged exceptions together so a correction does not erase a still-valid instruction.
- **Product summaries** — Ask the reviewer to account for every required specification and point back to the lines that support it.

> [!TIP]
> Run `python demo.py`. In [the example brief](example.json), notice why the same desk can be wrong for deliveries and right for returns.

The demo replays fixed answers. A live run needs a compatible local model server. Three model calls can still share the same mistake.

## Does a day pass include the evening class?

Ask a chat assistant to write a friendly FAQ from a price sheet and the phrase “all classes included” can sound convincing. It takes a second read to spot the exception in a footnote.

**Worked example** — Give the crew two lines. A day pass covers every daytime class. Evening pottery requires a separate ticket. Ask for a one-sentence answer and require both the included sessions and the exception. Have the reviewer check the draft against the original lines. “Yes, every session is included” should fail that review.

**What you gain** — You can inspect the evidence behind each requirement before posting. A passing candidate still waits for your approval.

**When to keep it simple** — For a single clear price, reading the line yourself may be quicker than three model calls.

[Compare related tools](../../../genesis-suite/blob/codex/initial-release/TOOLS.md) · [Test against your current workflow](../../../genesis-suite/blob/codex/initial-release/WORKFLOWS.md)

## Try the review in 30 seconds

Use Python 3.10 or newer. The demo uses fixed responses and a temporary folder. No network, packages or model required.

```sh
python demo.py
```

```text
Desk A3, 12 cartons. -> rejected
Desk B7, 12 cartons. -> awaiting_host_check
```

The [example](example.json) starts with a tentative location, then corrects it. A3 is still valid for returns. The review needs to catch **which route each desk serves**.

## Run your own local model

Start a trusted local server that supports `/v1/chat/completions`, strict JSON schemas and two simultaneous requests. Set `CREW_MODEL` to its model ID. The default port is 8080. Only IPv4 loopback is used.

**macOS or Linux**

```sh
export CREW_MODEL='your-model-id'
export CREW_PORT=8080
python crew.py < example.json
```

**PowerShell**

```powershell
$env:CREW_MODEL = 'your-model-id'
$env:CREW_PORT = '8080'
Get-Content -Raw example.json | python crew.py
```

Change the objective, material and checks in the example. Use one to six requirements. Supply up to 120 lines and 7,000 UTF-8 bytes of nonprivate evidence. Set the action to `plan` to preview without inference. A `run` reserves one local batch. Set `CREW_SLOTS` below two to withhold capacity, or create a `STOP` file in the state directory to pause before the next wave. The caller is responsible for actual server capacity.

| State | Next action |
| --- | --- |
| **awaiting_host_check** | Compare the candidate with the original lines. Only the host can approve it. |
| **rejected** | Inspect the failed findings and revise the brief or the work. |
| **incomplete** | Check model format, output length and line references. |
| **blocked** | Check model settings, capacity or stop flags. |

The CLI exits with 2 when a completed run needs attention and 1 for a request error. A positive verdict is model feedback. A model can still be wrong, including when each call uses the same model. Workers have no tools and make no edits.

## Receipts without your source material

Send `{"action":"status"}` on standard input to see the last five receipts. They include per-role timings, token usage when supplied, a model fingerprint and the previous matching run ID. Cost is unknown. Receipts exclude raw source and generated answers. The local server may maintain separate logs.

State defaults to `~/.agent-crew`. Override it with `CREW_STATE_DIR` to isolate projects. Old receipts expire on writes after 30 days. Keep sensitive data out of requests.

Run `python -B -m unittest -v` for tests covering concurrency, admission, handoff integrity, malformed outputs and privacy.
