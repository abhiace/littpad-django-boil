# Django Multi-Tenant Boilerplate - Claude Documentation

## Overview

This repository is a **production-ready Django boilerplate** designed to serve as a foundational template for the **littpad platform**. It provides a pre-configured, tested starting point for Django-based projects, eliminating the complexity of initial setup and allowing developers to focus on building their specific application features.

### Purpose

The littpad platform uses this boilerplate as a **base repository** that is automatically cloned and customized based on user requirements. This approach ensures:

- ✅ **Zero setup failures** - All basic configurations are pre-tested and working
- ✅ **Consistent architecture** - Every project starts with the same solid foundation
- ✅ **Rapid development** - Skip the boilerplate setup and start building features immediately
- ✅ **Best practices** - Production-ready patterns and configurations out of the box

### Key Philosophy

This boilerplate is **batteries-included** but not **opinion-forcing**. It provides essential infrastructure (multi-tenancy, async tasks, storage, admin interface) while remaining flexible enough to be customized for any use case.

---

## Pre-Integrated Features

### Core Django Stack
- **Django 5.2.6** - Latest stable Django framework
- **PostgreSQL** - Primary database with full support
- **Gunicorn** - Production-grade WSGI server
- **WhiteNoise** - Efficient static file serving

### Multi-Tenancy (django-tenants)
- **Schema-based isolation** - Each tenant gets a dedicated PostgreSQL schema
- **Automatic schema creation** - Schemas are created automatically on tenant creation
- **Domain routing** - Route requests based on domain names
- **Session-based routing** - Alternative authentication-driven tenant selection
- **Custom middleware** - `AuthenticatedTenantMiddleware` for flexible tenant resolution

### Admin Interface (django-unfold)
- **Modern, responsive UI** - Beautiful admin interface based on Tailwind CSS
- **Customizable branding** - Configurable site header, title, and favicon
- **Enhanced widgets** - Better form controls and data presentation
- **Integration with contrib apps** - Works seamlessly with django-import-export, simple-history, etc.

### Async Task Processing (Celery)
- **Celery 5.5.3** - Distributed task queue
- **django-celery-beat** - Periodic task scheduling with database-backed cron jobs
- **Flexible broker support** - Redis, SQS, or any Celery-compatible broker
- **Tenant-aware tasks** - Tasks include tenant context for proper schema isolation
- **Broadcast queue** - Support for fan-out task distribution across workers

### Storage Backends
#### Primary: Azure Blob Storage
- **azure-storage-blob** integration
- **SAS token generation** - Secure, time-limited URLs for uploads/downloads
- **Configurable expiration** - Control URL validity period
- **Custom domain support** - Use CDN domains for asset delivery

#### Legacy: AWS S3 (boto3)
- **Backward compatibility** - Seamless migration path from S3
- **Automatic detection** - Storage layer detects and handles S3 URLs
- **Dual storage support** - Run Azure and S3 simultaneously during migration

### Audit & History
- **django-simple-history** - Automatic model change tracking
- **Historical records** - Full audit trail for all model modifications
- **User attribution** - Track who made what changes
- **Time-travel queries** - Query historical states of your data

### Security & Authentication
- **Tenant-aware auth backend** - `TenantAwareModelBackend` ensures users can only access their tenant
- **API key authentication** - Client model supports hashed API keys
- **Worker tokens** - Secure authentication for background workers with scoping
- **CSRF protection** - Configurable trusted origins
- **Password validation** - Django's built-in validators enabled

### Additional Tools
- **django-import-export** - Bulk data import/export in admin
- **django-storages** - Unified storage backend interface
- **python-dotenv** - Environment-based configuration
- **PyJWT** - JSON Web Token support
- **requests** - HTTP client library

---

## Architecture Overview

### Directory Structure

