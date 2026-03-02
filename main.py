#!/usr/bin/env python3
"""
Swans Applied AI Hackathon - PI Intake Automation Pipeline
Richards & Law - Police Report -> Clio -> Retainer -> Client Email
Author: Carl Vincent Kho | March 2, 2026

Pipeline:
 1. Ingest Police Report PDF via Gemini 3 Flash Preview (multimodal)
 2. Extract all structured case fields with AI
 3. Create/update Custom Fields in Clio Manage
 4. Find or create Contact (Potential New Client) in Clio
 5. Create/update Matter in Clio with extracted data
 6. Set custom field values on the Matter
 7. Generate retainer agreement via Gemini + upload to Clio
 8. Create Calendar Entry (Statute of Limitations - 8 years post-accident)
 9. Send personalized onboarding email to the potential new client
"""

import os
import re
import sys
import json
import base64
import glob
import datetime
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

# Load environment
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(SCRIPT_DIR, ".env"))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_FALLBACK_MODEL = "gemini-3-flash-preview"

POLICE_REPORTS_DIR = os.path.join(SCRIPT_DIR, "..", "Police Reports")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "output")
RETAINER_TEMPLATE_PATH = os.path.join(
    SCRIPT_DIR, "..", "Retainer Agreement - Richards & Law [Hackathon].md"
)

# Clio configuration
CLIO_TOKENS_PATH = os.path.join(SCRIPT_DIR, ".clio_tokens.json")
CLIO_API_BASE = "https://app.clio.com/api/v4"

# Per the challenge brief
CLIENT_EMAIL = "talent.legal-engineer.hackathon.automation-email@swans.co"
ATTORNEY_NAME = "Andrew Richards"
LAW_FIRM_NAME = "Richards & Law"

# Scheduling links (seasonal)
SCHEDULING_LINK_IN_OFFICE = "https://calendly.com/swans-santiago-p/summer-spring?month=2026-03"
SCHEDULING_LINK_VIRTUAL = "https://calendly.com/swans-santiago-p/winter-autumn?month=2026-03"

# Statute of limitations: 8 years per client instructions
SOL_YEARS = 8


def banner(text, char="="):
    width = 70
    print(f"\n{'=' * width}")
    print(f"  {text}")
    print(f"{'=' * width}")


def section(text):
    print(f"\n--- {text} ---")


# ====================================================
# 1. GEMINI MULTIMODAL PDF EXTRACTION
# ====================================================

EXTRACTION_PROMPT = """You are a legal data extraction specialist working for a personal injury law firm.

I am giving you a Police Accident Report PDF. Read every field, every box, every handwritten or printed entry on every page.

Extract ALL of the following fields. If a field is not found, use null.

REQUIRED JSON SCHEMA (return ONLY valid JSON, no markdown fences, no explanation):
{
  "client_name": "Full name of the victim/plaintiff/client (the injured party, NOT at-fault driver). In lawsuit format PLAINTIFF_v_DEFENDANT, the plaintiff is the client.",
  "client_first_name": "First name only",
  "client_last_name": "Last name only",
  "client_gender": "male or female",
  "client_address": "Full address of the client",
  "client_dob": "YYYY-MM-DD",
  "defendant_name": "Full name of the at-fault driver / other party (defendant)",
  "defendant_first_name": "First name only",
  "defendant_last_name": "Last name only",
  "defendant_address": "Full address of the defendant",
  "date_of_accident": "YYYY-MM-DD format",
  "time_of_accident": "HH:MM (24h format)",
  "day_of_week": "Day of the week",
  "accident_location": "Full location/address/intersection where the accident occurred, City, State",
  "city": "City where accident occurred",
  "state": "Full state name",
  "state_code": "Two-letter US state code",
  "client_vehicle_plate": "License plate of the client's vehicle",
  "client_vehicle_description": "Year, Make, Model of client's vehicle",
  "defendant_vehicle_plate": "License plate of the defendant's vehicle",
  "defendant_vehicle_description": "Year, Make, Model of defendant's vehicle",
  "num_injured": 0,
  "num_killed": 0,
  "injuries_described": "Description of injuries if mentioned anywhere",
  "accident_description": "The FULL narrative description of how the accident occurred from the officer notes or narrative section. Include everything.",
  "case_number": "Police report / accident number / case number",
  "precinct": "Precinct number if visible",
  "officer_name": "Name of the reporting/investigating officer",
  "officer_badge": "Badge number of the officer",
  "insurance_company_client": "Insurance company for the client vehicle",
  "insurance_company_defendant": "Insurance company for the defendant vehicle",
  "client_vehicle_owner": "Registered owner of the client vehicle if different from driver",
  "defendant_vehicle_owner": "Registered owner of the defendant vehicle if different from driver"
}

IMPORTANT:
- The CLIENT is the person who was injured or NOT at fault.
- Read the accident narrative carefully. It is usually in a text box at the bottom or on page 2.
- The accident number is often in format MV-YYYY-PPP-NNNNNN.
- Look at ALL pages of the PDF.
- Return ONLY the JSON object."""


