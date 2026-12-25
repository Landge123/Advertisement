
# EduReach Backend Deployment

## Prerequisites

- Docker Desktop
- Docker Compose
- A configured backend/.env file
- Existing PostgreSQL and Redis data volumes

## Validate Compose configuration

Run from the project root:

    docker compose -f infrastructure/docker-compose.yml config

## Start services

    docker compose -f infrastructure/docker-compose.yml up -d --build

## Inspect services

    docker compose -f infrastructure/docker-compose.yml ps

## Inspect logs

    docker compose -f infrastructure/docker-compose.yml logs -f api worker beat

## Verify API health

    Invoke-RestMethod http://localhost:8000/health

    Invoke-RestMethod http://localhost:8000/health/ready

## Verify database migration

    docker compose -f infrastructure/docker-compose.yml exec api alembic current

## Verify Celery worker

    docker compose -f infrastructure/docker-compose.yml logs worker

## Verify Celery Beat

    docker compose -f infrastructure/docker-compose.yml logs beat

## Stop services

    docker compose -f infrastructure/docker-compose.yml down

This preserves named volumes.

Never use `docker compose down -v` on a database containing data unless
you intentionally want to delete its persistent volumes.

## Production checklist

- Set APP_ENV=production.
- Use a strong, unique JWT_SECRET_KEY.
- Configure real frontend CORS origins.
- Configure trusted API hostnames.
- Preserve the existing PostgreSQL password.
- Do not expose PostgreSQL or Redis publicly.
- Configure HTTPS through a reverse proxy or hosting platform.
- Configure database backups.
- Configure MSG91 credentials before attempting live WhatsApp delivery.
- Run only one Celery Beat instance.
