# Plans

This directory contains plan and task files created by the orchestration system.

Each plan gets its own subdirectory:

```
plans/
└── {plan-id}/
    ├── plan.md
    ├── tasks/
    │   ├── 001-task-slug.md
    │   ├── 001-task-slug.feedback.md
    │   └── ...
    └── status.json
```

Plan and task files are first-class Obsidian notes with wiki-links to the knowledge base in `vault/`.