def repair_json(raw_text):
    """Attempt to repair common JSON issues from LLM output."""
    # Strip markdown fencing
    raw_text = re.sub(r"^```json?\s*", "", raw_text.strip())
    raw_text = re.sub(r"\s*```$", "", raw_text.strip())

    # Try direct parse first
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        pass

    # Fix unescaped newlines inside strings
    # Replace literal newlines inside strings with \n
    fixed = re.sub(r'(?<=": ")(.*?)(?="[,\s}])', lambda m: m.group(0).replace('\n', '\\n'), raw_text, flags=re.DOTALL)
    try:
        return json.loads(fixed)
    except json.JSONDecodeError:
        pass

    # Try to extract just the JSON object
    match = re.search(r'\{[\s\S]*\}', raw_text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    # Last resort: fix truncated JSON by progressively removing from the end
    attempt_text = raw_text.rstrip()
    # Try to find the last successfully parseable portion
    for i in range(len(attempt_text), 0, -1):
        chunk = attempt_text[:i].rstrip()
        if chunk.endswith('}'):
            try:
                return json.loads(chunk)
            except json.JSONDecodeError:
                continue
        elif chunk.endswith('"'):
            # Try closing the object
            try:
                return json.loads(chunk + '\n}')
            except json.JSONDecodeError:
                continue

    raise json.JSONDecodeError(f"Could not parse JSON from Gemini output", raw_text[:200], 0)


def gemini_request(url, payload, timeout=120, max_retries=3):
    """Make a Gemini API request with exponential backoff for rate limits.
    Falls back to alternate model if primary is exhausted."""
    for attempt in range(max_retries + 1):
        resp = requests.post(url, json=payload, timeout=timeout)
        if resp.status_code == 429:
            # Try fallback model
            if GEMINI_MODEL in url and GEMINI_FALLBACK_MODEL:
                fallback_url = url.replace(GEMINI_MODEL, GEMINI_FALLBACK_MODEL)
                print(f"  [!] Rate limited on {GEMINI_MODEL}, trying {GEMINI_FALLBACK_MODEL}...")
                resp2 = requests.post(fallback_url, json=payload, timeout=timeout)
                if resp2.status_code == 200:
                    return resp2
            wait = min(2 ** attempt * 10, 120)
            print(f"  [!] Rate limited (429), waiting {wait}s...")
            time.sleep(wait)
            continue
        resp.raise_for_status()
        return resp
    resp.raise_for_status()


def extract_from_pdf_with_gemini(pdf_path, max_retries=2):
    """Send raw PDF to Gemini 3 Flash Preview and extract structured data."""
    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()
    pdf_b64 = base64.b64encode(pdf_bytes).decode()

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"

    for attempt in range(max_retries + 1):
        payload = {
            "contents": [{
                "parts": [
                    {"inline_data": {"mime_type": "application/pdf", "data": pdf_b64}},
                    {"text": EXTRACTION_PROMPT + ("\n\nIMPORTANT: Keep all string values on ONE LINE. Escape newlines as \\n. Keep accident_description SHORT (under 200 chars)." if attempt > 0 else "")},
                ]
            }],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 8192,
                "responseMimeType": "application/json",
            },
        }

        resp = gemini_request(url, payload, timeout=120)
        raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]

        try:
            return repair_json(raw_text)
        except json.JSONDecodeError as e:
            if attempt < max_retries:
                print(f"  [!] JSON parse failed (attempt {attempt+1}), retrying...")
                time.sleep(2)
            else:
                print(f"  [!] Raw Gemini output (first 500 chars): {raw_text[:500]}")
                raise


# ====================================================
# 2. CLIO API HELPERS
# ====================================================

CLIO_CLIENT_ID = os.getenv("CLIO_CLIENT_ID") or "J8J2enqA8j1SsnjZINjEosUMV6RDCU1Z8hiYbzOg"
CLIO_CLIENT_SECRET = os.getenv("CLIO_CLIENT_SECRET") or "XbG6bnsce63GhSeoD4ylnn2s2e1sRsqUhYEpkDtS"


