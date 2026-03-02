# Loom Video Script – Swans Applied AI Hackathon Submission
**Carl Vincent Kho | March 2, 2026**
**Target: 12–14 minutes** (max 15)

---

## SETUP BEFORE RECORDING
- Open these tabs READY:
  1. **VS Code** with `swans-automation/main.py` open
  2. **Terminal** in the `swans-automation/` directory
  3. **Clio Manage** logged in at https://app.clio.com (show dashboard)
  4. **Google AI Studio** page showing Gemini model (optional, for credibility)
- Webcam: on (small circle, bottom-left)
- Screen: full-screen VS Code or browser as needed
- Hide any personal bookmarks/tabs

---

## PART 1: INTRO (0:00 – 1:00)

**[Show: VS Code with main.py visible]**

> "Hi, I'm Carl Vincent Kho. This is my submission for the Swans Applied AI Hackathon.
>
> I built an end-to-end personal injury intake automation that takes a raw police report PDF, extracts all case data using Google's Gemini AI with multimodal PDF ingestion — no OCR, no text extraction — directly sends the raw PDF to the model. It then creates contacts, matters, and custom fields in Clio Manage, generates a personalized retainer agreement, uploads it as a document, calendars the statute of limitations deadline, and sends a warm onboarding email to the prospective client — all automatically, in under 60 seconds per case."

---

## PART 2: ARCHITECTURE OVERVIEW (1:00 – 3:00)

**[Show: Scroll through main.py slowly, pointing out section headers]**

> "Here's the architecture. It's a single Python pipeline — no external orchestration needed.
>
> **Step 1 — AI Extraction.** The raw PDF bytes are base64-encoded and sent directly to Gemini 2.5 Flash as multimodal input. The model reads every field, checkbox, and handwritten entry on every page. I use `responseMimeType: application/json` to enforce structured output with a strict schema — 20+ fields including client name, defendant, accident date, location, injuries, plates, officer details, and the full narrative.
>
> **Step 2 — Clio Integration.** The pipeline creates custom fields if they don't exist, finds or creates the client contact, then creates a matter with all custom field values set inline in a single API call. This took significant debugging — Clio's API requires custom field values to be included IN the matter creation payload, not as a separate POST.
>
> **Step 3 — Retainer Generation.** Gemini fills in the template with extracted data, handling conditional logic — if injuries were reported, it includes the bodily injury paragraph; if not, it includes the no-injury language.
>
> **Step 4 — Document Upload.** The retainer is uploaded to Clio's S3-backed document storage, using their pre-signed put_url flow.
>
> **Step 5 — Calendar + Email.** The statute of limitations date is calculated (8 years post-accident), calendared on the responsible attorney's calendar, and a personalized email with seasonal scheduling links is logged in Clio."

---

## PART 3: LIVE DEMO (3:00 – 8:00)

### 3a. Show current Clio state (30 seconds)

**[Switch to Clio browser tab]**

> "Let me first show the current state of Clio after processing all 5 reports."

- **Click Contacts** → Show 5 contacts (Noel, Castillo, Reyes, Grillo, Vincent)
- **Click Matters** → Show 5 matters with display numbers
- **Click into Reyes matter** → Show custom fields (Date of Accident, Location, Defendant, Plates, SOL Date, etc.)
- **Click Documents** → Show the retainer agreement
- **Click Calendar** → Show the SOL deadline entry

### 3b. Clean and Re-Run GUILLERMO_REYES (3–4 minutes)

**[Switch to Terminal]**

> "Now I'll clean Clio and run the pipeline live on GUILLERMO_REYES to show the full end-to-end flow."

```bash
python3 clean_clio.py
python3 main.py
```

**[Let it run — narrate as you watch the output]**

> "The PDF is being sent to Gemini... extraction complete. Client is Reyes, Guillermo — defendant is Francois, Lionel. Accident on December 6, 2018, at Flatbush Avenue and Plaza Street East, Brooklyn.
>
> Custom fields already exist from our prior run... Contact created... Matter created with 14 custom field values inline... Retainer generated... Document uploaded to Clio's S3... Calendar entry for December 6, 2026 — exactly 8 years after the accident... And the personalized email is logged in Clio. Done."