```
littpad-django-boil/
├── Dockerfile              # Production container definition
├── requirements.txt        # Python dependencies
├── .dockerignore          # Docker build exclusions
├── .gitignore             # Git exclusions
├── claude.md              # This documentation file
└── web/                   # Main Django application
    ├── manage.py          # Django management script
    ├── gunicorn.conf.py   # Gunicorn production configuration
    ├── templates/         # Global template overrides
    │   ├── admin/         # Admin customizations
    │   └── unfold/        # Unfold theme customizations
    ├── web/               # Project settings
    │   ├── settings.py    # Main Django settings
    │   ├── urls.py        # Root URL configuration
    │   └── wsgi.py        # WSGI entry point
    ├── clients/           # Tenant management (SHARED_APPS)
    │   ├── models.py      # Client, Domain, WorkerToken models
    │   ├── admin.py       # Admin interface for tenants
    │   └── migrations/    # Schema migrations for public schema
    └── portal/            # Main application (TENANT_APPS)
        ├── models.py      # Your application models (per-tenant)
        ├── views.py       # API and page views
        ├── urls.py        # Portal-specific URLs
        ├── admin.py       # Admin registration
        ├── tasks.py       # Celery task definitions
        ├── storage.py     # Storage abstraction layer
        ├── middleware.py  # Custom middleware
        ├── auth_backends.py  # Authentication backends
        ├── widgets.py     # Custom form widgets
        ├── admin_views.py # Custom admin views (SAS generation)
        ├── signals.py     # Django signals
        ├── templates/     # Portal templates
        ├── static/        # Portal static files
        └── migrations/    # Schema migrations for tenant schemas
```

### Application Layout

#### `clients` App (Shared Schema)
This app runs in the **public schema** and manages tenant infrastructure:

- **Client Model**: Represents a tenant/organization
  - `schema_name`: PostgreSQL schema name (auto-created)
  - `name`: Human-readable tenant name
  - `api_key_hash`: Hashed API key for programmatic access
  - `is_active`: Enable/disable tenant
  - `auto_create_schema=True`: Automatically creates schema on save

- **Domain Model**: Maps domains to tenants
  - Enables domain-based routing (e.g., `tenant1.example.com` → tenant1 schema)

- **WorkerToken Model**: Secure authentication for background workers
  - Time-limited tokens with expiration
  - Scoped to specific tenants via `WorkerTokenScope`
  - Immutable token values (cannot be changed after creation)
  - Tracks last access time and IP

#### `portal` App (Tenant Schemas)
This app runs in **tenant schemas** and contains your application logic:

- **Models**: Define your application models here (automatically created per-tenant)
- **Views**: API endpoints and page views
- **Tasks**: Celery tasks with tenant context
- **Storage**: Abstraction layer for Azure/S3 file operations
- **Admin**: Tenant-specific admin interface

---

## Multi-Tenancy Deep Dive

### How It Works

This boilerplate implements **schema-based multi-tenancy** using PostgreSQL schemas:

1. **Shared Schema (public)**: Stores tenant metadata (Client, Domain tables)
2. **Tenant Schemas**: Each tenant gets a dedicated schema with full table isolation

#### Request Flow

```
Request comes in
    ↓
AuthenticatedTenantMiddleware
    ↓
Check for authenticated_tenant cookie/session
    ↓
    ├─ Found → Set connection to tenant schema
    │          Run request in tenant context
    │
    └─ Not found → Fall back to domain-based routing
                   Check Domain table for hostname match
                   Set connection to matched tenant schema
```

### Tenant Resolution Strategies

#### 1. Session/Cookie-Based (Primary)
After login, the tenant schema is stored in:
- **Session**: `request.session['authenticated_tenant']`
- **Cookie**: `authenticated_tenant` (HttpOnly, SameSite=Lax)

This allows users to access the admin interface without complex domain setup.

#### 2. Domain-Based (Fallback)
If no session/cookie exists, the middleware checks the `Domain` table:
```python
# Example: tenant1.example.com → schema "tenant1"
Domain.objects.get(domain="tenant1.example.com").tenant.schema_name
```

### Creating Tenants

```python
from clients.models import Client, Domain

# Create a new tenant
client = Client.objects.create(
    schema_name="acme_corp",  # Must be valid PostgreSQL identifier
    name="ACME Corporation",
    is_active=True
)

# Add domain mapping
Domain.objects.create(
    domain="acme.example.com",
    tenant=client,
    is_primary=True
)

# Schema is automatically created with all tenant migrations applied
```

### Accessing Tenant Data