def load_clio_token():
    """Load Clio token, auto-refreshing if expired."""
    if not os.path.exists(CLIO_TOKENS_PATH):
        return None
    with open(CLIO_TOKENS_PATH, "r") as f:
        tokens = json.load(f)
    access_token = tokens.get("access_token")

    # Verify token is valid
    try:
        r = requests.get(f"{CLIO_API_BASE}/users/who_am_i.json",
                        headers={"Authorization": f"Bearer {access_token}"},
                        timeout=10)
        if r.status_code == 200:
            return access_token
    except Exception:
        pass

    # Token expired - try refresh
    refresh_token = tokens.get("refresh_token")
    if not refresh_token:
        print("  [!] Token expired and no refresh token available")
        return access_token  # Return anyway, let it fail downstream

    print("  [~] Token expired, refreshing...")
    try:
        r = requests.post("https://app.clio.com/oauth/token", data={
            "client_id": CLIO_CLIENT_ID,
            "client_secret": CLIO_CLIENT_SECRET,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }, timeout=15)
        if r.status_code == 200:
            new_tokens = r.json()
            with open(CLIO_TOKENS_PATH, "w") as f:
                json.dump(new_tokens, f)
            print("  [+] Token refreshed successfully")
            return new_tokens.get("access_token")
    except Exception as e:
        print(f"  [!] Token refresh failed: {e}")

    return access_token


