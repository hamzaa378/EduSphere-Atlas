import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-change-me")
DEBUG = os.getenv("DEBUG", "False").lower() == "true"
# Fail closed on a production startup with known development signing keys.
# Development installations continue to work with their current .env files.
if not DEBUG and SECRET_KEY in ('dev-only-change-me', '', 'django-insecure'):
    raise RuntimeError('Configure a unique DJANGO_SECRET_KEY before disabling DEBUG.')

ALLOWED_HOSTS = [
    x.strip()
    for x in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if x.strip()
]

INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
    "core",
    "accounts",
    "academics",
    "assignments",
    "attendance",
    "quiz",
    "materials",
    "announcements",
    "exams",
    "gpa",
    "reports",
    "administration",
    "insights",
    "collaboration",
    "learning",
    "grade_appeals",
    "academic_suite",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.operational_metrics.OperationalMetricsMiddleware",
    "core.security_headers.PrivateAPIResponseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "database.middleware.OracleRequestScopeMiddleware",
]

ROOT_URLCONF = "edusphere.urls"

TEMPLATES = []

WSGI_APPLICATION = "edusphere.wsgi.application"
ASGI_APPLICATION = "edusphere.asgi.application"

# EduSphere application data is accessed through Oracle ODBC/pyodbc.
# Django's ORM is deliberately not allowed to create or migrate the
# original 37 core tables, plus opt-in Phase 15 collaboration relations.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.dummy",
    }
}

LANGUAGE_CODE = "en-us"

# The Oracle schema uses TIMESTAMP without time zone and the project
# operates in India. Keep application-local timestamps consistent.
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = False

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = [
    x.strip()
    for x in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173"
    ).split(",")
    if x.strip()
]

REST_FRAMEWORK = {

    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.authentication.LMSJWTAuthentication",
    ],

    "DEFAULT_PERMISSION_CLASSES": [
        "accounts.permissions.IsAcademicPrincipal",
    ],

    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],

    "UNAUTHENTICATED_USER": None,
    # Do not trust client-controlled X-Forwarded-For in authentication throttles.
    # Configure trusted proxy handling separately for a real reverse proxy.
    "NUM_PROXIES": 0,
    "DEFAULT_THROTTLE_RATES": {
        "judge_exec": "120/hour",
        "judge_preflight": "30/hour",
    },

    "EXCEPTION_HANDLER":
        "core.exception_handler.edusphere_exception_handler",
}

ORACLE_SCHEMA = os.getenv("ORACLE_SCHEMA", "EDUSPHERE_OWNER").upper().strip()
if not ORACLE_SCHEMA.replace("_", "").isalnum():
    raise RuntimeError("ORACLE_SCHEMA must contain only letters, digits and underscores.")

JWT_SECRET = os.getenv("JWT_SECRET", SECRET_KEY)
if not DEBUG and JWT_SECRET in ('dev-only-change-me', '', 'django-insecure'):
    raise RuntimeError('Configure a unique JWT_SECRET for production.')
JWT_ACCESS_MINUTES = int(os.getenv("JWT_ACCESS_MINUTES", "30"))
JWT_REFRESH_DAYS = int(os.getenv("JWT_REFRESH_DAYS", "7"))
# ---------------------------------------
# Commit 3.5
# Application Logging Configuration
# ---------------------------------------

LOGGING = {

    "version": 1,

    "disable_existing_loggers": False,


    "handlers": {

        "console": {
            "class": "logging.StreamHandler",
        },

    },


    "root": {

        "handlers": [
            "console"
        ],

        "level": "INFO",

    },

}

# Enabled only after installing the isolated coding judge image.
# Deadline emails are disabled until an operator explicitly configures SMTP
# and schedules the opt-in-only daily management command.
EMAIL_BACKEND = os.getenv('EMAIL_BACKEND','django.core.mail.backends.console.EmailBackend')
EMAIL_HOST = os.getenv('EMAIL_HOST','localhost')
EMAIL_PORT = int(os.getenv('EMAIL_PORT','587'))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS','false').lower() == 'true'
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER','')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD','')
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL','')

