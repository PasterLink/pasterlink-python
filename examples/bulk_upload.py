"""Create one paste per line of a text file, saving the links as you go.

    python examples/bulk_upload.py upload.txt

Same as ``pasterlink bulk upload.txt`` on the command line.
"""

import sys

from pasterlink import PasterLink, bulk

if len(sys.argv) != 2:
    sys.exit("usage: python bulk_upload.py FILE.txt|FILE.csv")

client = PasterLink(max_retries=5, max_retry_wait=120)
results = bulk.upload_file(client, sys.argv[1], on_result=lambda r: print(r.url))
print(f"Created {len(results)} paste(s). Links saved to {bulk.default_output_path(sys.argv[1])}")
