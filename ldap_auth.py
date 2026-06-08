"""Autenticação via Active Directory / LDAP com fallback para usuário local."""
import ldap
from flask import current_app
from models import db, Usuario
from datetime import datetime


def _conn(host: str, port: int) -> ldap.ldapobject.LDAPObject:
    """Cria uma conexão LDAP configurada."""
    uri = f"{host}" if host.startswith("ldap") else f"ldap://{host}"
    c = ldap.initialize(uri)
    c.set_option(ldap.OPT_NETWORK_TIMEOUT, 5)
    c.set_option(ldap.OPT_TIMEOUT, 5)
    c.set_option(ldap.OPT_REFERRALS, 0)   # importante para AD
    c.protocol_version = ldap.VERSION3
    return c


def autenticar_ldap(username: str, password: str) -> dict | None:
    """
    Autentica via Active Directory.
    Estratégia:
      1. Bind com conta de serviço para buscar o DN real do usuário.
      2. Rebind com DN encontrado + senha do usuário para validar.
    Suporta login por sAMAccountName (ex: joao.silva) ou UPN completo.
    Retorna dict com dados do usuário ou None em caso de falha.
    """
    cfg = current_app.config
    if not cfg.get("LDAP_ENABLED"):
        return None

    host          = cfg["LDAP_HOST"]
    port          = int(cfg.get("LDAP_PORT", 389))
    base_dn       = cfg["LDAP_BASE_DN"]
    bind_user     = cfg["LDAP_BIND_USER"]
    bind_password = cfg["LDAP_BIND_PASSWORD"]
    domain        = cfg.get("LDAP_DOMAIN", "")

    # Filtro: suporta sAMAccountName ou UPN
    raw_filter = cfg.get("LDAP_USER_SEARCH_FILTER", "(sAMAccountName={username})")
    # Usa apenas a parte antes do @ caso o usuário tenha digitado o UPN completo
    sam = username.split("@")[0]
    search_filter = raw_filter.format(username=sam)

    try:
        # ── 1. Bind de serviço ────────────────────────────────
        conn = _conn(host, port)
        if cfg.get("LDAP_USE_SSL"):
            conn.start_tls_s()
        conn.simple_bind_s(bind_user, bind_password)

        result = conn.search_s(
            base_dn,
            ldap.SCOPE_SUBTREE,
            search_filter,
            ["distinguishedName", "displayName", "mail",
             "sAMAccountName", "memberOf", "userAccountControl"]
        )

        if not result:
            conn.unbind_s()
            current_app.logger.warning(f"LDAP: usuário '{sam}' não encontrado.")
            return None

        # Filtra entradas de referral do AD (DN None)
        result = [(dn, attrs) for dn, attrs in result if dn is not None]
        if not result:
            conn.unbind_s()
            current_app.logger.warning(f"LDAP: usuário '{sam}' não encontrado (apenas referrals).")
            return None

        user_dn_found, user_attrs = result[0]
        conn.unbind_s()

        # Verifica se a conta está ativa (userAccountControl bit 2 = desabilitada)
        uac = user_attrs.get("userAccountControl", [b"512"])[0]
        if isinstance(uac, bytes):
            uac = int(uac.decode())
        if uac & 2:  # conta desabilitada no AD
            current_app.logger.warning(f"LDAP: conta '{sam}' desabilitada no AD.")
            return None

        # ── 2. Rebind com senha do usuário ────────────────────
        # Tenta UPN (mais seguro no AD) e cai para DN se falhar
        upn = f"{sam}@{domain}" if domain else user_dn_found
        user_conn = _conn(host, port)
        if cfg.get("LDAP_USE_SSL"):
            user_conn.start_tls_s()
        user_conn.simple_bind_s(upn, password)
        user_conn.unbind_s()

        # ── 3. Extrai atributos ───────────────────────────────
        def _str(val, fallback=""):
            if not val:
                return fallback
            v = val[0]
            return v.decode("utf-8", errors="replace") if isinstance(v, bytes) else str(v)

        member_of = [
            (g.decode("utf-8", errors="replace") if isinstance(g, bytes) else g)
            for g in user_attrs.get("memberOf", [])
        ]

        admin_group = cfg.get("LDAP_ADMIN_GROUP", "")
        # Comparação case-insensitive dos DNs de grupo
        perfil = "admin" if any(
            admin_group.lower() == g.lower() for g in member_of
        ) else "agente"

        return {
            "username": sam,
            "nome_completo": _str(user_attrs.get("displayName"), sam),
            "email": _str(user_attrs.get("mail")),
            "perfil": perfil,
        }

    except ldap.INVALID_CREDENTIALS:
        current_app.logger.info(f"LDAP: credenciais inválidas para '{sam}'.")
        return None
    except ldap.SERVER_DOWN:
        current_app.logger.warning("LDAP: servidor indisponível (10.0.0.200) — usando fallback local.")
        return None
    except ldap.NO_SUCH_OBJECT:
        current_app.logger.warning(f"LDAP: base DN não encontrado para '{sam}'.")
        return None
    except Exception as e:
        current_app.logger.error(f"LDAP erro inesperado: {type(e).__name__}: {e}")
        return None

    except ldap.INVALID_CREDENTIALS:
        return None
    except ldap.SERVER_DOWN:
        current_app.logger.warning("LDAP indisponível — tentando autenticação offline.")
        return None
    except Exception as e:
        current_app.logger.error(f"Erro LDAP: {e}")
        return None


def obter_ou_criar_usuario(dados_ldap: dict) -> Usuario:
    """Cria ou atualiza o usuário local a partir dos dados LDAP."""
    # Normaliza sempre para minúsculas — evita duplicatas por diferença de capitalização
    username_norm = dados_ldap["username"].lower()

    # Busca case-insensitive para absorver registros importados com maiúsculas
    usuario = Usuario.query.filter(
        db.func.lower(Usuario.username) == username_norm
    ).first()

    if not usuario:
        usuario = Usuario(
            username=username_norm,
            nome_completo=dados_ldap["nome_completo"],
            email=dados_ldap["email"],
            perfil=dados_ldap["perfil"],
        )
        db.session.add(usuario)
    else:
        # Corrige o username para minúsculas se estava com capitalização diferente
        usuario.username      = username_norm
        usuario.nome_completo = dados_ldap["nome_completo"]
        usuario.email         = dados_ldap["email"]
        # NÃO sobrescreve o perfil — respeita o perfil definido manualmente no sistema

    usuario.ultimo_acesso = datetime.utcnow()
    db.session.commit()
    return usuario