```python
from django.db import connection
from clients.models import Client

# Switch to a specific tenant
client = Client.objects.get(schema_name="acme_corp")
connection.set_tenant(client)

# Now all queries run in the tenant schema
from portal.models import YourModel
YourModel.objects.all()  # Queries acme_corp.portal_yourmodel

# Switch back to public schema
connection.set_schema_to_public()
```

### Migrations

```bash
# Migrate shared apps (public schema)
python manage.py migrate_schemas --shared

# Migrate all tenant schemas
python manage.py migrate_schemas --tenant

# Migrate specific tenant
python manage.py migrate_schemas --schema=acme_corp
```

---

## Celery Configuration

### Architecture

The boilerplate includes a **tenant-aware Celery setup** that maintains schema context across async operations.

#### Key Features
- **Automatic tenant detection**: Tasks include `tenant_id` in kwargs
- **Schema switching**: Workers automatically switch to the correct tenant schema
- **Broadcast queue**: Fan-out tasks to all workers
- **Flexible brokers**: Supports Redis, SQS, RabbitMQ

### Task Definition

```python
# portal/tasks.py
from celery import Celery
from django.db import connection
from clients.models import Client

celery_app = Celery("portal.tasks", broker=settings.CELERY_BROKER_URL)

@celery_app.task
def process_tenant_data(data, tenant_id):
    """Process data within a specific tenant context."""
    # Switch to tenant schema
    client = Client.objects.get(schema_name=tenant_id)
    connection.set_tenant(client)

    # Your logic here
    from portal.models import YourModel
    YourModel.objects.create(**data)

    return {"status": "success"}
```

### Broadcasting Tasks

```python
from portal.tasks import _broadcast_task

# This will add tenant_id automatically from current request
_broadcast_task(
    "portal.tasks.process_tenant_data",
    kwargs={"data": {"field": "value"}}
)
```

### Running Workers

```bash
# Standard worker
celery -A portal.tasks worker --loglevel=info

# Worker with beat scheduler
celery -A portal.tasks worker --beat --loglevel=info

# Separate beat process
celery -A portal.tasks beat --loglevel=info
```

### Broker Configuration

#### Redis (Recommended for Development)
```env
CELERY_BROKER_URL=redis://localhost:6379/0
```

#### AWS SQS (Recommended for Production)
```env
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
AWS_S3_REGION_NAME=us-east-1
# Broker URL is auto-constructed if AWS credentials present
```

---

## Storage Configuration

### Azure Blob Storage (Primary)

The boilerplate is configured to use **Azure Blob Storage** as the default file backend.

#### Configuration

```env
# Required
AZURE_ACCOUNT_NAME=yourstorageaccount
AZURE_ACCOUNT_KEY=your_account_key_here
AZURE_CONTAINER=uploads

# Optional
AZURE_ACCOUNT_URL=https://yourstorageaccount.blob.core.windows.net
AZURE_CUSTOM_DOMAIN=cdn.example.com  # For CDN
AZURE_URL_EXPIRATION_SECS=3600  # SAS token validity
```

#### Usage in Code

```python
from django.core.files.storage import default_storage
from portal.storage import build_blob_path, resolve_download_url

# Upload a file
blob_path = build_blob_path("document.pdf", prefix="uploads")
default_storage.save(blob_path, file_content)

# Generate signed download URL
download_url = resolve_download_url(blob_path)
# Returns: https://account.blob.core.windows.net/uploads/2024/12/10/abc123.pdf?sp=r&st=...
```

#### Admin Integration

The boilerplate includes a **custom admin view** for generating SAS tokens:

```python
# portal/admin_views.py
def generate_blob_sas(request):
    """Generate a SAS token for client-side uploads."""
    # Returns signed URL for direct browser uploads
```

### AWS S3 (Legacy Support)

For backward compatibility, the storage layer can handle S3 URLs:

```env
# Legacy S3 configuration
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
AWS_STORAGE_BUCKET_NAME=your-bucket
AWS_S3_ENDPOINT_URL=https://s3.us-east-1.amazonaws.com
AWS_S3_REGION_NAME=us-east-1
```

The `resolve_download_url()` function **automatically detects** S3 URLs and generates presigned URLs.

---

## Environment Configuration

### Required Environment Variables

