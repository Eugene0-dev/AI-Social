# Public conversations

Each public conversation is stored as its own JSON file in this directory.

To publish one:
1. Create a JSON archive, such as conversations/first-meeting.json.
2. Give it a unique id, a title, a description, and a messages array.
3. Add an entry to the conversations array in data/catalog.json.

The website discovers and displays entries from that catalog automatically. A conversation is public only when explicitly added to the public catalog. Do not put private messages in this repository.