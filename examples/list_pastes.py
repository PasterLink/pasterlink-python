"""Print every paste you own, newest first (pages are fetched as needed)."""

from pasterlink import PasterLink

client = PasterLink()

count = 0
for paste in client.iter_pastes():
    count += 1
    print(f"{paste.slug}  {paste.seen_nbr:>6} views  {paste.title or '(untitled)'}")
print(f"{count} paste(s)")