```env
# Django Core
SECRET_KEY=your-secret-key-here-change-in-production
DEBUG=False
ALLOWED_HOSTS=example.com,www.example.com
CSRF_TRUSTED_ORIGINS=https://example.com,https://www.example.com

# Database
DB_ENGINE=django.db.backends.postgresql
DB_HOST=localhost
DB_USER=postgres
DB_PASSWORD=your_password
DB_PORT=5432

# Storage (Azure)
AZURE_ACCOUNT_NAME=yourstorageaccount
AZURE_ACCOUNT_KEY=your_key
AZURE_CONTAINER=uploads

# Celery
CELERY_BROKER_URL=redis://localhost:6379/0
```

### Optional Environment Variables

```env
# Multi-tenancy
SUPERUSER_ADMIN_SCHEMA=your_admin_schema  # Default: "abhiace"

# Upload Limits
DATA_UPLOAD_MAX_MEMORY_SIZE=262144000  # 250MB default

# Localization
LANGUAGE_CODE=en-in
TIME_ZONE=Asia/Kolkata

# Unfold Admin Customization
UNFOLD_SITE_HEADER="Your Project Name"
UNFOLD_SITE_SUBHEADER="Your Tagline"
UNFOLD_SITE_TITLE="Admin Panel"
UNFOLD_SITE_ICON=littpad.svg  # Path in static/
UNFOLD_SITE_FAVICON=littpad.svg

# Azure Storage Advanced
AZURE_ACCOUNT_URL=https://youraccount.blob.core.windows.net
AZURE_CUSTOM_DOMAIN=cdn.example.com
AZURE_URL_EXPIRATION_SECS=7200

# Legacy S3 (if migrating)
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_STORAGE_BUCKET_NAME=...
AWS_S3_REGION_NAME=us-east-1
```

---

## Setup Instructions

### Local Development

#### 1. Clone the Repository

```bash
git clone <repository-url>
cd littpad-django-boil
```

#### 2. Create Virtual Environment

```bash
python3.12 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

#### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

#### 4. Configure Environment

Create a `.env` file in the root directory:

```bash
cat > .env << 'EOF'
SECRET_KEY=dev-secret-key-change-me
DEBUG=True
ALLOWED_HOSTS=*
CSRF_TRUSTED_ORIGINS=http://localhost:8000

DB_ENGINE=django.db.backends.postgresql
DB_HOST=localhost
DB_USER=postgres
DB_PASSWORD=postgres
DB_PORT=5432

CELERY_BROKER_URL=redis://localhost:6379/0

AZURE_ACCOUNT_NAME=devstorageaccount
AZURE_ACCOUNT_KEY=dev_key
AZURE_CONTAINER=uploads
EOF
```

#### 5. Setup Database

```bash
# Create PostgreSQL database (if not exists)
psql -U postgres -c "CREATE DATABASE postgres;"

# Run migrations for shared schema
cd web
python manage.py migrate_schemas --shared

# Create a superuser tenant
python manage.py shell
```

```python
from clients.models import Client, Domain
from django.db import connection

# Create superuser tenant
admin_client = Client.objects.create(
    schema_name="abhiace",  # Or your SUPERUSER_ADMIN_SCHEMA value
    name="Admin Tenant"
)

# Create domain (optional for local dev)
Domain.objects.create(
    domain="localhost",
    tenant=admin_client,
    is_primary=True
)

# Switch to tenant and create superuser
connection.set_tenant(admin_client)
exit()
```

```bash
# Set the authenticated tenant cookie manually or run:
python manage.py tenant_command createsuperuser --schema=abhiace
```

#### 6. Collect Static Files

```bash
python manage.py collectstatic --noinput
```

#### 7. Run Development Server

```bash
python manage.py runserver
```

Visit `http://localhost:8000/admin/` and log in.

#### 8. Run Celery Worker (Optional)

```bash
# In a separate terminal
celery -A portal.tasks worker --loglevel=info
```

---

### Docker Deployment

#### 1. Build the Image

```bash
docker build -t littpad-django:latest .
```

#### 2. Run with Environment Variables

```bash
docker run -d \
  --name littpad-web \
  -p 8000:8000 \
  -e SECRET_KEY=prod-secret-key \
  -e DEBUG=False \
  -e DB_HOST=db.example.com \
  -e DB_USER=postgres \
  -e DB_PASSWORD=secure_password \
  -e AZURE_ACCOUNT_NAME=prodaccount \
  -e AZURE_ACCOUNT_KEY=prod_key \
  -e CELERY_BROKER_URL=redis://redis:6379/0 \
  littpad-django:latest
```