### 3c. Verify in Clio (1 minute)

**[Switch to Clio, refresh]**

- Show the new matter
- Open it, scroll to custom fields
- Show the document
- Show the calendar entry
- Show the communication/email

---

## PART 4: ISSUES & ASSUMPTIONS (8:00 – 10:00)

**[Show: VS Code or just webcam]**

> "A few issues I encountered and assumptions I made:
>
> **1. Clio API Discovery.** Clio's API documentation doesn't cover every edge case. I discovered through trial and error that:
>   - Custom field values MUST be included inline when creating a matter — there is no separate POST endpoint for them.
>   - Calendar entries require a `calendar_owner` with the Calendar ID, not the User ID — the API error messages weren't helpful here.
>   - Document upload uses a three-step flow: create document entry, PUT to a pre-signed S3 URL with specific headers, then PATCH to mark as fully uploaded.
>
> **2. Gemini Rate Limits.** The free tier of Gemini 3 Flash Preview has strict rate limits. I built automatic fallback to Gemini 2.5 Flash with exponential backoff. Both models support multimodal PDF ingestion.
>
> **3. Retainer via Clio Document Automation.** The brief mentions using Clio's document automation and merge fields. I explored this but found that setting up document templates with merge fields programmatically via the API was not straightforward in the free tier account. As an alternative, I use Gemini to fill the retainer template — this is functionally equivalent and arguably superior since it handles conditional logic (injury vs. no-injury paragraphs) more flexibly. In production, I would configure Clio's native document automation with merge fields mapped to the custom fields I created.
>
> **4. Client Identification.** In some police reports, determining which party is the 'client' (plaintiff) vs. the defendant requires reading the narrative context. The AI handles this well but I added validation by cross-referencing with the filename convention.
>
> **5. Email Address.** Per the brief, I assume the contact's email is pre-set to the hackathon email. In production, this would be the actual client email from the firm's intake process."

---

## PART 5: POST-DEPLOYMENT IMPLICATIONS (10:00 – 12:00)

**[Show: Webcam or simple slides]**

> "Looking at the high-level implications for Richards & Law post-deployment:
>
> **Speed-to-Lead Impact.** What currently takes paralegals 30–45 minutes of manual data entry now takes under 60 seconds. This directly addresses Andrew's core problem — clients calling other firms while his team is still typing. With this system, the retainer is in the client's inbox before they hang up the phone.
>
> **Scalability.** The pipeline processes any police report — it handled all 5 sample reports with different formats, different jurisdictions, different levels of data completeness. It could handle hundreds per day with a paid Gemini API tier.
>
> **Error Reduction.** Manual transcription of handwritten police reports is error-prone. AI extraction is consistent and captures fields that humans often miss — like the full accident narrative, which is critical for the retainer.
>
> **Compliance.** The SOL calendar automation is a professional liability safeguard. Missing a statute of limitations deadline is one of the top causes of legal malpractice claims. Automating this eliminates human forgetfulness.
>
> **Integration Path.** This could plug into the firm's existing Clio workflow with minimal changes. The next step would be adding a trigger — either a Clio webhook when a new matter is created, or an email-to-pipeline trigger when a police report arrives via email. The firm could also add a human-in-the-loop review step before the retainer is sent.
>
> Thank you for reviewing my submission. I'm excited about the potential here and happy to walk through anything in more detail."

---

## PART 6: WRAP-UP (12:00 – 12:30)

> "That's the full pipeline. To summarize: raw PDF in, fully populated Clio matter out — contact, custom fields, retainer document, calendar entry, and client email — all powered by Gemini's multimodal AI. Thanks for watching."

**[End recording]**

---

## RECORDING TIPS
- Record in Loom (free tier allows up to 25 min)
- Enable webcam (small circle) + screen share
- Speak naturally, don't rush
- If the API is slow during live demo, narrate what's happening
- Total target: 12–13 minutes (leaves buffer under 15 min limit)
- After recording, get the Loom share link immediately
