# Phase 4 - Backend Foundation

## Backend Stack
- Python
- FastAPI
- Pydantic Settings
- SQLAlchemy 2
- Psycopg 3
- Supabase PostgreSQL
- Supabase Auth
- PyJWT
- HTTPX

## Database
- Provider: Supabase PostgreSQL
- Connection: Session Pooler
- SSL: Required

## Authentication
- Supabase Auth
- JWT access-token verification
- Asymmetric signing-key verification through JWKS
- Legacy HS256 validation through Supabase Auth
- Protected current-user endpoint

## API Endpoints

GET /
GET /api/v1/health
GET /api/v1/health/db
GET /api/v1/auth/me

## Security
- Environment-based configuration
- Secrets excluded from Git
- Bearer token authentication
- CORS configuration

## Automated Tests
- Root endpoint
- Application health
- Missing authentication
- Malformed authentication token

## Status
FastAPI foundation, PostgreSQL connectivity,
and real Supabase authentication verified.

Database tables and dataset-management endpoints
are not yet implemented.