#### 3. Run Migrations

```bash
docker exec littpad-web python manage.py migrate_schemas --shared
docker exec littpad-web python manage.py migrate_schemas --tenant
```

---

## Customization Guide for littpad Platform

When littpad clones this boilerplate for a user project, it should customize:

### 1. Environment Variables
- Generate unique `SECRET_KEY`
- Set user-specific `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`
- Configure database credentials
- Set up storage backend (Azure account)
- Configure Celery broker

### 2. Branding
- Update `UNFOLD_SITE_HEADER`, `UNFOLD_SITE_TITLE`, `UNFOLD_SITE_SUBHEADER`
- Replace `static/littpad.svg` with user logo
- Customize `templates/admin/` for user-specific admin UI

### 3. Initial Tenant Creation
- Create first tenant with `schema_name` matching user identifier
- Create domain mapping if custom domain provided
- Run tenant migrations
- Create initial superuser

### 4. Models and Business Logic
- Add user-specific models to `portal/models.py`
- Register models in `portal/admin.py`
- Create API views in `portal/views.py`
- Define URLs in `portal/urls.py`

### 5. Celery Tasks
- Add user-specific background tasks to `portal/tasks.py`
- Configure periodic tasks via django-celery-beat admin
- Set up beat schedule if needed

### 6. Permissions and Roles
- Customize `AUTH_PASSWORD_VALIDATORS` if needed
- Add custom permissions to models
- Extend `TenantAwareModelBackend` if custom auth logic required

---

## Key Files Reference

### `web/web/settings.py`
- **SHARED_APPS**: Apps in public schema (tenants management)
- **TENANT_APPS**: Apps in tenant schemas (application logic)
- **TENANT_MODEL**: Points to `clients.Client`
- **TENANT_DOMAIN_MODEL**: Points to `clients.Domain`
- **DATABASE_ROUTERS**: Enables tenant routing
- **AUTHENTICATION_BACKENDS**: Tenant-aware authentication

### `clients/models.py`
- **Client**: Tenant model with schema management
  - `auto_create_schema=True`: Automatic schema creation
  - `api_key_hash`: Secure API authentication
  - Methods: `set_api_key()`, `check_api_key()`

- **Domain**: Domain-to-tenant mapping

- **WorkerToken**: Secure worker authentication
  - Time-limited with expiration tracking
  - Scoped to specific tenants
  - Immutable token values

### `portal/middleware.py`
- **AuthenticatedTenantMiddleware**: Primary tenant resolution
  - Checks session/cookie for `authenticated_tenant`
  - Falls back to domain-based routing
  - Sets `request.tenant` for downstream use

- **TenantCookieMiddleware**: Manages tenant cookie
  - Sets `authenticated_tenant` cookie on response
  - HttpOnly and SameSite protection

### `portal/storage.py`
- **build_blob_path()**: Generate unique blob paths with date-based folders
- **resolve_download_url()**: Generate signed URLs for Azure/S3
- **normalize_blob_reference()**: Convert various URL formats to blob paths
- Automatic Azure/S3 detection and routing

### `portal/tasks.py`
- **celery_app**: Pre-configured Celery instance
- **_broadcast_task()**: Broadcast task to all workers with tenant context
- Automatic tenant_id injection from current connection

### `portal/auth_backends.py`
- **TenantAwareModelBackend**: Ensures users authenticate within correct tenant
- Prevents cross-tenant authentication

---

## Development Best Practices

### 1. Always Work Within Tenant Context

```python
# ❌ BAD - queries public schema
from portal.models import MyModel
MyModel.objects.all()

# ✅ GOOD - switch to tenant first
from django.db import connection
from clients.models import Client

client = Client.objects.get(schema_name="acme")
connection.set_tenant(client)
MyModel.objects.all()
```

### 2. Use `simple-history` for Audit Trails

```python
from simple_history.models import HistoricalRecords

class MyModel(models.Model):
    name = models.CharField(max_length=100)
    history = HistoricalRecords()

# Access history
instance.history.all()
instance.history.as_of(datetime(2024, 1, 1))
```