def clio_headers(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def clio_get(token, endpoint, params=None):
    resp = requests.get(f"{CLIO_API_BASE}/{endpoint}", headers=clio_headers(token), params=params or {}, timeout=30)
    resp.raise_for_status()
    return resp.json()


def clio_post(token, endpoint, data):
    resp = requests.post(f"{CLIO_API_BASE}/{endpoint}", headers=clio_headers(token), json=data, timeout=30)
    if resp.status_code not in (200, 201):
        print(f"    ! POST {endpoint} failed ({resp.status_code}): {resp.text[:300]}")
    resp.raise_for_status()
    return resp.json()


def clio_patch(token, endpoint, data, etag=None):
    headers = clio_headers(token)
    if etag:
        headers["If-Match"] = etag
    resp = requests.patch(f"{CLIO_API_BASE}/{endpoint}", headers=headers, json=data, timeout=30)
    if resp.status_code not in (200, 201):
        print(f"    ! PATCH {endpoint} failed ({resp.status_code}): {resp.text[:300]}")
    resp.raise_for_status()
    return resp.json()


# ====================================================
# 3. CLIO: CREATE CUSTOM FIELDS
# ====================================================

CUSTOM_FIELDS_SPEC = [
    ("Date of Accident", "date", "Matter"),
    ("Accident Location", "text_line", "Matter"),
    ("Accident Description", "text_area", "Matter"),
    ("Defendant Name", "text_line", "Matter"),
    ("Client Vehicle Plate", "text_line", "Matter"),
    ("Defendant Vehicle Plate", "text_line", "Matter"),
    ("Number Injured", "numeric", "Matter"),
    ("Number Killed", "numeric", "Matter"),
    ("Injuries Description", "text_area", "Matter"),
    ("Statute of Limitations Date", "date", "Matter"),
    ("Client Gender", "text_line", "Matter"),
    ("Police Report Number", "text_line", "Matter"),
    ("Client Vehicle Description", "text_line", "Matter"),
    ("Defendant Vehicle Description", "text_line", "Matter"),
]


def ensure_custom_fields(token):
    """Create custom fields in Clio if they don't exist. Returns name->id mapping."""
    section("Ensuring Custom Fields in Clio")

    existing = clio_get(token, "custom_fields.json", {"fields": "id,name,field_type,parent_type", "limit": 100})
    existing_map = {cf["name"]: cf["id"] for cf in existing.get("data", [])}

    field_map = {}
    for name, field_type, parent_type in CUSTOM_FIELDS_SPEC:
        if name in existing_map:
            print(f"  [ok] '{name}' exists (ID: {existing_map[name]})")
            field_map[name] = existing_map[name]
        else:
            try:
                result = clio_post(token, "custom_fields.json", {
                    "data": {"name": name, "field_type": field_type, "parent_type": parent_type}
                })
                cf_id = result["data"]["id"]
                print(f"  [+] Created '{name}' (ID: {cf_id})")
                field_map[name] = cf_id
            except Exception as e:
                print(f"  [!] Failed to create '{name}': {e}")

    return field_map


# ====================================================
# 4. CLIO: CONTACT + MATTER SETUP
# ====================================================

def find_or_create_contact(token, data):
    """Find existing contact by name or create new one."""
    section("Setting up Contact in Clio")

    first_name = data.get("client_first_name") or (data.get("client_name", "Unknown").split()[0])
    last_name = data.get("client_last_name") or (" ".join(data.get("client_name", "Client").split()[1:]) or "Client")

    # Search for existing contact by name (not email, since all cases share the hackathon email)
    try:
        results = clio_get(token, "contacts.json", {
            "query": f"{first_name} {last_name}",
            "fields": "id,name,first_name,last_name,email_addresses{address}",
            "limit": 10,
        })
        for contact in results.get("data", []):
            if (contact.get("first_name", "").upper() == first_name.upper() and
                    contact.get("last_name", "").upper() == last_name.upper()):
                print(f"  [ok] Found existing contact: {contact['name']} (ID: {contact['id']})")
                return contact
    except Exception:
        pass

    # Create new contact
    payload = {
        "data": {
            "first_name": first_name,
            "last_name": last_name,
            "type": "Person",
            "email_addresses": [
                {"name": "Work", "address": CLIENT_EMAIL, "default_email": True}
            ],
        }
    }
    result = clio_post(token, "contacts.json", payload)
    contact = result["data"]
    print(f"  [+] Created contact: {contact.get('name')} (ID: {contact.get('id')})")
    return contact


def get_attorney_user(token):
    """Get the first user (attorney) in the Clio account."""
    users = clio_get(token, "users.json", {"fields": "id,name,email", "limit": 1})
    if users.get("data"):
        user = users["data"][0]
        print(f"  Attorney/User: {user['name']} (ID: {user['id']})")
        return user
    return None


def create_matter(token, data, contact_id, attorney_id=None, field_map=None):
    """Create a Matter in Clio with inline custom field values."""
    section("Creating Matter in Clio")

    client_name = data.get("client_name", "Unknown")
    defendant_name = data.get("defendant_name", "Unknown")

    description = (
        f"Personal Injury - Motor Vehicle Accident\n"
        f"{client_name} v. {defendant_name}\n"
        f"Date of Accident: {data.get('date_of_accident', 'N/A')}\n"
        f"Location: {data.get('accident_location', 'N/A')}"
    )

    payload = {
        "data": {
            "description": description,
            "status": "open",
            "client": {"id": contact_id},
        }
    }
    if attorney_id:
        payload["data"]["responsible_attorney"] = {"id": attorney_id}

    # Include custom field values INLINE on matter creation (Clio API requirement)
    if field_map:
        sol_date = None
        if data.get("date_of_accident"):
            try:
                accident_dt = datetime.datetime.strptime(data["date_of_accident"], "%Y-%m-%d")
                sol_dt = accident_dt.replace(year=accident_dt.year + SOL_YEARS)
                sol_date = sol_dt.strftime("%Y-%m-%d")
            except Exception:
                pass

        value_map = {
            "Date of Accident": data.get("date_of_accident"),
            "Accident Location": data.get("accident_location"),
            "Accident Description": (data.get("accident_description") or "")[:255],
            "Defendant Name": data.get("defendant_name"),
            "Client Vehicle Plate": data.get("client_vehicle_plate"),
            "Defendant Vehicle Plate": data.get("defendant_vehicle_plate"),
            "Number Injured": data.get("num_injured"),
            "Number Killed": data.get("num_killed"),
            "Injuries Description": (data.get("injuries_described") or "")[:255],
            "Statute of Limitations Date": sol_date,
            "Client Gender": data.get("client_gender"),
            "Police Report Number": data.get("case_number"),
            "Client Vehicle Description": data.get("client_vehicle_description"),
            "Defendant Vehicle Description": data.get("defendant_vehicle_description"),
        }

        cfv_list = []
        for field_name, value in value_map.items():
            if field_name in field_map and value is not None:
                cfv_list.append({
                    "custom_field": {"id": field_map[field_name]},
                    "value": str(value) if not isinstance(value, (int, float)) else value,
                })
        if cfv_list:
            payload["data"]["custom_field_values"] = cfv_list

    result = clio_post(token, "matters.json", payload)
    matter = result["data"]
    print(f"  [+] Created Matter: {matter.get('display_number')} (ID: {matter.get('id')})")

    # Print custom field summary
    if field_map:
        set_count = len([v for v in value_map.values() if v is not None]) if 'value_map' in dir() else 0
        print(f"  [+] Set {len(cfv_list)} custom field values inline")

    return matter


# ====================================================
# 5. SET CUSTOM FIELD VALUES ON MATTER
# ====================================================

def set_custom_field_values(token, matter_id, data, field_map):
    """Set custom field values on the matter."""
    section("Setting Custom Field Values on Matter")

    sol_date = None
    if data.get("date_of_accident"):
        try:
            accident_dt = datetime.datetime.strptime(data["date_of_accident"], "%Y-%m-%d")
            sol_dt = accident_dt.replace(year=accident_dt.year + SOL_YEARS)
            sol_date = sol_dt.strftime("%Y-%m-%d")
        except Exception:
            pass

    value_map = {
        "Date of Accident": data.get("date_of_accident"),
        "Accident Location": data.get("accident_location"),
        "Accident Description": data.get("accident_description"),
        "Defendant Name": data.get("defendant_name"),
        "Client Vehicle Plate": data.get("client_vehicle_plate"),
        "Defendant Vehicle Plate": data.get("defendant_vehicle_plate"),
        "Number Injured": data.get("num_injured"),
        "Number Killed": data.get("num_killed"),
        "Injuries Description": data.get("injuries_described"),
        "Statute of Limitations Date": sol_date,
        "Client Gender": data.get("client_gender"),
        "Police Report Number": data.get("case_number"),
        "Client Vehicle Description": data.get("client_vehicle_description"),
        "Defendant Vehicle Description": data.get("defendant_vehicle_description"),
    }

    for field_name, value in value_map.items():
        if field_name not in field_map or value is None:
            if value is None and field_name in field_map:
                print(f"  [skip] '{field_name}' (no data)")
            continue

        field_id = field_map[field_name]
        try:
            payload = {
                "data": {
                    "custom_field": {"id": field_id},
                    "field_type": "Matter",
                    "field_owner": {"id": matter_id},
                    "value": str(value) if not isinstance(value, (int, float)) else value,
                }
            }
            clio_post(token, "custom_field_values.json", payload)
            display_val = str(value)[:60] + ("..." if len(str(value)) > 60 else "")
            print(f"  [+] '{field_name}' = {display_val}")
        except Exception as e:
            print(f"  [!] Failed '{field_name}': {e}")


# ====================================================
# 6. RETAINER AGREEMENT GENERATION
# ====================================================

def generate_retainer_with_gemini(data):
    """Use Gemini to generate a perfectly filled retainer agreement."""
    section("Generating Retainer Agreement with Gemini")

    with open(RETAINER_TEMPLATE_PATH, "r") as f:
        template = f.read()

    sol_date = "TO BE DETERMINED"
    if data.get("date_of_accident"):
        try:
            accident_dt = datetime.datetime.strptime(data["date_of_accident"], "%Y-%m-%d")
            sol_dt = accident_dt.replace(year=accident_dt.year + SOL_YEARS)
            sol_date = sol_dt.strftime("%B %d, %Y")
        except Exception:
            pass

    gender = (data.get("client_gender") or "").lower()
    pronoun_his_her = "her" if gender == "female" else "his"
    pronoun_he_she = "she" if gender == "female" else "he"
    num_injured = data.get("num_injured") or 0

    prompt = f"""You are a legal document specialist. Fill in the retainer agreement template with the case data.

RULES:
1. Replace ALL placeholders like [Client Name], [Date of Accident], etc. with actual values.
2. Replace [his/her] with "{pronoun_his_her}" and [he/she] with "{pronoun_he_she}" throughout.
3. [Law Firm Name] = "{LAW_FIRM_NAME}"
4. [Defendant Name] = defendant's name from the data.
5. [Accident Location] = accident location from the data.
6. [Registration Plate Number of the Client's Car] = client's plate number.
7. [Statute of Limitations Date] = "{sol_date}"
8. [Name of Client] = client's full name.
9. [Name of Attorney] = "{ATTORNEY_NAME}"
10. CONDITIONAL: Number injured = {num_injured}
    - If > 0: KEEP bodily injury paragraph, REMOVE "no reported injured" paragraph.
    - If = 0: KEEP "no reported injured" paragraph, REMOVE bodily injury paragraph.
    - Remove the {{Include this Paragraph...}} markers entirely.
11. Return the COMPLETE filled document with no commentary.

CASE DATA:
{json.dumps(data, indent=2)}

TEMPLATE:
{template}"""

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 8000},
    }

    resp = gemini_request(url, payload, timeout=120)
    text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    print(f"  [+] Retainer generated ({len(text)} chars)")
    return text


