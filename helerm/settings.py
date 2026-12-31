"""
Django settings for helerm project.
"""

import logging
import os
import subprocess

import environ
import sentry_sdk
from corsheaders.defaults import default_headers
from django.utils.translation import gettext_lazy as _
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.types import SamplingContext

from helerm import auditlog_settings

CONFIG_FILE_NAME = "config_dev.env"

# This will get default settings, as Django has not yet initialized
# logging when importing this file
logger = logging.getLogger(__name__)


def get_git_revision_hash() -> str:
    """
    Retrieve the git hash for the underlying git repository or die trying

    We need a way to retrieve git revision hash for sentry reports
    I assume that if we have a git repository available we will
    have git-the-comamand as well
    """
    try:
        # We are not interested in gits complaints
        git_hash = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL, encoding="utf8"
        )
    # ie. "git" was not found
    # should we return a more generic meta hash here?
    # like "undefined"?
    except FileNotFoundError:
        git_hash = "git_not_available"
    except subprocess.CalledProcessError:
        # Ditto
        git_hash = "no_repository"
    return git_hash.rstrip()


root = environ.Path(__file__) - 2  # two levels back in hierarchy
env = environ.Env(
    DEBUG=(bool, False),
    DJANGO_LOG_LEVEL=(str, "INFO"),
    CONN_MAX_AGE=(int, 0),
    DATABASE_URL=(str, "postgres:///helerm"),
    DATABASE_PASSWORD=(str, ""),
    SERVICENOW_URL=(str, ""),
    SERVICENOW_USERNAME=(str, ""),
    SERVICENOW_PASSWORD=(str, ""),
    HEL_SITE_TYPE=(str, "dev"),
    TOKEN_AUTH_ACCEPTED_AUDIENCE=(str, ""),
    TOKEN_AUTH_SHARED_SECRET=(str, ""),
    SECRET_KEY=(str, ""),
    ALLOWED_HOSTS=(list, []),
    ADMINS=(list, []),
    SECURE_PROXY_SSL_HEADER=(tuple, None),
    MEDIA_ROOT=(environ.Path(), root("media")),
    STATIC_ROOT=(environ.Path(), root("static")),
    MEDIA_URL=(str, "/media/"),
    STATIC_URL=(str, "/static/"),
    TRUST_X_FORWARDED_HOST=(bool, False),
    CSRF_TRUSTED_ORIGINS=(list, []),
    SENTRY_DSN=(str, ""),
    SENTRY_ENVIRONMENT=(str, "local"),
    SENTRY_PROFILE_SESSION_SAMPLE_RATE=(float, None),
    SENTRY_RELEASE=(str, None),
    SENTRY_TRACES_SAMPLE_RATE=(float, None),
    SENTRY_TRACES_IGNORE_PATHS=(list, ["/healthz", "/readiness"]),
    COOKIE_SECURE=(bool, True),
    COOKIE_PREFIX=(str, "helerm"),
    PATH_PREFIX=(str, "/"),
    INTERNAL_IPS=(list, []),
    HELERM_JHS191_EXPORT_DESCRIPTION=(str, "exported from undefined environment"),
    HELERM_JHS191_EXPORT_VALIDATION_ENABLED=(bool, True),
    HELUSERS_BACK_CHANNEL_LOGOUT_ENABLED=(bool, True),
    HELUSERS_PASSWORD_LOGIN_DISABLED=(bool, False),
    ELASTICSEARCH_HOST=(str, "http://helerm_elasticsearch:9200"),
    ELASTICSEARCH_USERNAME=(str, ""),
    ELASTICSEARCH_PASSWORD=(str, ""),
    ELASTICSEARCH_ANALYZER_MODE=(str, "probe"),
    SOCIAL_AUTH_TUNNISTAMO_KEY=(str, ""),
    SOCIAL_AUTH_TUNNISTAMO_SECRET=(str, ""),
    SOCIAL_AUTH_TUNNISTAMO_OIDC_ENDPOINT=(str, "https://api.hel.fi/sso/openid"),
    SOCIAL_AUTH_REDIRECT_IS_HTTPS=(bool, False),
    OIDC_API_TOKEN_AUTH_AUDIENCE=(list, [""]),
    OIDC_API_TOKEN_AUTH_ISSUER=(list, ["https://api.hel.fi/sso"]),
    OIDC_API_AUTHORIZATION_FIELD=(list, ["https://api.hel.fi/auth"]),
    OIDC_REQUIRE_API_SCOPE_FOR_AUTHENTICATION=(bool, False),
    # Resilient logger config
    AUDIT_LOG_ENV=(str, ""),
    AUDIT_LOG_ES_URL=(str, ""),
    AUDIT_LOG_ES_INDEX=(str, ""),
    AUDIT_LOG_ES_USERNAME=(str, ""),
    AUDIT_LOG_ES_PASSWORD=(str, ""),
)

# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
BASE_DIR = root()

# Helsinki specific setting specifying whether the site
# is in ('dev','test' or 'production'). Only sets the background
# color in admin for HelERM
SITE_TYPE = env("HEL_SITE_TYPE")

# Django environ has a nasty habit of complanining at level
# WARN about env file not being preset. Here we pre-empt it.
env_file_path = os.path.join(BASE_DIR, CONFIG_FILE_NAME)
if os.path.exists(env_file_path):
    # Logging configuration is not available at this point
    print(f"Reading config from {env_file_path}")  # noqa: T201
    environ.Env.read_env(env_file_path)

SERVICENOW_URL = env("SERVICENOW_URL")
SERVICENOW_USERNAME = env("SERVICENOW_USERNAME")
SERVICENOW_PASSWORD = env("SERVICENOW_PASSWORD")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = env("DEBUG")

ALLOWED_HOSTS = env("ALLOWED_HOSTS")
ADMINS = env("ADMINS")

INTERNAL_IPS = env("INTERNAL_IPS", default=(["127.0.0.1"] if DEBUG else []))

# Application definition

INSTALLED_APPS = [
    "helusers.apps.HelusersConfig",
    "helusers.apps.HelusersAdminConfig",
    "django.contrib.postgres",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "rest_framework",
    "corsheaders",
    "social_django",
    "adminsortable2",
    "django_filters",
    "django_elasticsearch_dsl",
    "django_elasticsearch_dsl_drf",
    "django_admin_json_editor",
    "metarecord",
    "search_indices",
    "users",
    "helsinki_health_endpoints",
    "logger_extra",
    "auditlog",
    "auditlog_extra",
    "resilient_logger",
    "helerm",
]

# Django helsinki health endpoitns
SENTRY_RELEASE = env.str("SENTRY_RELEASE")

SENTRY_TRACES_SAMPLE_RATE = env.float("SENTRY_TRACES_SAMPLE_RATE")
SENTRY_TRACES_IGNORE_PATHS = env("SENTRY_TRACES_IGNORE_PATHS")


def sentry_traces_sampler(sampling_context: SamplingContext) -> float:
    # Respect parent sampling decision if one exists. Recommended by Sentry.
    if (parent_sampled := sampling_context.get("parent_sampled")) is not None:
        return float(parent_sampled)

    # Exclude health check endpoints from tracing
    path = sampling_context.get("wsgi_environ", {}).get("PATH_INFO", "")
    if path.rstrip("/") in SENTRY_TRACES_IGNORE_PATHS:
        return 0

    # Use configured sample rate for all other requests
    return SENTRY_TRACES_SAMPLE_RATE or 0


if env("SENTRY_DSN"):
    sentry_sdk.init(
        dsn=env.str("SENTRY_DSN"),
        environment=env.str("SENTRY_ENVIRONMENT"),
        release=SENTRY_RELEASE,
        integrations=[DjangoIntegration()],
        traces_sampler=sentry_traces_sampler,
        profile_session_sample_rate=env.str("SENTRY_PROFILE_SESSION_SAMPLE_RATE"),
        profile_lifecycle="trace",
    )


MIDDLEWARE = [
    "logger_extra.middleware.XRequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "auditlog_extra.middleware.AuditlogMiddleware",
]

ROOT_URLCONF = "helerm.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "helerm.wsgi.application"

DATABASES = {"default": env.db()}

# Persistent connections
# https://docs.djangoproject.com/en/3.1/ref/settings/#conn-max-age
DATABASES["default"]["CONN_MAX_AGE"] = env("CONN_MAX_AGE")

