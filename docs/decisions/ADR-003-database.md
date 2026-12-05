# ADR-003: Use Supabase PostgreSQL for QueueSure's relational data

- **Status:** Accepted architecture decision
- **Date:** 2026-12-05
- **Decision owners:** QueueSure project

## Context

QueueSure manages related entities: datasets and versions, records, guideline versions and labels, projects, memberships, per-reviewer tasks, immutable annotation submissions, adjudications, quality-check results, agreement calculations, exports and audit events. Access must be restricted by project role, and annotators must not see reference labels or peer submissions during blind review.

## Decision

Use **Supabase PostgreSQL** as the primary database and **Supabase Auth** for identity. Store reference labels in a separate protected table. Use project-scoped membership roles (`admin`, `annotator`, `adjudicator`) and PostgreSQL Row Level Security (RLS) for database-level access control.

## Why

- These records have clear relational links and integrity constraints.
- SQL supports audits, joins, grouped quality metrics and reproducible agreement calculations.
- PostgreSQL transactions and constraints help preserve consistent task/submission state.
- Supabase provides managed PostgreSQL and Auth, with RLS policies available for row-level authorization.

## Alternatives considered

### Firebase / Firestore

Technically viable, but less suitable as the primary store for this version because the workflow relies on relational joins, constraints, reporting queries and append-only review history. Firestore would require more denormalized data and additional application-level consistency rules.

### SQLite

Useful for local experiments, but not selected as the deployed multi-user database for the collaborative annotation workflow.

## Consequences

- Schema changes must be versioned through migrations.
- RLS policies and allow/deny tests are mandatory before exposing tables to the frontend.
- Supabase secret/service-role credentials must remain server-side.
- Free-tier quotas and inactivity behavior are operational constraints; they do not change the data model.
- The initial release intentionally avoids a multi-tenant organization hierarchy.

## Security note

RLS is not enabled merely by choosing Supabase. Every exposed table needs appropriate grants, explicit policies and tests. The initial schema must keep reference labels separate from annotator-readable records and must not rely on frontend hiding for confidentiality.

## References

- [Supabase Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security)
- [Supabase Column Level Security](https://supabase.com/docs/guides/database/postgres/column-level-security)