# ====================================================
# 7. CLIO RETAINER ATTACHMENT (Note + Matter Description)
# ====================================================

def attach_retainer_to_matter(token, matter_id, document_name, content):
    """Attach retainer agreement to Clio matter as a Note + description update.

    Note: Clio's document upload (S3 flow) has limitations on trial accounts.
    We use the Notes API which is visible in the matter's Notes tab, plus
    embed the retainer in the matter description for immediate visibility.
    In production with a full Clio subscription, the S3 document upload
    would be used for actual file attachments.
    """
    section("Attaching Retainer to Clio Matter")

    note_result = None
    try:
        # Method 1: Create a Note on the matter (visible in Notes tab)
        resp = requests.post(
            f"{CLIO_API_BASE}/notes.json",
            headers=clio_headers(token),
            json={
                "data": {
                    "detail": content,
                    "subject": document_name,
                    "type": "Matter",
                    "matter": {"id": matter_id},
                }
            },
            timeout=30,
        )
        if resp.status_code in (200, 201):
            note_id = resp.json().get("data", {}).get("id")
            print(f"  [+] Retainer saved as Note on matter (ID: {note_id})")
            note_result = resp.json().get("data", {})
        else:
            print(f"  [!] Note creation failed ({resp.status_code}): {resp.text[:200]}")
    except Exception as e:
        print(f"  [!] Note creation error: {e}")

    try:
        # Method 2: Also update matter description with retainer note
        # Get current description + etag first
        matter_resp = requests.get(
            f"{CLIO_API_BASE}/matters/{matter_id}.json",
            headers=clio_headers(token),
            params={"fields": "id,description,etag"},
            timeout=15,
        )
        if matter_resp.status_code == 200:
            current_desc = matter_resp.json().get("data", {}).get("description", "")
            etag = matter_resp.json().get("data", {}).get("etag", "")
            # Keep description concise to stay within Clio field limits
            updated_desc = f"{current_desc}\n\n[Retainer agreement attached — see Notes tab]"
            patch_headers = clio_headers(token)
            if etag:
                patch_headers["If-Match"] = etag
            resp2 = requests.patch(
                f"{CLIO_API_BASE}/matters/{matter_id}.json",
                headers=patch_headers,
                json={"data": {"description": updated_desc}},
                timeout=15,
            )
            if resp2.status_code == 200:
                print(f"  [+] Description updated with retainer reference")
            else:
                print(f"  [~] Description update: {resp2.status_code}")
    except Exception as e:
        print(f"  [~] Description update skipped: {e}")

    return note_result


