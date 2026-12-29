import os
from dotenv import load_dotenv
load_dotenv()

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    DB = dict(host=os.getenv("DB_HOST", "127.0.0.1"), user=os.getenv("DB_USER"),
              password=os.getenv("DB_PASSWORD", ""), database=os.getenv("DB_NAME", "etd"))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "1") == "1"
    PERMANENT_SESSION_LIFETIME = 1800
    ALERT_THRESHOLD = float(os.getenv("ALERT_THRESHOLD", "50"))
    ANOMALY_THRESHOLD = float(os.getenv("ANOMALY_THRESHOLD", "0.5"))
    MAX_CONTENT_LENGTH = 60 * 1024 * 1024
