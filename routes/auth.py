from flask import Blueprint, render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, login_required, current_user
from models import db, Usuario
from ldap_auth import autenticar_ldap, obter_ou_criar_usuario
from datetime import datetime
from werkzeug.security import check_password_hash, generate_password_hash

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/")
def index():
    if current_user.is_authenticated:
        if current_user.is_admin():
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("agente.dashboard"))
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("auth.index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Usuário e senha são obrigatórios.", "danger")
            return render_template("login.html")

        usuario = None

        # 1. Tenta LDAP
        dados_ldap = autenticar_ldap(username, password)
        if dados_ldap:
            usuario = obter_ou_criar_usuario(dados_ldap)

        # 2. Fallback: usuário local com senha hash (admin de emergência)
        if not usuario:
            local = Usuario.query.filter_by(username=username).first()
            if local and local.senha_hash and check_password_hash(local.senha_hash, password):
                usuario = local
                usuario.ultimo_acesso = datetime.now()
                db.session.commit()

        if not usuario:
            flash("Usuário ou senha inválidos.", "danger")
            return render_template("login.html")

        if not usuario.ativo:
            flash("Usuário desativado. Contate o administrador.", "warning")
            return render_template("login.html")

        login_user(usuario, remember=False)
        next_page = request.args.get("next")

        if usuario.is_admin():
            return redirect(next_page or url_for("admin.dashboard"))
        return redirect(next_page or url_for("agente.dashboard"))

    return render_template("login.html")


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Você saiu do sistema.", "info")
    return redirect(url_for("auth.login"))
