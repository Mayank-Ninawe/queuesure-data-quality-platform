# Phase 8 Install Notes

1. Confirm Alembic is at `20261206_0003` before applying this phase.
2. Extract this ZIP into the project root, preserving folder paths.
3. No new Python packages are required.
4. Run `python -m alembic -c backend/alembic.ini upgrade head`.
5. Run `python -m alembic -c backend/alembic.ini current`; expected head is `20261206_0004`.
6. Run `python -m pytest backend/tests -q`.
7. Start FastAPI and inspect `/docs`.
8. Locking requires exactly two tasks per project record and every task submitted.
9. Adjudication requires a project member with role `adjudicator` and the project to be locked.
10. Export requires every project record to have an adjudication and project status `completed`.

The generated CSV is streamed in the HTTP response. Export metadata/hash is stored in PostgreSQL; the CSV itself is not yet stored in Supabase Storage.