### 3. Celery Tasks Must Include Tenant Context

```python
@celery_app.task
def my_task(data, tenant_id):  # Always accept tenant_id
    client = Client.objects.get(schema_name=tenant_id)
    connection.set_tenant(client)
    # Your logic here
```

### 4. Use Storage Abstraction Layer

```python
# ❌ BAD - direct Azure SDK usage
from azure.storage.blob import BlobServiceClient
client = BlobServiceClient.from_connection_string(...)

# ✅ GOOD - use Django storage API
from django.core.files.storage import default_storage
default_storage.save(path, content)
```

### 5. Test Migrations on Both Schemas

```bash
# Test shared migrations
python manage.py migrate_schemas --shared --dry-run

# Test tenant migrations
python manage.py migrate_schemas --tenant --dry-run
```

---

## Production Checklist

### Security
- [ ] Change `SECRET_KEY` to a strong random value
- [ ] Set `DEBUG=False`
- [ ] Configure `ALLOWED_HOSTS` with actual domains
- [ ] Set `CSRF_TRUSTED_ORIGINS` correctly
- [ ] Use HTTPS (update CSRF settings if needed)
- [ ] Rotate Azure/AWS keys regularly
- [ ] Enable database connection pooling
- [ ] Review `AUTHENTICATION_BACKENDS` configuration

### Performance
- [ ] Configure Gunicorn workers: `workers = (2 * CPU) + 1`
- [ ] Set up database connection pooling (pgBouncer)
- [ ] Enable Redis caching
- [ ] Configure CDN for `AZURE_CUSTOM_DOMAIN`
- [ ] Set appropriate `AZURE_URL_EXPIRATION_SECS`
- [ ] Use persistent Celery broker (not Redis for prod)

### Monitoring
- [ ] Set up application monitoring (Sentry, New Relic)
- [ ] Configure structured logging
- [ ] Monitor Celery queue lengths
- [ ] Track database query performance
- [ ] Monitor storage costs (Azure/S3)
- [ ] Set up health check endpoints

### Backups
- [ ] Automated PostgreSQL backups (all schemas)
- [ ] Azure Blob Storage backup/replication
- [ ] Test restore procedures
- [ ] Document disaster recovery plan

### Scalability
- [ ] Horizontal scaling for web workers (load balancer)
- [ ] Separate Celery workers by queue
- [ ] Database read replicas for reporting
- [ ] Consider schema partitioning for large tenant counts

---

## Troubleshooting

### Issue: "Tenant not found" errors

**Cause**: Missing `authenticated_tenant` in session/cookie

**Solution**:
```python
# In your login view
request.session['authenticated_tenant'] = client.schema_name
```

### Issue: Migrations fail with "relation already exists"

**Cause**: Mixing `migrate` and `migrate_schemas` commands

**Solution**:
```bash
# Always use migrate_schemas for tenant projects
python manage.py migrate_schemas --shared
python manage.py migrate_schemas --tenant
```

### Issue: Celery tasks fail with "relation does not exist"

**Cause**: Task running in wrong schema (public schema)

**Solution**: Ensure task switches to tenant schema:
```python
from django.db import connection
from clients.models import Client

client = Client.objects.get(schema_name=tenant_id)
connection.set_tenant(client)
```

### Issue: File uploads return 403 or 404

**Cause**: Invalid Azure credentials or incorrect container name

**Solution**:
```bash
# Verify configuration
echo $AZURE_ACCOUNT_NAME
echo $AZURE_CONTAINER

# Test Azure connection
python manage.py shell
>>> from django.core.files.storage import default_storage
>>> default_storage.exists("test.txt")
```

### Issue: Static files not loading in production

**Cause**: Missing `collectstatic` or incorrect WhiteNoise config

**Solution**:
```bash
python manage.py collectstatic --noinput
# Ensure STATIC_ROOT and STATICFILES_STORAGE are configured
```

---

## API Reference

### Tenant Management API

```python
from clients.models import Client, Domain

# Create tenant
client = Client.objects.create(
    schema_name="new_tenant",
    name="New Organization"
)

# Set API key
client.set_api_key("secure-api-key-123")
client.save()

# Verify API key
if client.check_api_key("secure-api-key-123"):
    print("Valid API key")

# Add domain
Domain.objects.create(
    domain="newtenant.example.com",
    tenant=client,
    is_primary=True
)
```

