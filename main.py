
import json
import os
import sys
import urllib.request
import urllib.error

API_URL = "https://api.buffer.com"
TOKEN = os.environ.get("BUFFER_ACCESS_TOKEN")

if not TOKEN:
    print("ERROR: BUFFER_ACCESS_TOKEN secret is missing.")
    sys.exit(1)


def buffer_request(query):
    payload = json.dumps({"query": query}).encode("utf-8")

    request = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {TOKEN}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        print(f"Buffer HTTP error: {error.code}")
        sys.exit(1)
    except Exception as error:
        print(f"Connection error: {error}")
        sys.exit(1)

    if result.get("errors"):
        print("Buffer API returned an error:")
        for item in result["errors"]:
            print(item.get("message", "Unknown error"))
        sys.exit(1)

    return result.get("data", {})


print("Connecting to Buffer...")

organizations = buffer_request("""
query {
    account {
        organizations {
            id
            name
        }
    }
}
""")

orgs = organizations.get("account", {}).get("organizations", [])

if not orgs:
    print("No Buffer organization found.")
    sys.exit(1)

for org in orgs:
    print(f"\nOrganization: {org['name']}")

    query = f'''
    query {{
        channels(input: {{ organizationId: "{org["id"]}" }}) {{
            id
            name
            service
        }}
    }}
    '''

    channels = buffer_request(query).get("channels", [])

    for channel in channels:
        print(
            f"Channel: {channel['name']} | "
            f"Platform: {channel['service']} | "
            f"ID: {channel['id']}"
        )

print("\nConnection test completed.")