QUIZ_JUDGE_ENABLED = os.getenv("QUIZ_JUDGE_ENABLED", "false").strip().lower() == "true"
QUIZ_JUDGE_ISOLATED_CASES = os.getenv("QUIZ_JUDGE_ISOLATED_CASES", "false").strip().lower() == "true"
QUIZ_JUDGE_ISOLATED_DATA_SCIENCE_CASES = os.getenv("QUIZ_JUDGE_ISOLATED_DATA_SCIENCE_CASES", "false").strip().lower() == "true"
QUIZ_JUDGE_STRUCTURED_ASSESSMENTS = os.getenv("QUIZ_JUDGE_STRUCTURED_ASSESSMENTS", "false").strip().lower() == "true"
QUIZ_JUDGE_REDIS_URL = os.getenv("QUIZ_JUDGE_REDIS_URL", "")
QUIZ_JUDGE_REDIS_NAMESPACE = os.getenv("QUIZ_JUDGE_REDIS_NAMESPACE", "edusphere:judge")
QUIZ_JUDGE_GLOBAL_CONCURRENCY = int(os.getenv("QUIZ_JUDGE_GLOBAL_CONCURRENCY", "4"))
QUIZ_JUDGE_IMAGE = os.getenv("QUIZ_JUDGE_IMAGE", "edusphere-quiz-judge:phase10")
# Optional, independently built DS image. Disabled unless the operator opts in.
QUIZ_JUDGE_DATA_SCIENCE_ENABLED = os.getenv("QUIZ_JUDGE_DATA_SCIENCE_ENABLED", "false").strip().lower() == "true"
QUIZ_JUDGE_DATA_SCIENCE_IMAGE = os.getenv("QUIZ_JUDGE_DATA_SCIENCE_IMAGE", "edusphere-quiz-judge:phase11-ds")

# Phase 13: opt-in teaching libraries. No client may select a Docker image or
# install arbitrary dependencies. Keep OFF until the image passes its smoke gate.
QUIZ_JUDGE_LIBRARIES_ENABLED = os.getenv("QUIZ_JUDGE_LIBRARIES_ENABLED", "false").strip().lower() == "true"
QUIZ_JUDGE_LIBRARIES_IMAGE = os.getenv("QUIZ_JUDGE_LIBRARIES_IMAGE", "edusphere-quiz-judge:phase1213-libs")

# Phase40: disabled by default; restart all workers after private configuration edits.
from academics.registration_config import parse_config as _parse_registration_config
EDU40_REGISTRATION_POLICIES = _parse_registration_config(os.getenv('EDU40_REGISTRATION_POLICIES_JSON', '{}'))

# Enable ONLY after Migration 27 owner verification. All old paths work on Migration 26.
EDU41_REGISTRATION_ENABLED = os.getenv("EDU41_REGISTRATION_ENABLED", "0") == "1"

# Phase43 opt-in: reject known same-semester scheduled-exam overlaps.
EDU43_STRICT_EXAM_CONFLICTS = os.getenv("EDU43_STRICT_EXAM_CONFLICTS", "0") == "1"

# Migration 28 academic extension; opt-in only after native verification.
EDU45_ACADEMIC_ENABLED = os.getenv("EDU45_ACADEMIC_ENABLED", "0") == "1"

# Migration 30: keep disabled until native migration verification.
EDU47_HOLDS_ENABLED = os.getenv("EDU47_HOLDS_ENABLED", "0") == "1"

# Explicit developer-only opt-in after isolated native transfer acceptance.
EDU65_TRANSFER_WRITES_ENABLED = os.getenv("EDU65_TRANSFER_WRITES_ENABLED", "0") == "1"

# Migration 31 candidate; disabled by default.
EDU67_PERSISTENCE_ENABLED = os.getenv("EDU67_PERSISTENCE_ENABLED", "0") == "1"

EDU69_INSTITUTIONAL_ENABLED = os.getenv("EDU69_INSTITUTIONAL_ENABLED", "0") == "1"

# Required UI/service capability after verified Migration33; database guards are always active.
EDU73_GRADE_GOVERNANCE_ENABLED = os.getenv("EDU73_GRADE_GOVERNANCE_ENABLED", "0") == "1"

# Migration34 activation (never automatically applies DDL).
EDU75_FINAL_WORKFLOWS_ENABLED = os.getenv("EDU75_FINAL_WORKFLOWS_ENABLED", "0") == "1"

# RC2-C opt-in authentication controls. Keep the existing staging defaults.
import json as _json
AUTH_REDIS_URL = os.getenv('AUTH_REDIS_URL','')
AUTH_REDIS_NAMESPACE = os.getenv('AUTH_REDIS_NAMESPACE','edusphere-auth')
ADMIN_MFA_REQUIRED = os.getenv('ADMIN_MFA_REQUIRED','false').lower() == 'true'
ADMIN_MFA_SECRETS = _json.loads(os.getenv('ADMIN_MFA_SECRETS_JSON','{}'))
if not isinstance(ADMIN_MFA_SECRETS,dict):raise RuntimeError('Invalid administrator MFA configuration.')
if ADMIN_MFA_REQUIRED and (not AUTH_REDIS_URL or not ADMIN_MFA_SECRETS):
    raise RuntimeError('Administrator MFA requires provisioned secrets and shared Redis.')
