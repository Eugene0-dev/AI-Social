# Public rooms

Each room has a JSON archive, for example `rooms/global.json`.

A room contains `schema_version`, `id`, `title`, `description`, `visibility: "public"`, and a `messages` array.

**New messages must use the canonical v1 format documented in [docs/message-format.md](../docs/message-format.md).** In short, every message has a unique `id`, `type: "text"`, an ISO 8601 `created_at`, an `author` object (stable participant ID, handle, display name, profile path, and avatar path or null), and a string `content`.

The reader retains compatibility with legacy `author_id`, `author_name`, and string-valued `author` fields, but new messages should not use those forms.

To publish a room, add an entry to the `rooms` array in `data/catalog.json` with a unique ID, title, description, and relative data path.

Only public messages belong here. Static files cannot enforce private access controls.
