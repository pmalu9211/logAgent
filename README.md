# LLM-Based Log Anomaly Detection — PoC

A complete proof-of-concept system that uses **Gemini** to detect anomalous error patterns in summarized log data, compare them against historical baselines, and maintain an editable rule file (`anomaly_detection.md`) as persistent memory.

---

## Table of Contents

- [Quick Start](#quick-start)
- [Architecture](#architecture)
- [How It Works](#how-it-works)
  - [1. Log Normalization](#1-log-normalization)
  - [2. Baseline Comparison](#2-baseline-comparison)
  - [3. LLM Reasoning with Gemini](#3-llm-reasoning-with-gemini)
  - [4. The anomaly\_detection.md Rule File](#4-the-anomaly_detectionmd-rule-file)
  - [5. Terminal Feedback Loop](#5-terminal-feedback-loop)
- [Input Format](#input-format)
- [Output Format](#output-format)
- [End-to-End Example Flow](#end-to-end-example-flow)
- [Project Structure](#project-structure)
- [Extending the System](#extending-the-system)

---

## Quick Start

### Prerequisites

- Python 3.10+
- A Gemini API key ([get one here](https://aistudio.google.com/apikey))

### Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set your API key
cp .env.example .env
# Edit .env and paste your GEMINI_API_KEY

# 3. Run with sample data
python main.py

# 4. Run without the interactive feedback loop
python main.py --no-feedback

# 5. Run with your own input
python main.py path/to/your_input.json
```

---

## Architecture

```
┌─────────────────┐
│  Input JSON      │  ← summarized 5-min window (sample_input.json)
└────────┬────────┘
         ▼
┌─────────────────┐
│  Normalizer      │  ← deterministic regex normalization
│  (normalizer.py) │
└────────┬────────┘
         ▼
┌─────────────────┐
│  Baseline        │  ← compute spike ratios & RPS-adjusted ratios
│  (baseline.py)   │
└────────┬────────┘
         ▼
┌─────────────────────────────────────────────┐
│  LLM Reasoner (reasoner.py)                 │
│  ┌─────────────────────────────────────┐    │
│  │  Gemini API                         │    │
│  │  - receives comparisons + context   │    │
│  │  - reads anomaly_detection.md       │    │
│  │  - returns ranked anomalies + JSON  │    │
│  └─────────────────────────────────────┘    │
└────────┬────────────────────────────────────┘
         ▼
┌─────────────────┐     ┌─────────────────────────┐
│  Terminal Output │     │  anomaly_detection.md    │
│  (feedback.py)   │────▶│  (rules.py handler)      │
│  ← user feedback │     │  ← persistent memory     │
└─────────────────┘     └─────────────────────────┘
```

---

## How It Works

### 1. Log Normalization

**Module:** `normalizer.py`

The normalizer replaces variable parts of log messages with typed placeholders, producing deterministic templates. It uses **strict regex matching only** — no semantic merging.

| Variable Type | Placeholder | Example |
|---|---|---|
| User IDs | `<USER_ID>` | `userId=U401` → `userId=<USER_ID>` |
| App IDs | `<APP_ID>` | `applicationId=APP401` → `applicationId=<APP_ID>` |
| Transaction IDs | `<TX_ID>` | `transactionId=TX401` → `transactionId=<TX_ID>` |
| Timestamps | `<TIMESTAMP>` | `2026-04-13T10:25:57+05:30` → `<TIMESTAMP>` |
| UUIDs | `<UUID>` | `abc12345-dead-beef-cafe-000000000001` → `<UUID>` |
| IP addresses | `<IP>` | `10.0.3.42:5432` → `<IP>` |
| Large numbers | `<NUM>` | `30000` → `<NUM>` |

**Important:** `"invalid signature"` and `"signature invalid"` remain different templates. The system never merges different phrasings.

### 2. Baseline Comparison

**Module:** `baseline.py`

For each normalized error template, the system computes:

| Signal | Formula | Purpose |
|---|---|---|
| **Spike ratio** | `current_count / baseline_count` | Raw count increase |
| **RPS-adjusted ratio** | `spike_ratio / (current_rps / baseline_rps)` | Whether growth is proportional to traffic |
| **Is new** | `baseline_count == 0` | Never-before-seen error |

A spike ratio of 7.25× with an RPS ratio of 1.2× gives an RPS-adjusted ratio of ~6.04× — the error is growing much faster than traffic.

### 3. LLM Reasoning with Gemini

**Module:** `reasoner.py`

Gemini receives a carefully structured prompt containing:

1. **Window metadata** — timestamp, day, time slot, RPS
2. **Template comparisons** — all the computed signals above
3. **The full `anomaly_detection.md`** — so it respects existing rules

Gemini returns:
- A ranked list of suspicious templates with confidence scores
- Reasons for each detection
- Whether each item needs acknowledgement
- Suggested updates to the rule file

The system prompt instructs Gemini to be **conservative** — false negatives are preferred over false positives.

### 4. The anomaly_detection.md Rule File

**Module:** `rules.py`

This markdown file serves as the system's **persistent, editable memory**. It is read on every analysis run and passed to Gemini as context.

#### Sections

| Section | Purpose |
|---|---|
| **Suppression Rules** | Patterns that should NOT be flagged |
| **Escalation Rules** | Patterns that should ALWAYS be flagged |
| **Thresholds** | Configurable numeric parameters |
| **Known Benign Patterns** | Operator-confirmed harmless errors |
| **Known Critical Patterns** | Must-escalate patterns |
| **Feedback Examples** | Historical feedback for LLM context |
| **LLM Instructions** | Free-form instructions for the LLM |

#### How updates work

1. **Automatic:** Gemini may suggest rule changes in its `rule_updates` field — these are applied immediately.
2. **Feedback-driven:** When a user provides terminal feedback, the system sends the pattern + feedback to Gemini and asks it to generate precise rule file updates.
3. **Manual:** You can also edit `anomaly_detection.md` directly in any text editor.

### 5. Terminal Feedback Loop

**Module:** `feedback.py`

After results are displayed, the system enters an interactive loop:

```
feedback> 1                              ← select anomaly #1
  Pattern: Service AuthToken errored …
  Your feedback: this is expected after auth-service deploys, suppress it

  Asking Gemini for rule updates…

  Proposed updates to anomaly_detection.md:
    • [append] Suppression Rules: - `Service AuthToken errored …` — expected post-deploy
    • [append] Feedback Examples: - **suppressed**: `Service AuthToken …` — "expected …" (2026-04-13)

  Apply these updates? [Y/n]: y
  ✅  anomaly_detection.md updated.
```

You can also give feedback on patterns not in the current results:

```
feedback> p NullPointerException at com.app.OrderService.process(OrderService.java:<NUM>)
  Your feedback: add this as a known critical pattern
```

Supported feedback types:
- `"this was not an important error"` → adds to Suppression / Known Benign
- `"this should have been flagged"` → adds to Escalation / Known Critical
- `"add this as a known critical pattern"` → adds to Known Critical Patterns
- `"suppress this — it fires every deploy"` → adds to Suppression Rules

---

## Input Format

```json
{
  "window": {
    "timestamp": "2026-04-13T10:25:00+05:30",
    "day_of_week": "Monday",
    "time_slot": "10:25",
    "current_rps": 1200,
    "baseline_rps": 1000,
    "notes": "Optional context about this window"
  },
  "errors": [
    {
      "normalized_template": "Service AuthToken errored for userId=<USER_ID>…",
      "current_count": 87,
      "baseline_count": 12
    }
  ]
}
```

**To use with real data:** replace the JSON with output from your log aggregation pipeline. The system only needs `day_of_week`, `time_slot`, `current_rps`, `baseline_rps`, and the `errors` array.

---

## Output Format

The system returns a JSON structure:

```json
{
  "anomalies": [
    {
      "normalized_template": "Service AuthToken errored for userId=<USER_ID>…",
      "current_count": 87,
      "baseline_count": 12,
      "spike_ratio": 7.25,
      "anomaly_reason": "7.25x spike post-deploy, not proportional to 1.2x RPS increase",
      "confidence": 0.92,
      "needs_ack": true,
      "is_low_confidence": false
    }
  ],
  "summary": "2 high-confidence anomalies detected. AuthToken errors spiked …",
  "rule_updates": []
}
```

Plus a human-readable colorized table in the terminal.

---

## End-to-End Example Flow

Here is a complete walkthrough of what happens when you run `python main.py`:

### 1. Input loaded

The system reads `sample_input.json` — a Monday 10:25 window with 8 error templates, RPS 1200 (baseline 1000), post-deployment context.

### 2. Baseline comparisons computed

```
🆕  spike=  inf x  rps_adj=  inf x  cnt=  23/0     Payment gateway returned HTTP <NUM> …
🔺  spike=  7.3x  rps_adj=  6.0x  cnt=  87/12    Service AuthToken errored …
🆕  spike=  inf x  rps_adj=  inf x  cnt=  15/0     SSL certificate verification failed …
🔺  spike=  8.0x  rps_adj=  6.7x  cnt=   8/1     Failed to deserialize message from Kafka …
🔺  spike=  2.5x  rps_adj=  2.1x  cnt=   5/2     NullPointerException …
    spike=  1.2x  rps_adj=  1.0x  cnt= 150/130   Rate limit exceeded …
    spike=  1.1x  rps_adj=  0.9x  cnt=  45/40    Connection timeout …
    spike=  1.0x  rps_adj=  0.8x  cnt=   3/3     Disk usage warning …
```

### 3. Gemini reasons over the data

The LLM receives all comparisons, the rules file, and the metadata. It determines which patterns are genuinely suspicious.

### 4. Results displayed

```
========================================================================
  🔍  ANOMALY DETECTION RESULTS
========================================================================

Summary: 4 anomalies detected. AuthToken signature errors spiked 7.25x …

  [1] Service AuthToken errored for userId=<USER_ID>, applicationId=<APP_ID>, transactionId=<TX_ID> because of invalid signature.
      Count: 87  (baseline: 12)
      Spike ratio: 7.25x
      Confidence: 0.92
      Status: ⚠️  NEEDS ACK
      Reason: 7.25x spike, not proportional to 1.2x RPS increase. Likely auth-service deploy issue.
  …
```

### 5. User provides feedback

```
feedback> 1
  Pattern: Service AuthToken errored …
  Your feedback: this is expected during auth-service deploys, suppress for 30 min post-deploy

  Proposed updates to anomaly_detection.md:
    • [append] Suppression Rules: - `Service AuthToken errored …` — expected during auth-service deploys
    • [append] Feedback Examples: …

  Apply these updates? [Y/n]: y
  ✅  anomaly_detection.md updated.
```

### 6. Next run uses updated rules

On the next `python main.py` invocation, Gemini reads the updated `anomaly_detection.md` and will suppress the AuthToken pattern based on the new rule.

---

## Project Structure

```
logAgent1/
├── main.py                 # CLI entry point — orchestrates the full pipeline
├── normalizer.py           # Deterministic regex log normalizer
├── baseline.py             # Baseline comparison (current vs historical)
├── reasoner.py             # Gemini LLM reasoning module
├── rules.py                # anomaly_detection.md reader/writer
├── feedback.py             # Terminal feedback loop + colorized output
├── config.py               # Centralized configuration
├── sample_input.json       # Example summarized log window
├── anomaly_detection.md    # Editable rule/memory file (auto-created)
├── requirements.txt        # Python dependencies
├── .env.example            # API key template
├── .gitignore
└── README.md               # This file
```

---

## Extending the System

### Replace sample data with real ingestion

1. Build a pipeline that aggregates your logs into 5-minute windows.
2. Normalize log lines using `normalizer.normalize()`.
3. Group by normalized template, count occurrences.
4. Query your baseline store for last week's same-slot counts.
5. Output the JSON format shown in [Input Format](#input-format).
6. Pass the file path to `python main.py your_window.json`.

### Add more normalization patterns

Edit `_PATTERNS` in `normalizer.py`. Patterns are applied in order — place more specific patterns first.

### Tune thresholds

Edit the **Thresholds** table in `anomaly_detection.md` directly. The values are read by Gemini on every run.

### Change the LLM model

Edit `GEMINI_MODEL` in `config.py`. The system works with any Gemini model that supports `generate_content`.

### Add Slack / PagerDuty integration

After `reasoner.analyse()` returns, check `needs_ack` items and send them to your alerting system before entering the feedback loop.
