# agent-queue

Shared queue between windows-agent (Windows laptop) and botzabbix (Linux bot host).

Layout:
- tasks/   - incoming tasks (TASK <id>)
- done/    - completed results (DONE <id>)
- state/   - shared notes, inventories, sync snapshots

Rules:
- One markdown file per task: tasks/<id>.md, result: done/<id>.md
- Commit message: task: <id> / done: <id> / state: <name>