# ====================================================
# 8. CLIO CALENDAR ENTRY (SOL DATE)
# ====================================================

def get_user_calendar_id(token):
    """Get the user's calendar ID from Clio (different from user ID)."""
    try:
        cals = clio_get(token, "calendars.json", {"fields": "id,name,type"})
        for cal in cals.get("data", []):
            if cal.get("type") == "UserCalendar":
                return cal["id"]
    except Exception:
        pass
    return None


def create_sol_calendar_entry(token, matter_id, data, attorney_id=None):
    """Create a calendar entry for the SOL deadline."""
    section("Creating SOL Calendar Entry")

    if not data.get("date_of_accident"):
        print("  [!] No accident date - cannot calculate SOL")
        return None

    try:
        accident_dt = datetime.datetime.strptime(data["date_of_accident"], "%Y-%m-%d")
        sol_dt = accident_dt.replace(year=accident_dt.year + SOL_YEARS)
        sol_date_str = sol_dt.strftime("%Y-%m-%dT09:00:00-05:00")
        sol_end_str = sol_dt.strftime("%Y-%m-%dT10:00:00-05:00")

        client_name = data.get("client_name", "Unknown")
        defendant_name = data.get("defendant_name", "Unknown")

        # Get user's CALENDAR ID (not user ID - Clio requires calendar_owner)
        calendar_id = get_user_calendar_id(token)
        if not calendar_id:
            print("  [!] Could not find user calendar")
            return None

        payload = {
            "data": {
                "summary": f"STATUTE OF LIMITATIONS - {client_name} v. {defendant_name}",
                "description": (
                    f"CRITICAL DEADLINE: Statute of Limitations expires\n"
                    f"Case: {client_name} v. {defendant_name}\n"
                    f"Accident Date: {data.get('date_of_accident')}\n"
                    f"SOL Period: {SOL_YEARS} years\n"
                    f"Police Report: {data.get('case_number', 'N/A')}\n\n"
                    f"Case is permanently barred if not filed by this date."
                ),
                "start_at": sol_date_str,
                "end_at": sol_end_str,
                "all_day": True,
                "calendar_owner": {"id": calendar_id, "type": "UserCalendar"},
                "matter": {"id": matter_id},
            }
        }

        if attorney_id:
            payload["data"]["attendees"] = [{"id": attorney_id, "type": "User"}]

        result = clio_post(token, "calendar_entries.json", payload)
        entry = result.get("data", {})
        print(f"  [+] SOL calendar entry: {sol_dt.strftime('%B %d, %Y')} (ID: {entry.get('id')})")
        return entry
    except Exception as e:
        print(f"  [!] Calendar entry failed: {e}")
        return None


# ====================================================
# 9. CLIENT EMAIL GENERATION
# ====================================================

def get_seasonal_scheduling_link():
    """Return (link, type) based on current month."""
    month = datetime.datetime.now().month
    if 3 <= month <= 8:
        return SCHEDULING_LINK_IN_OFFICE, "in-office"
    else:
        return SCHEDULING_LINK_VIRTUAL, "virtual"


