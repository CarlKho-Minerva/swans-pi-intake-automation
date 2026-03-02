# Loom video script — final version

**Carl Vincent Kho | Swans Applied AI Hackathon**
**Target: 8–10 minutes** (hard cap 12, absolute max 15)

---

## Before you hit record

### Recording setup: split-screen
The plan is to show Clio going from empty to populated in real time. Here's how:

1. **Screen Studio** (or Loom Screen+Cam) — record the full screen
2. Left half: **Terminal** running the pipeline
3. Right half: **Clio Manage** in browser, Matters page open
4. Webcam circle in bottom-left corner

The viewer watches the terminal spit out logs while Clio populates live. That's the demo.

If you want to add polish later: Screen Studio lets you zoom into specific windows during editing. Record the full run once, then punch in on the Clio parts during post.

**Nvidia Broadcast / eye contact tool** — turn it on if you have it. It keeps your eyes pointed at camera even when you're glancing at the terminal. Makes a real difference for watchability.

### What to wear
Smart casual. Solid collared shirt, dark blue or black. No logos. Camera at eye level, face lit from the front.

### Screen prep
1. **Clio Manage** — logged in, Matters page (should be empty at start)
2. **Terminal** in `swans-automation/` directory, cleared
3. Close every other app. No notifications. No tabs.

### Loom/Screen Studio settings
- Webcam ON (circle, bottom-left)
- Screen + Cam mode
- Record 10 seconds first, play back, check audio

### Mindset
You're not demoing code to engineers. You're presenting a finished solution to a managing partner who bills $400/hour and has 30 seconds of patience. Lead with what it does. Show proof. Then explain how.

---

## Structure

| Section | Time | What happens |
|---------|------|-------------|
| 1. Hook | 0:00–0:30 | State the result |
| 2. Before/After | 0:30–1:30 | The problem vs. what you built |
| 3. Live run | 1:30–5:00 | Run the pipeline, walk through Clio |
| 4. How it works | 5:00–7:00 | Architecture, brief |
| 5. Decisions & tradeoffs | 7:00–8:30 | What you ran into, what you chose |
| 6. What this means | 8:30–9:30 | Business impact |
| 7. Close | 9:30–10:00 | Next steps |

---

## Section 1: Hook (0:00 – 0:30)

**[Show: Clio Matters page — empty, or with results already there]**

> *[Look into camera. Calm tone.]*
>
> "Hi, I'm Carl. I built a system that takes a raw police report PDF and turns it into a complete matter in Clio Manage — contact details, fourteen custom fields, a retainer agreement, a statute of limitations calendar entry, and a client email — in about sixty seconds. I ran all five sample reports. They're in Clio right now. Let me show you."

Don't rush. "Sixty seconds" is the number that matters. Let it land.

---

## Section 2: Before/After (0:30 – 1:30)

**[Webcam bigger, or still on Clio]**

> "Here's what this replaces.
>
> Right now, when a police report comes in, someone opens the PDF — often handwritten, sometimes barely legible — and types everything into Clio by hand. Client name, defendant, accident date, location, plates, injury details, the narrative. Then they calculate the statute of limitations, set a calendar reminder, fill out the retainer template, write a personalized email, and send it.
>
> That's thirty to forty-five minutes per case. And while that's happening, the prospective client might already be on the phone with another firm.
>
> My system does the same thing in sixty seconds. PDF goes in, everything lands in Clio."

Pause before that last line. You're creating contrast between the old way and yours.

---

## Section 3: Live proof in Clio (1:30 – 5:00)

This is the most important section. You're proving it works.

**Option A — Live run (preferred for split-screen recording):**
If Clio is empty at the start, run the pipeline now:
> "Let me run this live. I'll process the Reyes report — watch the terminal on the left and Clio on the right."

Run `python3.13 main.py GUILLERMO_REYES` and let it go. Talk through what's happening as the logs appear.

## What you'll see in the terminal

**~0–5 sec:** Banner prints, token loads, finds 5 PDFs, says "Primary demo: GUILLERMO_REYES..."

