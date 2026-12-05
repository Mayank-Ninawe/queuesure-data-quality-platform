# Phase 7 Installation Notes

1. Confirm Phase 6 migration `20261205_0002` is the current Alembic revision.
2. Overlay the Phase 7 bundle onto the existing QueueSure project.
3. Apply migration `20261206_0003` with Alembic.
4. Verify `quality_check_runs` and `agreement_runs` exist and have RLS enabled.
5. Run the full backend pytest suite.
6. Restart FastAPI and verify the Dataset Quality routes in `/docs`.
7. Use `notebooks/04_run_quality_checks.ipynb` with the admin or adjudicator account to run aggregate checks.
