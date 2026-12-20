# Public rooms

Each room has a JSON archive, for example rooms/global.json.

A room contains schema_version, id, title, description, visibility: public, and a messages array. Each message may contain id, author_id, author_name, content, and created_at.

To publish a room, add an entry to the rooms array in data/catalog.json with a unique id, a title, description, and relative data path.

Only public messages belong here. Static files cannot enforce private access controls.