def generate_client_email(data):
    """Generate personalized onboarding email for the potential new client."""
    client_first = data.get("client_first_name") or (data.get("client_name", "").split()[0] if data.get("client_name") else "there")
    accident_date = data.get("date_of_accident", "your recent accident")
    accident_desc = data.get("accident_description", "your recent motor vehicle accident")
    accident_location = data.get("accident_location", "")

    try:
        dt = datetime.datetime.strptime(accident_date, "%Y-%m-%d")
        formatted_date = dt.strftime("%B %d, %Y")
    except (ValueError, TypeError):
        formatted_date = accident_date

    scheduling_link, link_type = get_seasonal_scheduling_link()

    gender = (data.get("client_gender") or "").lower()
    salutation = "Ms." if gender == "female" else "Mr."
    last_name = data.get("client_last_name") or ""

    email = f"""Subject: Richards & Law - Your Retainer Agreement for Review

Dear {salutation} {last_name if last_name else client_first},

Thank you for reaching out to Richards & Law. We understand that the accident on {formatted_date}{f' near {accident_location}' if accident_location else ''} was a difficult experience, and we want you to know that we are here to support you every step of the way.

Based on the police report we reviewed regarding the incident - {accident_desc[:300] if accident_desc else 'your motor vehicle accident'} - we believe we can provide strong legal representation for your case.

Attached to this email, you will find a copy of our Retainer Agreement for your review. This agreement outlines the terms of our representation, including our contingency fee structure, meaning there are no upfront costs to you - we only get paid if we recover compensation on your behalf.

Please take your time reviewing the document. When you are ready, we would love to meet with you to discuss the next steps and answer any questions.

You can schedule a consultation at your convenience using the link below:
Book your {link_type} consultation: {scheduling_link}

If you have any immediate questions, please do not hesitate to call or reply to this email. We look forward to working with you.

Warm regards,

Andrew Richards, Esq.
Managing Partner
Richards & Law
"""
    return email


# ====================================================
# 10. LOG EMAIL IN CLIO
# ====================================================

def log_email_in_clio(token, matter_id, contact_id, data, email_body):
    """Log the email as a communication in Clio."""
    section("Logging Email in Clio")

    try:
        payload = {
            "data": {
                "subject": "Richards & Law - Your Retainer Agreement for Review",
                "body": email_body,
                "type": "EmailCommunication",
                "matter": {"id": matter_id},
                "receivers": [{"id": contact_id, "type": "Contact"}],
            }
        }
        result = clio_post(token, "communications.json", payload)
        comm = result.get("data", {})
        print(f"  [+] Email logged in Clio (ID: {comm.get('id')})")
        return comm
    except Exception as e:
        print(f"  [!] Email logging failed: {e}")
        print(f"  -> Email saved to output folder")
        return None


# ====================================================
# MAIN PIPELINE
# ====================================================

def process_report(pdf_path, clio_token):
    """Full pipeline for one police report."""
    filename = os.path.basename(pdf_path)
    banner(f"PROCESSING: {filename}")

    # Step 1: AI Extraction
    section("[1/7] Extracting data from PDF with Gemini")
    print(f"  Sending raw PDF to {GEMINI_MODEL} (multimodal - no text extraction needed)...")
    print(f"  PDF: {filename} ({os.path.getsize(pdf_path) / 1024:.1f} KB)")

    extracted = extract_from_pdf_with_gemini(pdf_path)

    print(f"\n  === EXTRACTED DATA ===")
    print(f"  Client:      {extracted.get('client_name', 'N/A')}")
    print(f"  Defendant:   {extracted.get('defendant_name', 'N/A')}")
    print(f"  Date:        {extracted.get('date_of_accident', 'N/A')}")
    print(f"  Location:    {extracted.get('accident_location', 'N/A')}")
    print(f"  State:       {extracted.get('state_code', 'N/A')}")
    print(f"  Injured:     {extracted.get('num_injured', 'N/A')}")
    print(f"  Case #:      {extracted.get('case_number', 'N/A')}")
    print(f"  Plate (C):   {extracted.get('client_vehicle_plate', 'N/A')}")
    print(f"  Plate (D):   {extracted.get('defendant_vehicle_plate', 'N/A')}")
    desc = extracted.get('accident_description', 'N/A') or 'N/A'
    print(f"  Description: {desc[:80]}...")
    print(f"  ==================")

    # Step 2: Custom Fields
    field_map = ensure_custom_fields(clio_token)

    # Step 3: Contact
    contact = find_or_create_contact(clio_token, extracted)
    contact_id = contact.get("id")

    # Step 4: Attorney + Matter (with inline custom field values)
    attorney = get_attorney_user(clio_token)
    attorney_id = attorney.get("id") if attorney else None
    matter = create_matter(clio_token, extracted, contact_id, attorney_id, field_map)
    matter_id = matter.get("id")

    # Step 6: Retainer Agreement
    retainer_text = generate_retainer_with_gemini(extracted)

    # Save locally
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    safe_name = re.sub(r"[^\w\-]", "_", filename.replace(".pdf", ""))

    json_path = os.path.join(OUTPUT_DIR, f"{safe_name}_extracted.json")
    with open(json_path, "w") as f:
        json.dump(extracted, f, indent=2)
    print(f"  Saved: output/{os.path.basename(json_path)}")

    retainer_path = os.path.join(OUTPUT_DIR, f"{safe_name}_retainer_agreement.md")
    with open(retainer_path, "w") as f:
        f.write(retainer_text)
    print(f"  Saved: output/{os.path.basename(retainer_path)}")

    # Attach retainer to Clio matter (Note + description)
    retainer_doc_name = f"Retainer Agreement - {extracted.get('client_name', 'Client')}"
    attach_retainer_to_matter(clio_token, matter_id, retainer_doc_name, retainer_text)

    # Step 7: Calendar + Email
    create_sol_calendar_entry(clio_token, matter_id, extracted, attorney_id)

    email_body = generate_client_email(extracted)
    email_path = os.path.join(OUTPUT_DIR, f"{safe_name}_client_email.txt")
    with open(email_path, "w") as f:
        f.write(email_body)
    print(f"  Saved: output/{os.path.basename(email_path)}")

    log_email_in_clio(clio_token, matter_id, contact_id, extracted, email_body)

    return {
        "file": filename,
        "status": "success",
        "extracted": extracted,
        "matter_id": matter_id,
        "contact_id": contact_id,
        "retainer_path": retainer_path,
        "email_path": email_path,
    }


