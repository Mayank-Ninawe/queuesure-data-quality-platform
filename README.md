# QueueSure

### Customer Support Dataset Annotation & Quality Assurance Platform

QueueSure is a human-in-the-loop data annotation and quality
management platform designed to improve the reliability of
customer-support intent datasets.

## Core Features

- Dataset ingestion and profiling
- Annotation guideline management
- Independent multi-reviewer annotation
- Automated dataset quality validation
- Inter-annotator agreement measurement
- Disagreement resolution and adjudication
- Dataset versioning and governance
- Quality analytics and reporting

## Technology Stack

### Frontend
- React
- TypeScript
- Vite
- Motion
- Three.js

### Backend
- Python
- FastAPI
- Pandas
- SQLAlchemy
- Scikit-learn

### Database and Authentication
- PostgreSQL
- Supabase

### Deployment
- GitHub
- Vercel
- Render

## Primary Dataset

BANKING77 - PolyAI

13,083 customer-support queries across 77 intent categories.

Dataset licence: CC BY 4.0

## Project Status

Phase 1 - Repository and environment setup.

## Project Objective

To develop a reproducible and auditable workflow for
preparing, annotating, reviewing and maintaining
high-quality customer-support datasets.

## Project Status

Phase 3 - Database architecture documented.
Schema implementation is pending.

## Project Status

Phase 4 - FastAPI foundation and Supabase
authentication successfully verified.

## Project Status

Phase 5 - Dataset management backend implementation.

- Dataset registration
- Dataset version management
- PostgreSQL record storage
- Protected reference-label storage
- CSV import API
- Dataset audit events

## Project Status

Phase 6 - Annotation management backend implemented.

- Versioned annotation guidelines
- Project membership
- Independent reviewer assignments
- Annotation task retrieval
- Immutable annotation submissions
- Blind annotation access controls

## Project Status

Phase 7 - Dataset Quality Engine implemented.

- Automated dataset quality checks
- Annotation completeness validation
- Assignment coverage validation
- Submission integrity validation
- Potential duplicate-text detection
- Low-confidence annotation reporting
- Cohen's Kappa calculation
- Sparse confusion matrix
- Source-reference alignment
- Historical quality reports

## Project Status

Phase 8 - Adjudication and Dataset Governance implemented.

- Project submission locking
- Adjudicator-only review queue
- Human final decisions
- Append-only adjudication revisions
- Project completion tracking
- Governed CSV exports
- SHA-256 provenance verification
- Export audit history