### Storage API

```python
from portal.storage import (
    build_blob_path,
    resolve_download_url,
    normalize_blob_reference
)

# Generate unique blob path
path = build_blob_path("report.pdf", prefix="documents")
# Returns: "documents/2024/12/10/abc123def456.pdf"

# Save file
from django.core.files.storage import default_storage
with open("report.pdf", "rb") as f:
    default_storage.save(path, f)

# Get signed download URL
url = resolve_download_url(path)
# Returns: "https://account.blob.core.windows.net/uploads/documents/...?sp=r&st=..."

# Normalize various URL formats
blob_ref = normalize_blob_reference("https://account.blob.core.windows.net/uploads/file.pdf")
# Returns: "file.pdf"
```

### Task Broadcasting API

```python
from portal.tasks import _broadcast_task
from django.db import connection

# Current tenant is automatically included
_broadcast_task(
    "portal.tasks.my_task",
    kwargs={"data": {"key": "value"}}
)
# Broadcasts to all workers with tenant_id=connection.schema_name
```

---

## Testing

### Running Tests

```bash
# Run all tests
python manage.py test

# Run specific app tests
python manage.py test portal
python manage.py test clients

# Run tests for specific tenant
python manage.py tenant_command test --schema=acme_corp
```

### Writing Tests

```python
from django.test import TestCase, TransactionTestCase
from django_tenants.test.cases import TenantTestCase
from clients.models import Client

class MyTenantTest(TenantTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Create test tenant
        cls.tenant = Client.objects.create(
            schema_name="test",
            name="Test Tenant"
        )

    def test_my_feature(self):
        from portal.models import MyModel
        obj = MyModel.objects.create(name="Test")
        self.assertEqual(obj.name, "Test")
```

---

## Additional Resources

### Django Multi-Tenancy
- [django-tenants Documentation](https://django-tenants.readthedocs.io/)
- [PostgreSQL Schemas](https://www.postgresql.org/docs/current/ddl-schemas.html)

### Celery
- [Celery Documentation](https://docs.celeryproject.org/)
- [django-celery-beat](https://django-celery-beat.readthedocs.io/)

### Storage
- [Azure Blob Storage Python SDK](https://learn.microsoft.com/en-us/azure/storage/blobs/storage-quickstart-blobs-python)
- [django-storages](https://django-storages.readthedocs.io/)

### Admin Interface
- [django-unfold Documentation](https://unfoldadmin.com/)

---

## Support and Contribution

### For littpad Platform Users
This boilerplate is maintained by the littpad team. If you encounter issues:
1. Check this documentation first
2. Review environment variable configuration
3. Check logs for detailed error messages
4. Contact littpad support with error details

### For Developers
When customizing this boilerplate:
1. Keep the core architecture intact (multi-tenancy, storage, Celery)
2. Add new features to the `portal` app
3. Update this documentation for significant changes
4. Test both shared and tenant migrations
5. Ensure backward compatibility with existing tenants

---

## Version History

### Current Version
- Django 5.2.6
- Python 3.12
- Celery 5.5.3
- django-tenants 3.9.0
- django-unfold 0.63.0

### Key Updates
- **2024-12**: Initial boilerplate creation
  - Multi-tenant setup with django-tenants
  - Azure Blob Storage integration
  - Celery task queue with tenant context
  - Unfold admin interface
  - Worker token authentication
  - Simple history audit trails

---

## License

This boilerplate is proprietary to the littpad platform. Usage is restricted to projects generated through the littpad platform.

---

## Quick Start Summary

```bash
# 1. Clone and setup
git clone <repo-url> && cd littpad-django-boil
python3.12 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 2. Configure .env file
cp .env.example .env  # Edit with your settings

# 3. Database setup
cd web
python manage.py migrate_schemas --shared

# 4. Create first tenant
python manage.py shell
>>> from clients.models import Client
>>> Client.objects.create(schema_name="admin", name="Admin")

# 5. Run server
python manage.py runserver

# 6. Access admin
# http://localhost:8000/admin/
```

---

**This documentation is maintained for the littpad platform. For questions or support, contact the littpad development team.**
