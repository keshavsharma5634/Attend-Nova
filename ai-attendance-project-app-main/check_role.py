import base64
import json
import re

text = open(".streamlit/secrets.toml", encoding="utf-8").read()
key = re.search(r'SUPABASE_KEY\s*=\s*"([^"]+)"', text).group(1)

payload = key.split(".")[1]
payload += "=" * (-len(payload) % 4)
print("Key role:", json.loads(base64.urlsafe_b64decode(payload))["role"])