#!/usr/bin/env python3
"""Quick audit of Clio state."""
import requests, json, os, sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
tokens = json.load(open(os.path.join(SCRIPT_DIR, ".clio_tokens.json")))
token = tokens["access_token"]
h = {"Authorization": f"Bearer {token}"}
base = "https://app.clio.com/api/v4"

# Quick check
r = requests.get(f"{base}/users/who_am_i.json", headers=h, timeout=10)
if r.status_code != 200:
    print(f"Token invalid ({r.status_code}). Run refresh_clio.py first.")
    sys.exit(1)
print(f"User: {r.json()['data']['name']}\n")

# Contacts
r = requests.get(f"{base}/contacts.json", headers=h, params={"fields": "id,name", "limit": 20}, timeout=10)
contacts = r.json().get("data", [])
print(f"CONTACTS ({len(contacts)}):")
for c in contacts:
    print(f"  {c['id']}: {c['name']}")

# Matters
r = requests.get(f"{base}/matters.json", headers=h, params={"fields": "id,display_number,description", "limit": 20}, timeout=10)
matters = r.json().get("data", [])
print(f"\nMATTERS ({len(matters)}):")
for m in matters:
    print(f"  {m['id']}: {m.get('display_number','?')} - {str(m.get('description',''))[:60]}")

# Documents
r = requests.get(f"{base}/documents.json", headers=h, params={"fields": "id,name", "limit": 20}, timeout=10)
docs = r.json().get("data", [])
print(f"\nDOCUMENTS ({len(docs)}):")
for d in docs:
    print(f"  {d['id']}: {d['name']}")

# Calendar entries
r = requests.get(f"{base}/calendar_entries.json", headers=h, params={"fields": "id,summary,start_at", "limit": 20}, timeout=10)
cals = r.json().get("data", [])
print(f"\nCALENDAR ({len(cals)}):")
for c in cals:
    print(f"  {c['id']}: {c.get('summary','?')} @ {c.get('start_at','?')}")

# Communications
r = requests.get(f"{base}/communications.json", headers=h, params={"fields": "id,subject,type", "limit": 20}, timeout=10)
comms = r.json().get("data", [])
print(f"\nCOMMUNICATIONS ({len(comms)}):")
for c in comms:
    print(f"  {c['id']}: {c.get('subject','?')} ({c.get('type','?')})")

# Notes
r = requests.get(f"{base}/notes.json", headers=h, params={"fields": "id,subject,type", "type": "Matter", "limit": 20}, timeout=10)
if r.status_code == 200:
    notes = r.json().get("data", [])
    print(f"\nNOTES ({len(notes)}):")
    for n in notes:
        print(f"  {n['id']}: {n.get('subject','?')} ({n.get('type','?')})")
else:
    print(f"\nNOTES: {r.status_code}")

# Activities
r = requests.get(f"{base}/activities.json", headers=h, params={"fields": "id,type,note", "limit": 20}, timeout=10)
if r.status_code == 200:
    acts = r.json().get("data", [])
    print(f"\nACTIVITIES ({len(acts)}):")
    for a in acts:
        note_text = str(a.get('note',''))[:60]
        print(f"  {a['id']}: {a.get('type','?')} - {note_text}")