if env("DATABASE_PASSWORD"):
    DATABASES["default"]["PASSWORD"] = env("DATABASE_PASSWORD")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "context": {
            "()": "logger_extra.filter.LoggerContextFilter",
        }
    },
    "formatters": {
        "json": {
            "()": "logger_extra.formatter.JSONFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["context"],
        },
    },
    "loggers": {
        "": {
            "handlers": ["console"],
            "level": os.getenv("DJANGO_LOG_LEVEL", "INFO"),
        },
        "django": {
            "handlers": ["console"],
            "level": os.getenv("DJANGO_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
        "django.server": {
            "handlers": ["console"],
            "level": os.getenv("DJANGO_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
        # Special configuration for elasticsearch, as INFO level prints
        # out every single call to elasticsearch
        "elasticsearch": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}

RESILIENT_LOGGER = {
    "origin": "tiedonohjaus-api",
    "environment": env("AUDIT_LOG_ENV"),
    "sources": [
        {"class": "resilient_logger.sources.DjangoAuditLogSource"},
    ],
    "targets": [
        {
            "class": "resilient_logger.targets.ElasticsearchLogTarget",
            "es_url": env("AUDIT_LOG_ES_URL"),
            "es_username": env("AUDIT_LOG_ES_USERNAME"),
            "es_password": env("AUDIT_LOG_ES_PASSWORD"),
            "es_index": env("AUDIT_LOG_ES_INDEX"),
            "es_compress": False,
            "required": True,
        }
    ],
    "batch_limit": 5000,
    "chunk_size": 500,
    "submit_unsent_entries": True,
    "clear_sent_entries": True,
    "actor_resolver": (
        "logger_extra.extras.resilient_logger.resolve_actor_with_masked_email"
    ),
}
# Patch django-auditlog to include less PII when an instance is stringified.
RESILIENT_LOGGER_PATCH_DJANGO_AUDITLOG = True

# Load auditlog settings
AUDITLOG_INCLUDE_ALL_MODELS = auditlog_settings.AUDITLOG_INCLUDE_ALL_MODELS
AUDITLOG_DISABLE_REMOTE_ADDR = auditlog_settings.AUDITLOG_DISABLE_REMOTE_ADDR
AUDITLOG_DISABLE_ON_RAW_SAVE = auditlog_settings.AUDITLOG_DISABLE_ON_RAW_SAVE
AUDITLOG_EXCLUDE_TRACKING_MODELS = auditlog_settings.AUDITLOG_EXCLUDE_TRACKING_MODELS
AUDITLOG_INCLUDE_TRACKING_MODELS = auditlog_settings.AUDITLOG_INCLUDE_TRACKING_MODELS
AUDITLOG_MASK_CALLABLE = auditlog_settings.AUDITLOG_MASK_CALLABLE

# Password validation
# https://docs.djangoproject.com/en/1.9/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",  # noqa: E501
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/1.9/topics/i18n/

LANGUAGE_CODE = "en"

LANGUAGES = (
    ("fi", _("Finnish")),
    ("en", _("English")),
)

TIME_ZONE = "Europe/Helsinki"

USE_I18N = True

USE_TZ = True

LOCALE_PATHS = (os.path.join(BASE_DIR, "locale"),)


STATIC_URL = env("STATIC_URL")
MEDIA_URL = env("MEDIA_URL")
STATIC_ROOT = env("STATIC_ROOT")
MEDIA_ROOT = env("MEDIA_ROOT")

# Whether to trust X-Forwarded-Host headers for all purposes
# where Django would need to make use of its own hostname
# fe. generating absolute URLs pointing to itself
# Most often used in reverse proxy setups
USE_X_FORWARDED_HOST = env("TRUST_X_FORWARDED_HOST")

# HelERM is a very public API
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOW_HEADERS = (
    *default_headers,
    "baggage",
    "sentry-trace",
)

CSRF_COOKIE_NAME = "{}-csrftoken".format(env("COOKIE_PREFIX"))
CSRF_COOKIE_PATH = env("PATH_PREFIX")
CSRF_COOKIE_SECURE = env("COOKIE_SECURE")
SESSION_COOKIE_NAME = "{}-sessionid".format(env("COOKIE_PREFIX"))
SESSION_COOKIE_PATH = env("PATH_PREFIX")
SESSION_COOKIE_SECURE = env("COOKIE_SECURE")
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")

AUTH_USER_MODEL = "users.User"

AUTHENTICATION_BACKENDS = (
    "helusers.auth.HelusersModelBackend",
    "helusers.tunnistamo_oidc.TunnistamoOIDCAuth",
)

LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"
ACCOUNT_LOGOUT_ON_GET = True

SITE_ID = 1

JWT_AUTH = {
    "JWT_PAYLOAD_GET_USER_ID_HANDLER": "helusers.jwt.get_user_id_from_payload_handler",
    "JWT_AUDIENCE": env("TOKEN_AUTH_ACCEPTED_AUDIENCE"),
    "JWT_SECRET_KEY": env("TOKEN_AUTH_SHARED_SECRET"),
}

# Used for descriptive comment in the headers of JHS191 XML export
XML_EXPORT_DESCRIPTION = env("HELERM_JHS191_EXPORT_DESCRIPTION")
XML_EXPORT_VALIDATION_ENABLED = env("HELERM_JHS191_EXPORT_VALIDATION_ENABLED")

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticatedOrReadOnly",
    ),
    "DEFAULT_AUTHENTICATION_CLASSES": ("helusers.oidc.ApiTokenAuthentication",),
    "DEFAULT_PAGINATION_CLASS": "metarecord.pagination.MetaRecordPagination",
    "DEFAULT_FILTER_BACKENDS": ("django_filters.rest_framework.DjangoFilterBackend",),
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    "DEFAULT_PARSER_CLASSES": (
        # Django REST framework's default parser settings
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
        # Parser settings for djangorestframework-xml
        "rest_framework_xml.parsers.XMLParser",
    ),
    "DEFAULT_RENDERER_CLASSES": (
        # Django REST framework's default renderer settings
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
        # Renderer settings for djangorestframework-xml
        "rest_framework_xml.renderers.XMLRenderer",
    ),
}

SESSION_SERIALIZER = "helusers.sessions.TunnistamoOIDCSerializer"

SOCIAL_AUTH_TUNNISTAMO_KEY = env("SOCIAL_AUTH_TUNNISTAMO_KEY")
SOCIAL_AUTH_TUNNISTAMO_SECRET = env("SOCIAL_AUTH_TUNNISTAMO_SECRET")
SOCIAL_AUTH_TUNNISTAMO_OIDC_ENDPOINT = env("SOCIAL_AUTH_TUNNISTAMO_OIDC_ENDPOINT")
SOCIAL_AUTH_REDIRECT_IS_HTTPS = env("SOCIAL_AUTH_REDIRECT_IS_HTTPS")

HELUSERS_BACK_CHANNEL_LOGOUT_ENABLED = env("HELUSERS_BACK_CHANNEL_LOGOUT_ENABLED")
HELUSERS_PASSWORD_LOGIN_DISABLED = env("HELUSERS_PASSWORD_LOGIN_DISABLED")

OIDC_API_TOKEN_AUTH = {
    # Audience that must be present in the token for the request to be
    # accepted. Value must be agreed between your SSO service and your
    # application instance. Essentially this allows your application to
    # know that the token in meant to be used with it.
    "AUDIENCE": env("OIDC_API_TOKEN_AUTH_AUDIENCE"),
    # Who we trust to sign the tokens. The library will request the
    # public signature keys from standard locations below this URL
    "ISSUER": env("OIDC_API_TOKEN_AUTH_ISSUER"),
    "API_AUTHORIZATION_FIELD": env("OIDC_API_AUTHORIZATION_FIELD"),
    "REQUIRE_API_SCOPE_FOR_AUTHENTICATION": env(
        "OIDC_REQUIRE_API_SCOPE_FOR_AUTHENTICATION"
    ),
}

# Elasticsearch configuration
ELASTICSEARCH_DSL = {
    "default": {
        "hosts": env("ELASTICSEARCH_HOST"),
        "basic_auth": (
            (
                env("ELASTICSEARCH_USERNAME"),
                env("ELASTICSEARCH_PASSWORD"),
            )
            if env("ELASTICSEARCH_USERNAME") and env("ELASTICSEARCH_PASSWORD")
            else None
        ),
    },
}

# Name of the Elasticsearch index
ELASTICSEARCH_INDEX_NAMES = {
    "search_indices.documents.action": "action",
    "search_indices.documents.function": "function",
    "search_indices.documents.classification": "classification",
    "search_indices.documents.phase": "phase",
    "search_indices.documents.record": "record",
}

# Which analyzer will be used by elasticsearch. Default is to check if raudikko
# plugin is available and use standard as a fallback. Probing can be skipped by setting
# a specific analyzer.
# Possible values are: probe, raudikko, standard
ELASTICSEARCH_ANALYZER_MODE = env("ELASTICSEARCH_ANALYZER_MODE")

JHS_XSD_PATH = os.path.join(BASE_DIR, "data", "Skeema_TOS_kooste_HKI_custom.xsd")


# Django SECRET_KEY setting, used for password reset links and such
SECRET_KEY = env("SECRET_KEY")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# local_settings.py is useful for overriding settings not available
# through environment and when developing new stuff
local_settings_path = os.path.join(BASE_DIR, "local_settings.py")
if os.path.exists(local_settings_path):
    with open(local_settings_path) as fp:
        code = compile(fp.read(), local_settings_path, "exec")
    exec(code, globals(), locals())
