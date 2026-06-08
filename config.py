import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "doencas-guarapuava-2026-secret")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{os.path.join(BASE_DIR, 'doencas.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    AUTO_CREATE_TABLES = os.environ.get("AUTO_CREATE_TABLES", "false").lower() == "true"

    # LDAP / Active Directory Guarapuava
    LDAP_HOST = os.environ.get("LDAP_HOST", "ldap://10.0.0.200")
    LDAP_PORT = int(os.environ.get("LDAP_PORT", 389))
    LDAP_BASE_DN = os.environ.get("LDAP_BASE_DN", "DC=guarapuava,DC=pr,DC=gov,DC=br")
    LDAP_BIND_USER = os.environ.get("LDAP_BIND_USER", "")
    LDAP_BIND_PASSWORD = os.environ.get("LDAP_BIND_PASSWORD", "")
    LDAP_USER_SEARCH_FILTER = os.environ.get("LDAP_USER_SEARCH_FILTER", "(sAMAccountName={username})")
    LDAP_USE_SSL = os.environ.get("LDAP_USE_SSL", "false").lower() == "true"
    LDAP_ENABLED = os.environ.get("LDAP_ENABLED", "true").lower() == "true"
    LDAP_DOMAIN = os.environ.get("LDAP_DOMAIN", "guarapuava.pr.gov.br")

    # Grupos AD (deixe em branco para tratar todos como agente)
    LDAP_ADMIN_GROUP = os.environ.get("LDAP_ADMIN_GROUP", "")
    LDAP_AGENTE_GROUP = os.environ.get("LDAP_AGENTE_GROUP", "")

    # Upload
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
