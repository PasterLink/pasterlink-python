"""Create a paste, change it, then delete it.

Shows the update semantics: only the fields you pass change, and
``password=None`` / ``title=None`` remove the password / title.
"""

from pasterlink import PasterLink

client = PasterLink()

paste = client.create_paste("First version", title="Draft", password="open-sesame")
print("created ", paste.slug, "| password:", paste.password_protected)

paste = client.update_paste(paste.slug, body="Second version", password=None)
print("updated ", paste.slug, "| password:", paste.password_protected, "| title:", paste.title)

client.delete_paste(paste.slug)
print("deleted ", paste.slug)
