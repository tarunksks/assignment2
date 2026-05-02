import os
from datetime import timedelta


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{os.path.join(os.getcwd(), 'admin_portal.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Session settings
    REMEMBER_COOKIE_DURATION = timedelta(days=14)
    PERMANENT_SESSION_LIFETIME = timedelta(days=14)

    # Password reset
    RESET_PASSWORD_MAX_AGE_SECONDS = 3600