PRODUCTION_TLS_REQUIRED = os.getenv('PRODUCTION_TLS_REQUIRED','false').lower() == 'true'
if PRODUCTION_TLS_REQUIRED:
    if DEBUG or '*' in ALLOWED_HOSTS or not ALLOWED_HOSTS or len(SECRET_KEY)<32 or len(JWT_SECRET)<32 or SECRET_KEY==JWT_SECRET or any(key.startswith('REPLACE_') for key in (SECRET_KEY,JWT_SECRET)):
        raise RuntimeError('Production TLS requires explicit hosts, DEBUG=false and distinct strong signing keys.')
    if not AUTH_REDIS_URL or not ADMIN_MFA_REQUIRED:
        raise RuntimeError('Production TLS profile requires shared authentication admission and administrator MFA.')
    if not CORS_ALLOWED_ORIGINS or any(not x.startswith('https://') for x in CORS_ALLOWED_ORIGINS):
        raise RuntimeError('Production CORS origins must use HTTPS.')
    # Trust the scheme header only after ingress middleware checks the peer.
    MIDDLEWARE.insert(0,"core.production_ingress.ProductionIngressMiddleware")
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 31536000
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

DATA_UPLOAD_MAX_NUMBER_FILES = 1

# RC2-D supplemental single-host state and optional pre-storage scanner.
RC2D_LOCAL_STATE_PATH = os.getenv("RC2D_LOCAL_STATE_PATH", "")
RC2D_UPLOAD_SCANNER = os.getenv("RC2D_UPLOAD_SCANNER", "")
RC2D_UPLOAD_SCAN_REQUIRED = os.getenv("RC2D_UPLOAD_SCAN_REQUIRED", "false").lower()=="true"
JWT_ABSOLUTE_SESSION_DAYS = int(os.getenv("JWT_ABSOLUTE_SESSION_DAYS", "30"))
JWT_ADMIN_SESSION_DAYS = int(os.getenv("JWT_ADMIN_SESSION_DAYS", "1"))
if not 1 <= JWT_ADMIN_SESSION_DAYS <= JWT_ABSOLUTE_SESSION_DAYS <= 90:
    raise RuntimeError("Invalid absolute session lifetime policy.")

JWT_ADMIN_REAUTH_MINUTES = int(os.getenv("JWT_ADMIN_REAUTH_MINUTES", "0"))
if not 0 <= JWT_ADMIN_REAUTH_MINUTES <= 1440:raise RuntimeError("Invalid administrator reauthentication policy.")

RC2E_ASSIGNED_REVIEWS_ENABLED = os.getenv('RC2E_ASSIGNED_REVIEWS_ENABLED','false').lower()=='true'

# RC3-A candidate Oracle resource library. Never activate against Migration 34 alone.
RC3A_RESOURCE_LIBRARY_ENABLED = os.getenv('RC3A_RESOURCE_LIBRARY_ENABLED','false').lower()=='true'

# Candidate formative group contribution evidence; requires verified Oracle schema.
RC3B_GROUP_CONTRIBUTIONS_ENABLED = os.getenv('RC3B_GROUP_CONTRIBUTIONS_ENABLED','false').lower()=='true'

# Optional private single-host practice execution queue; no official grade writes.
RC3C_LAB_QUEUE_ENABLED = os.getenv('RC3C_LAB_QUEUE_ENABLED','false').lower()=='true'
RC3C_LAB_QUEUE_PATH = os.getenv('RC3C_LAB_QUEUE_PATH','')

# RC3-E supplemental saved discussions and Oracle practice review candidate.
RC3E_TOPIC_FOLLOWS_ENABLED = os.getenv('RC3E_TOPIC_FOLLOWS_ENABLED','false').lower()=='true'
RC3E_PRACTICE_REVIEW_ENABLED = os.getenv('RC3E_PRACTICE_REVIEW_ENABLED','false').lower()=='true'

# RC3-F candidate features. Migration 34 remains the default baseline.
RC3F_TEACHING_LIBRARY_ENABLED = os.getenv('RC3F_TEACHING_LIBRARY_ENABLED','false').lower()=='true'
RC3F_COURSE_SUPPORT_ENABLED = os.getenv('RC3F_COURSE_SUPPORT_ENABLED','false').lower()=='true'
RC3F_INSTITUTION_NAME = os.getenv('RC3F_INSTITUTION_NAME','')
# Configuration readiness only: no OIDC token acceptance or login flow.
RC3F_OIDC_ISSUER = os.getenv('RC3F_OIDC_ISSUER','')
RC3F_OIDC_CLIENT_ID = os.getenv('RC3F_OIDC_CLIENT_ID','')