**~5–30 sec:** Sends the 474KB PDF to Gemini 2.5 Flash as raw bytes (no OCR). Then prints:
```
=== EXTRACTED DATA ===
Client:      REYES, GUILLERMO
Defendant:   FRANCOIS, LIONEL
Date:        2018-12-06
Location:    FLATBUSH AVENUE at PLAZA STREET EAST, QUEENS, NY
Case #:      MV-2018-078-002001
Plate (C):   XCGY85
Plate (D):   47164BB
```

**What to say:** *"The model is reading a scanned, handwritten police report — no text extraction library. It sees the page as an image and pulls out structured JSON."*

**~30–35 sec:** Checks that all 14 custom fields exist in Clio. Says `[ok]` 14 times fast. Nothing to do here — they already exist from the previous run.

**~35–40 sec:** Creates the contact. Prints: `[+] Created contact: GUILLERMO REYES (ID: ...)`

**~40–45 sec:** Creates the matter with all 14 fields set inline. Prints: `[+] Created Matter: 00006-REYES` (or whatever the next number is).

**~45–55 sec:** Gemini generates the retainer. This is the second Gemini call — takes ~8–10 seconds. Prints: `[+] Retainer generated (5348 chars)`

**~55–60 sec:** Three quick API calls in sequence:
- `[+] Retainer saved as Note on matter`
- `[+] SOL calendar entry: December 06, 2026`
- `[+] Email logged in Clio`

**Then:** Pipeline complete banner with the case summary.

**Option B — Walk through existing results:**
If you already ran the pipeline, just walk through what's in Clio.

### 3a. Contacts (30 sec)

**[Click: Contacts in Clio sidebar]**

> "Five contacts — one per report. Noel, Castillo, Reyes, Grillo, Vincent."

Click into one (Reyes). Show the name and contact details.

### 3b. The matter (1 min)

**[Click: Matters → Reyes]**

> "Here's the Reyes matter. Created automatically."
>
> *[Scroll to Custom Information]*
>
> "Fourteen custom fields, all pulled from the police report. Date of accident: December 6, 2018. Location: Flatbush Avenue and Plaza Street East, Queens. Defendant: Lionel Francois. Vehicle plate: XCGY85. And the statute of limitations date is already calculated — December 6, 2026."
>
> *[Pause on accident description]*
>
> "The full accident narrative, extracted from a handwritten police report. Not typed in by a person."

Pick 4–5 fields and point them out. The viewer can see the rest are filled in.

### 3c. The retainer agreement (30 sec)

**[Click: Notes tab on the matter]**

> "The retainer agreement, generated and attached to the matter. It's personalized — correct client name, defendant, accident details, conditional language. Reyes had no injuries reported, so it includes the property-damage paragraph instead of the bodily injury language. That logic is handled automatically."

The retainer is stored as a Note on the matter. If the viewer asks about the Documents tab — in production with a full Clio subscription, you'd use the native document upload. The trial account's S3 document flow had limitations, so I used Notes, which are visible right here on the matter.

### 3d. Calendar entry (30 sec)

**[Click: Calendar in sidebar → navigate to Dec 2026]**

> "Statute of limitations — December 6, 2026 — on the attorney's calendar. Miss this date and the case is dead. This is a malpractice safeguard."

### 3e. The email (30 sec)

**[Click: Communications tab on the matter]**

> "And the client email, logged in Clio. It references the specific accident, includes a seasonal scheduling link — in-office during warmer months, virtual the rest of the year — and tells them the retainer is ready for review."

Move through 3a–3e steadily. The cumulative effect of seeing everything populated is what works — don't stare at any one screen too long.

---

## Section 4: How it works (5:00 – 7:00)

**[VS Code with main.py open, or stay on webcam]**

> "Quick look at architecture.
>
> It's one Python script. No external orchestration, no third-party middleware.
>
> The PDF goes directly to Google's Gemini as raw bytes — the model reads the scanned pages as images, no OCR step. I use a structured JSON response schema, which is important: when you give the model a defined output format, it stays on track. Fewer hallucinations, more consistent field extraction.
>
> From there, the pipeline calls Clio's API. Contact creation, matter creation with fourteen custom fields set inline in a single call, retainer attached as a note, calendar entry on the attorney's calendar, and email logged as a communication.
>
> The retainer agreement is also generated by Gemini, using the firm's actual template. It handles conditional sections — injury vs. no-injury paragraphs — and fills in every placeholder with case-specific data."