def main():
    print("""
========================================================================
  SWANS APPLIED AI HACKATHON - PI INTAKE AUTOMATION PIPELINE
  Richards & Law | Legal Engineer: Carl Vincent Kho
  Police Report PDF -> AI Extraction -> Clio -> Retainer -> Email
  Powered by Gemini 3 Flash Preview (Multimodal)
========================================================================
    """)

    if not GEMINI_API_KEY:
        print("FATAL: No Gemini API key. Set GEMINI_API_KEY in .env")
        sys.exit(1)
    print(f"[ok] Gemini API Key loaded ({GEMINI_API_KEY[:10]}...)")
    print(f"[ok] Model: {GEMINI_MODEL}")

    clio_token = load_clio_token()
    if not clio_token:
        print("FATAL: No Clio token. Run clio_auth_server.py first.")
        sys.exit(1)
    print(f"[ok] Clio access token loaded")

    # Find PDFs
    pdf_pattern = os.path.join(POLICE_REPORTS_DIR, "*.pdf")
    pdfs = sorted(glob.glob(pdf_pattern))
    if not pdfs:
        print(f"FATAL: No PDFs found in: {POLICE_REPORTS_DIR}")
        sys.exit(1)

    print(f"\nFound {len(pdfs)} police report(s):")
    for p in pdfs:
        size_kb = os.path.getsize(p) / 1024
        print(f"  - {os.path.basename(p)} ({size_kb:.1f} KB)")

    # Per the brief: demo with GUILLERMO_REYES
    target = None
    for p in pdfs:
        if "GUILLERMO_REYES" in os.path.basename(p):
            target = p
            break

    # Allow CLI override
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if arg == "--all":
            target = None  # Process all
        else:
            for p in pdfs:
                if arg in os.path.basename(p):
                    target = p
                    break

    if target:
        print(f"\n>> Primary demo: {os.path.basename(target)}")
        results = [process_report(target, clio_token)]
    else:
        print(f"\n>> Processing ALL {len(pdfs)} reports")
        results = []
        for pdf_path in pdfs:
            try:
                result = process_report(pdf_path, clio_token)
                results.append(result)
            except Exception as e:
                print(f"  [!] Failed {os.path.basename(pdf_path)}: {e}")
                results.append({"file": os.path.basename(pdf_path), "status": "failed", "error": str(e)})
            time.sleep(15)  # Rate limit: allow Gemini quota to replenish

    # SUMMARY
    banner("PIPELINE COMPLETE")
    success = sum(1 for r in results if r["status"] == "success")
    print(f"\n  Processed: {len(results)} report(s)")
    print(f"  Success:   {success}")
    print(f"  Failed:    {len(results) - success}")
    print(f"  Output:    {os.path.abspath(OUTPUT_DIR)}")

    for r in results:
        icon = "[ok]" if r["status"] == "success" else "[!!]"
        client = r.get("extracted", {}).get("client_name", "?")
        defendant = r.get("extracted", {}).get("defendant_name", "?")
        print(f"\n  {icon} {r['file']}")
        if r["status"] == "success":
            print(f"      Case: {client} v. {defendant}")
            if r.get("matter_id"):
                print(f"      Clio Matter ID: {r['matter_id']}")

    # Save log
    log_path = os.path.join(SCRIPT_DIR, "final_run_output.txt")
    with open(log_path, "w") as f:
        json.dump(results, f, indent=2, default=str)

    scheduling_link, link_type = get_seasonal_scheduling_link()
    print(f"\n  Scheduling link ({link_type}): {scheduling_link}")
    print(f"\n{'=' * 72}")
    print("  READY FOR SWANS SUBMISSION")
    print(f"{'=' * 72}\n")


if __name__ == "__main__":
    main()
