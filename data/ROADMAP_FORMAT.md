# ZeroToHero Roadmap Data Format

One JSON file per job role in `roadmaps/`. Each file has 3 stages and 18 topics (6 per stage). There are 13 files.

## Root object

| Field | Type | Description |
|---|---|---|
| `role` | string | Role name shown in the app |
| `slug` | string | URL-friendly id, unique per role |
| `category` | string | One of the 4 categories in the Project Logic Report |
| `source` | string | Where the data was adapted from |
| `stages` | array | 3 stage objects: `number`, `name`, `level` |
| `topics` | array | 18 topic objects |

## Topic object

| Field | Type | Description |
|---|---|---|
| `id` | string | Unique within the role |
| `title` | string | Topic name |
| `icon` | string | Emoji |
| `stage` | number | 1, 2 or 3 |
| `level` | string | `fundamentals`, `intermediate` or `advanced` (set by us from the stage) |
| `order` | number | 1 to 18, the learning order |
| `description` | string | Short description |
| `unlocks` | string[] | Topic ids that this topic leads to (only ids inside the same role). Can be empty. |
| `videos` | array | Empty for now. To be filled with our YouTube links: `{ "title", "url" }` |
| `reference_links` | array | Research links only (`title`, `url`, `type`). Not shown to users. |
| `origin` | string | Optional. `devroadmaps` (adapted, MIT) or `original` (written by us). Only used in ai-engineer.json and data-scientist.json. |

## Rules

- Levels come from the stage, because the source `difficulty` field was "Beginner" for almost every topic and its `category` was not consistent.
- Unlock rule: finishing a topic opens the topics in its `unlocks` list AND the next topic by `order` (so no topic can get stuck behind a dead end).
- A topic is ready for users only when `videos` has at least one link.

## Mapping to the database

| File data | Collection |
|---|---|
| root `role`, `slug`, `category` | `job_roles` |
| `stages` | `roadmap_stages` |
| `topics` | `topics` |

User progress is not in these files. It goes in `user_progress`, linked to the user's Google ID.
