#!/usr/bin/env python3
"""Clean all test data from Clio account."""
import json, requests

tokens = json.load(open('.clio_tokens.json'))
token = tokens['access_token']
base = 'https://app.clio.com/api/v4'
h = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}

for endpoint in ['calendar_entries', 'communications', 'documents', 'matters', 'contacts']:
    r = requests.get(f'{base}/{endpoint}.json', headers=h, params={'fields':'id','limit':'50'})
    items = r.json().get('data', [])
    print(f'{endpoint}: {len(items)} items')
    for e in items:
        resp = requests.delete(f'{base}/{endpoint}/{e["id"]}.json', headers=h)
        print(f'  Del {e["id"]}: {resp.status_code}')

print('DONE')