Two minutes max for this section. You're giving confidence that the system is solid, not teaching anyone to code.

---

## Section 5: Decisions and tradeoffs (7:00 – 8:30)

**[Webcam or VS Code]**

> "A few things I want to be transparent about.
>
> On the AI model — I used Google's Gemini 2.5 Flash for this proof of concept. It handles multimodal input well, and the structured JSON output format reduces hallucination because the model is constrained to a defined response schema instead of generating free text. For production, where you're handling real client data, you'd run a local model. Something like a fine-tuned LLaMA that keeps everything on-premise. Client confidentiality comes first.
>
> On Clio's API — there are behaviors that aren't in the documentation. Custom field values go inline when you create a matter. Calendar entries need a Calendar ID, not a User ID. I found that through testing. The trial account also doesn't support the full document upload flow, so retainers are saved as notes on the matter. Same result — the content is right there.
>
> On rate limits — I tested with the free API tier and built automatic backoff and model fallback so the pipeline handles rate limits gracefully. With a production budget — paid API or local inference — you're looking at hundreds of reports per day without breaking a sweat.
>
> One assumption: I used New York's eight-year statute of limitations for all five reports since they all happened in New York. In production, that's configurable per state."

Be direct. These are engineering decisions, not apologies.

---

## Section 6: What this means (8:30 – 9:30)

**[Webcam, speaking to camera]**

> "So what does this actually do for the firm?
>
> Speed. The retainer is in the client's inbox before they have time to call someone else. In personal injury, the first firm to respond usually signs the case.
>
> Every statute of limitations deadline is on the calendar automatically. One missed deadline is a malpractice claim. This removes that risk.
>
> And the system handled five different reports — different formats, different handwriting, missing fields — without failing. It scales.
>
> The natural next step is a trigger: a police report arrives by email and the pipeline runs automatically, with a human reviewing before anything goes out."

Slow down here. This is where the business case lands.

---

## Section 7: Close (9:30 – 10:00)

**[Webcam]**

> "That's the full pipeline. PDF in — contact, matter, retainer, calendar entry, and email out. All from a single script.
>
> Thank you for reviewing this. I'd be happy to walk through any part in more detail."

Clear last sentence, look at camera, hold for two seconds, stop recording.

---

## Delivery notes

| Do | Don't |
|----|-------|
| Talk to the camera like a person | Read from a script or teleprompter |
| Pause between sections | Rush without breathing |
| Use "sixty seconds" as your anchor — repeat it | Say "um" or "so basically" |
| Let populated fields speak for themselves | Explain every line of code |
| Be specific: "fourteen custom fields" | Say "a bunch of fields" or "everything" |
| Frame tradeoffs as decisions | Apologize for limitations |
| End clean | Trail off or say "so... yeah" |

## Pacing

- Sections 1–3: Slower, deliberate. Building trust.
- Section 4: Slightly faster. Under the hood — keep it moving.
- Sections 5–6: Back to slow. These show judgment.
- Section 7: Calm. Done.

## If something breaks

- Clio loading slow? "While that loads—" and keep talking about what's coming next.
- Lose your place? Pause. Breathe. "Let me show you the next piece."
- Pipeline error during live demo? Walk through existing results. The data is already there.
- Need to restart a section? Screen Studio lets you edit after. Don't stress about one take.

## On B-roll and stock footage

Skip it. Pexels/Unsplash clips of people typing or screens glowing would make this look like a marketing video instead of a working demo. Your B-roll is the Clio dashboard itself — populated fields, calendar entries, notes. That's the proof. For transitions, a simple cut or 1-second black screen is fine.

## Recording tool recommendation

Screen Studio is ideal for this — native Mac app, lets you zoom into specific windows during post, exports clean 1080p. Record one full take, edit down after.

Loom also works. Same setup: Screen + Cam, webcam in corner. Less editing flexibility but faster to publish.
