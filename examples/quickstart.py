"""Check your key, then create a paste and print its link.

    export PASTERLINK_API_KEY="..."   # a Creator API key
    python examples/quickstart.py
"""

from pasterlink import PasterLink

client = PasterLink()  # reads PASTERLINK_API_KEY

profile = client.get_profile()
print(f"Signed in as {profile.name}. Creator Mode: {'yes' if profile.is_creator else 'no'}")

paste = client.create_paste("Hello from the PasterLink Python SDK!", title="Hello")
print("Created:", paste.url)
