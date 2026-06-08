from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from functools import wraps
from models import db, Usuario, Paciente, FormularioHanseniase, AvaliacaoDoenca, LogSincronizacao, UnidadeSaude, Doenca, PlanoFormulario
from sqlalchemy import func
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
import re
import ldap as _ldap
import ldap.controls

admin_bp = Blueprint("admin", __name__)

# OID do Simple Paged Results Control (RFC 2696)
_PAGED_OID = "1.2.840.113556.1.4.319"


def _dn_to_domain(base_dn: str) -> str:
    """DC=guarapuava,DC=pr,DC=gov,DC=br → guarapuava.pr.gov.br"""
    dcs = re.findall(r"DC=([^,]+)", base_dn, re.I)
    return ".".join(dcs)


def _normalize_user(usuario: str, base_dn: str) -> str:
    """Se não contiver @ nem \\, converte para UPN: usuario@dominio."""
    if "@" in usuario or "\\" in usuario:
        return usuario
    domain = _dn_to_domain(base_dn)
    return f"{usuario}@{domain}" if domain else usuario


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            flash("Acesso restrito ao administrador.", "danger")
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


def superadmin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_superadmin():
            flash("Acesso restrito ao superadministrador.", "danger")
            return redirect(url_for("admin.dashboard"))
        return f(*args, **kwargs)
    return decorated


def full_admin_required(f):
    """Requer perfil admin ou superadmin. Coordenador não tem acesso."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_full_admin():
            flash("Acesso restrito ao administrador.", "danger")
            return redirect(url_for("admin.dashboard"))
        return f(*args, **kwargs)
    return decorated


@admin_bp.route("/")
@login_required
@admin_required
def dashboard():
    hoje = datetime.now().date()
    inicio_mes = hoje.replace(day=1)

    total_pacientes = Paciente.query.count()
    total_agentes = Usuario.query.filter_by(perfil="agente", ativo=True).count()
    total_formularios = FormularioHanseniase.query.count()
    pendentes = FormularioHanseniase.query.filter_by(status="pendente").count()
    altos = FormularioHanseniase.query.filter_by(nivel_suspeicao="alto").count()
    mes_atual = FormularioHanseniase.query.filter(
        FormularioHanseniase.criado_em >= inicio_mes
    ).count()

    ultimos = (FormularioHanseniase.query
               .order_by(FormularioHanseniase.criado_em.desc())
               .limit(10).all())

    return render_template(
        "admin/dashboard.html",
        total_pacientes=total_pacientes,
        total_agentes=total_agentes,
        total_formularios=total_formularios,
        pendentes=pendentes,
        altos=altos,
        mes_atual=mes_atual,
        ultimos=ultimos,
    )


@admin_bp.route("/pacientes")
@login_required
@admin_required
def pacientes():
    q = request.args.get("q", "")
    page = request.args.get("page", 1, type=int)
    query = Paciente.query
    if q:
        query = query.filter(
            db.or_(Paciente.nome.ilike(f"%{q}%"), Paciente.cpf.ilike(f"%{q}%"))
        )
    paginacao = query.order_by(Paciente.nome).paginate(page=page, per_page=20, error_out=False)
    return render_template("admin/pacientes.html", paginacao=paginacao, q=q)


@admin_bp.route("/pacientes/<int:pid>")
@login_required
@admin_required
def detalhe_paciente(pid):
    paciente = db.get_or_404(Paciente, pid)
    formularios = (FormularioHanseniase.query
                   .filter_by(paciente_id=pid)
                   .order_by(FormularioHanseniase.data_preenchimento.desc()).all())
    return render_template("admin/detalhe_paciente.html", paciente=paciente, formularios=formularios)


@admin_bp.route("/pacientes/<int:pid>/excluir", methods=["POST"])
@login_required
@superadmin_required
def excluir_paciente(pid):
    """Exclui paciente e todos os seus formulários/avaliações."""
    paciente = db.get_or_404(Paciente, pid)
    nome = paciente.nome
    FormularioHanseniase.query.filter_by(paciente_id=pid).delete(synchronize_session=False)
    AvaliacaoDoenca.query.filter_by(paciente_id=pid).delete(synchronize_session=False)
    db.session.delete(paciente)
    db.session.commit()
    flash(f"Paciente \"{nome}\" e todos os seus registros foram excluídos.", "success")
    return redirect(url_for("admin.pacientes"))


@admin_bp.route("/formularios/hanseniase/<int:fid>/excluir", methods=["POST"])
@login_required
@superadmin_required
def excluir_formulario_hanseniase(fid):
    """Exclui somente um formulário de hanseníase."""
    form = db.get_or_404(FormularioHanseniase, fid)
    pid = form.paciente_id
    db.session.delete(form)
    db.session.commit()
    flash("Formulário de hanseníase excluído.", "success")
    return redirect(url_for("admin.detalhe_paciente", pid=pid))


@admin_bp.route("/formularios/avaliacao/<int:aid>/excluir", methods=["POST"])
@login_required
@superadmin_required
def excluir_avaliacao(aid):
    """Exclui somente uma avaliação."""
    aval = db.get_or_404(AvaliacaoDoenca, aid)
    pid = aval.paciente_id
    db.session.delete(aval)
    db.session.commit()
    flash("Avaliação excluída.", "success")
    return redirect(url_for("admin.detalhe_paciente", pid=pid))


@admin_bp.route("/formularios/<int:fid>/imprimir")
@login_required
@admin_required
def imprimir_formulario(fid):
    """Admin visualiza/imprime/exporta PDF de um formulário."""
    form = db.get_or_404(FormularioHanseniase, fid)
    return render_template("agente/imprimir_hanseniase.html", form=form, admin_view=True)


@admin_bp.route("/formularios/<int:fid>/revisar", methods=["POST"])
@login_required
@admin_required
def revisar_formulario(fid):
    """Marca um formulário como revisado pelo admin."""
    form = db.get_or_404(FormularioHanseniase, fid)
    form.status = "revisado"
    db.session.commit()
    return redirect(request.referrer or url_for("admin.formularios"))


@admin_bp.route("/formularios")
@login_required
@admin_required
def formularios():
    suspeicao = request.args.get("suspeicao", "")
    status_f  = request.args.get("status", "")
    page = request.args.get("page", 1, type=int)
    query = FormularioHanseniase.query
    if suspeicao:
        query = query.filter_by(nivel_suspeicao=suspeicao)
    if status_f:
        query = query.filter_by(status=status_f)
    paginacao = (query.order_by(FormularioHanseniase.criado_em.desc())
                 .paginate(page=page, per_page=25, error_out=False))
    return render_template("admin/formularios.html", paginacao=paginacao,
                           suspeicao=suspeicao, status_f=status_f)


@admin_bp.route("/agentes")
@login_required
@superadmin_required
def agentes():
    lista = Usuario.query.filter_by(perfil="agente").order_by(Usuario.nome_completo).all()
    return render_template("admin/agentes.html", agentes=lista)


@admin_bp.route("/agentes/novo", methods=["GET", "POST"])
@login_required
@superadmin_required
def novo_agente():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        nome = request.form.get("nome_completo", "").strip()
        email = request.form.get("email", "").strip()
        unidade = request.form.get("unidade_saude", "").strip()
        senha = request.form.get("senha", "")

        if not username or not nome:
            flash("Username e nome são obrigatórios.", "danger")
            return render_template("admin/form_agente.html")

        if Usuario.query.filter_by(username=username).first():
            flash("Username já existe.", "danger")
            return render_template("admin/form_agente.html")

        ag = Usuario(
            username=username,
            nome_completo=nome,
            email=email,
            unidade_saude=unidade,
            perfil="agente",
        )
        if senha:
            ag.senha_hash = generate_password_hash(senha)
        db.session.add(ag)
        db.session.commit()
        flash("Agente criado com sucesso.", "success")
        return redirect(url_for("admin.agentes"))

    return render_template("admin/form_agente.html", agente=None)


@admin_bp.route("/agentes/<int:aid>/toggle")
@login_required
@superadmin_required
def toggle_agente(aid):
    ag = db.get_or_404(Usuario, aid)
    ag.ativo = not ag.ativo
    db.session.commit()
    flash(f"Agente {'ativado' if ag.ativo else 'desativado'}.", "success")
    return redirect(url_for("admin.agentes"))


# ─────────────────────────────────────────────────────────────
# Gerenciamento completo de usuários
# ─────────────────────────────────────────────────────────────

@admin_bp.route("/usuarios")
@login_required
@superadmin_required
def usuarios():
    q        = request.args.get("q", "").strip()
    perfil_f = request.args.get("perfil", "")
    status_f = request.args.get("status", "")
    unidade_f = request.args.get("unidade", "").strip()
    page     = request.args.get("page", 1, type=int)

    query = Usuario.query
    if q:
        query = query.filter(
            db.or_(
                Usuario.nome_completo.ilike(f"%{q}%"),
                Usuario.username.ilike(f"%{q}%"),
                Usuario.email.ilike(f"%{q}%"),
            )
        )
    if perfil_f:
        query = query.filter_by(perfil=perfil_f)
    if status_f == "ativo":
        query = query.filter_by(ativo=True)
    elif status_f == "inativo":
        query = query.filter_by(ativo=False)
    if unidade_f:
        query = query.filter(Usuario.unidade_saude.ilike(f"%{unidade_f}%"))

    # Lista de unidades distintas para o select
    unidades_disponiveis = (
        db.session.query(Usuario.unidade_saude)
        .filter(Usuario.unidade_saude.isnot(None), Usuario.unidade_saude != "")
        .distinct()
        .order_by(Usuario.unidade_saude)
        .all()
    )
    unidades_disponiveis = [r[0] for r in unidades_disponiveis]

    total = query.count()
    paginacao = query.order_by(Usuario.nome_completo).paginate(page=page, per_page=25, error_out=False)
    return render_template("admin/usuarios.html",
                           paginacao=paginacao,
                           q=q, perfil_f=perfil_f, status_f=status_f,
                           unidade_f=unidade_f,
                           unidades_disponiveis=unidades_disponiveis,
                           total=total)


@admin_bp.route("/usuarios/<int:uid>")
@login_required
@superadmin_required
def detalhe_usuario(uid):
    usuario = db.get_or_404(Usuario, uid)
    total_forms = FormularioHanseniase.query.filter_by(agente_id=uid).count()
    unidades = UnidadeSaude.query.filter_by(ativo=True).order_by(UnidadeSaude.nome).all()
    return render_template("admin/detalhe_usuario.html",
                           usuario=usuario, total_forms=total_forms, unidades=unidades)


@admin_bp.route("/usuarios/<int:uid>/editar", methods=["POST"])
@login_required
@superadmin_required
def editar_usuario(uid):
    usuario = db.get_or_404(Usuario, uid)
    usuario.nome_completo = request.form.get("nome_completo", "").strip() or usuario.nome_completo
    usuario.email         = request.form.get("email", "").strip()
    usuario.unidade_saude = request.form.get("unidade_saude", "").strip()
    novo_perfil = request.form.get("perfil", "")
    if novo_perfil in ("superadmin", "admin", "coordenador", "agente"):
        # Impede apenas que o superadmin rebaixe a própria conta
        if usuario.id == current_user.id and current_user.is_superadmin() and novo_perfil != "superadmin":
            flash("Não é possível rebaixar sua própria conta de superadministrador.", "danger")
        else:
            usuario.perfil = novo_perfil
    db.session.commit()
    flash("Usuário atualizado com sucesso.", "success")
    return redirect(url_for("admin.detalhe_usuario", uid=uid))


@admin_bp.route("/usuarios/<int:uid>/senha", methods=["POST"])
@login_required
@superadmin_required
def alterar_senha_usuario(uid):
    usuario = db.get_or_404(Usuario, uid)
    nova = request.form.get("nova_senha", "").strip()
    conf = request.form.get("conf_senha", "").strip()
    if len(nova) < 6:
        flash("A senha deve ter pelo menos 6 caracteres.", "danger")
        return redirect(url_for("admin.detalhe_usuario", uid=uid))
    if nova != conf:
        flash("As senhas não coincidem.", "danger")
        return redirect(url_for("admin.detalhe_usuario", uid=uid))
    usuario.senha_hash = generate_password_hash(nova)
    db.session.commit()
    flash(f"Senha do usuário {usuario.username} alterada com sucesso.", "success")
    return redirect(url_for("admin.detalhe_usuario", uid=uid))


@admin_bp.route("/usuarios/<int:uid>/toggle")
@login_required
@superadmin_required
def toggle_usuario(uid):
    usuario = db.get_or_404(Usuario, uid)
    if usuario.id == current_user.id:
        flash("Não é possível desativar sua própria conta.", "danger")
        return redirect(url_for("admin.usuarios"))
    usuario.ativo = not usuario.ativo
    db.session.commit()
    flash(f"Usuário {usuario.username} {'ativado' if usuario.ativo else 'desativado'}.", "success")
    return redirect(url_for("admin.usuarios"))


@admin_bp.route("/usuarios/<int:uid>/excluir", methods=["POST"])
@login_required
@superadmin_required
def excluir_usuario(uid):
    usuario = db.get_or_404(Usuario, uid)
    if usuario.id == current_user.id:
        flash("Não é possível excluir sua própria conta.", "danger")
        return redirect(url_for("admin.usuarios"))
    db.session.delete(usuario)
    db.session.commit()
    flash(f"Usuário {usuario.username} removido.", "success")
    return redirect(url_for("admin.usuarios"))


@admin_bp.route("/relatorios")
@login_required
@admin_required
def relatorios():
    # Por nível de suspeição
    por_nivel = (db.session.query(FormularioHanseniase.nivel_suspeicao, func.count())
                 .group_by(FormularioHanseniase.nivel_suspeicao).all())

    # Por mês (últimos 6 meses)
    seis_meses = datetime.now() - timedelta(days=180)
    por_mes = (db.session.query(
            func.strftime("%Y-%m", FormularioHanseniase.criado_em).label("mes"),
            func.count()
        ).filter(FormularioHanseniase.criado_em >= seis_meses)
        .group_by("mes").order_by("mes").all())

    # Mapa de calor — total e casos ALTO/MEDIO por unidade de saúde
    por_unidade_total = (db.session.query(
            FormularioHanseniase.unidade_saude_form,
            func.count().label("total")
        ).filter(FormularioHanseniase.unidade_saude_form.isnot(None),
                 FormularioHanseniase.unidade_saude_form != "")
        .group_by(FormularioHanseniase.unidade_saude_form)
        .order_by(func.count().desc())
        .all())

    por_unidade_alto = dict(
        db.session.query(
            FormularioHanseniase.unidade_saude_form,
            func.count()
        ).filter(FormularioHanseniase.nivel_suspeicao.in_(["alto", "medio"]),
                 FormularioHanseniase.unidade_saude_form.isnot(None),
                 FormularioHanseniase.unidade_saude_form != "")
        .group_by(FormularioHanseniase.unidade_saude_form)
        .all()
    )

    max_total = max((r.total for r in por_unidade_total), default=1)

    mapa_calor = [
        {
            "unidade": r.unidade_saude_form,
            "total": r.total,
            "alto_medio": por_unidade_alto.get(r.unidade_saude_form, 0),
            "pct": round(r.total / max_total * 100),
        }
        for r in por_unidade_total
    ]

    # Total geral
    total_forms = FormularioHanseniase.query.count()
    total_alto   = FormularioHanseniase.query.filter_by(nivel_suspeicao="alto").count()
    total_medio  = FormularioHanseniase.query.filter_by(nivel_suspeicao="medio").count()
    total_pacientes = Paciente.query.count()
    pendentes_rel = FormularioHanseniase.query.filter_by(status="pendente").count()

    return render_template("admin/relatorios.html",
                           por_nivel=por_nivel,
                           por_mes=por_mes,
                           mapa_calor=mapa_calor,
                           total_forms=total_forms,
                           total_alto=total_alto,
                           total_medio=total_medio,
                           total_pacientes=total_pacientes,
                           pendentes=pendentes_rel,
                           now=datetime.now())


# ─────────────────────────────────────────────────────────────
# Mapa de Calor Geográfico
# ─────────────────────────────────────────────────────────────

# Coordenadas dos postos/unidades de Guarapuava (lat, lng)
_COORDS_UNIDADES = {
    # ── ESFs urbanas ─────────────────────────────────────────────────────────
    "ESF TANCREDO NEVES":                               (-25.3886, -51.4683),
    "ESF JARDIM ARAUCARIA":                             (-25.3712, -51.4702),
    "ESF CONCORDIA":                                    (-25.3665, -51.4488),
    "ESF VILA CARLI":                                   (-25.4148, -51.4822),
    "ESF VILA COLIBRI":                                 (-25.4028, -51.4612),
    "ESF RIO DAS PEDRAS":                               (-25.3842, -51.5108),
    "ESF RESIDENCIAL 2000":                             (-25.3848, -51.4445),
    "ESF SAO CRISTOVAO":                                (-25.3960, -51.4835),
    "ESF MORRO ALTO":                                   (-25.4285, -51.4665),
    "ESF GUARA":                                        (-25.4010, -51.4495),
    "ESF BOQUEIRAO":                                    (-25.3778, -51.4948),
    "ESF XARQUINHO II":                                 (-25.4185, -51.4630),
    "ESF XARQUINHO":                                    (-25.4172, -51.4618),
    "ESF SANTANA":                                      (-25.3935, -51.4458),
    "ESF SANTA CRUZ":                                   (-25.4108, -51.4378),
    "ESF VILA BELA":                                    (-25.3990, -51.4760),
    "ESF ADAO KAMINSKI":                                (-25.3740, -51.4558),
    "ESF GUAIRACA":                                     (-25.3695, -51.4620),
    "ESF BONSUCESSO":                                   (-25.4060, -51.4520),
    "ESF PAZ E BEM":                                    (-25.4220, -51.4740),
    "ESF CENTRO GEORGE KARAM":                          (-25.3942, -51.4572),
    "ESF JARDIM DAS AMERICAS":                          (-25.3748, -51.4418),
    "ESF PARQUE DAS ARVORES":                           (-25.4102, -51.4368),
    "ESF PLANALTO":                                     (-25.4005, -51.4695),
    "ESF PRIMAVERA":                                    (-25.3882, -51.4318),
    "ESF RECANTO FELIZ":                                (-25.4155, -51.4535),
    "ESF SAO MIGUEL":                                   (-25.4348, -51.4830),
    "ESF VILA FEROZ":                                   (-25.3838, -51.4768),
    # ── ESFs rurais / distritos ───────────────────────────────────────────────
    "ESF ENTRE RIOS II":                                (-25.5068, -51.4540),
    "ESF ENTRE RIOS":                                   (-25.5040, -51.4498),
    "ESF JORDAO":                                       (-25.8780, -51.9610),
    "ESF PALMEIRINHA VOLANTE":                          (-25.5830, -51.5812),
    "ESF PALMEIRINHA":                                  (-25.5820, -51.5840),
    "ESF CAMPO VELHO":                                  (-25.5420, -51.4978),
    # ── Unidades especializadas / UPA ────────────────────────────────────────
    "CENTRO DE SAUDE DA MULHER":                        (-25.3942, -51.4572),
    "UNIDADE DE PRONTO ATENDIMENTO TRIANON":            (-25.4082, -51.4438),
    "UNIDADE DE PRONTO ATENDIMENTO PRIMAVERA":          (-25.3880, -51.4520),
    "UPA 24H BATEL":                                    (-25.3985, -51.4625),
    "AMBULATORIO MUNICIPAL PNEUMOLOGIA E DERMATOLOGIA SANITARIA": (-25.3962, -51.4582),
    "AMBULATORIO DE CURATIVOS ESPECIAIS GUARAPUAVA":    (-25.3958, -51.4576),
    "SAE SERVICO DE ATENDIMENTO ESPECIALIZADO":         (-25.3970, -51.4595),
    # ── CAPS ─────────────────────────────────────────────────────────────────
    "CAPS II GUARAPUAVA":                               (-25.3950, -51.4598),
    "CAPS AD GUARAPUAVA":                               (-25.3958, -51.4610),
    "CAPS AD III ADULTO CIS 5 REGIONAL DE SAUDE":       (-25.3972, -51.4628),
    "CAPS AD III INFANTO JUVENIL CIS 5 REGIONAL DE SAUDE": (-25.3968, -51.4622),
    # ── Apoio / Administrativo ────────────────────────────────────────────────
    "LABORATORIO MUNICIPAL GUARAPUAVA":                 (-25.3945, -51.4565),
    "SECRETARIA MUNICIPAL DE SAUDE VIGILANCIA EM SAUDE": (-25.3935, -51.4545),
    "CEO CENTRO DE ESPECIALIDADES ODONTOLOGICAS GPUAVA": (-25.3948, -51.4560),
    "MELHOR EM CASA GUARAPUAVA":                        (-25.3952, -51.4558),
}

@admin_bp.route("/mapa-calor")
@login_required
@admin_required
def mapa_calor():
    return render_template("admin/mapa_calor.html")


@admin_bp.route("/mapa-calor/dados")
@login_required
@admin_required
def mapa_calor_dados():
    """Retorna JSON com contagens por unidade para o mapa Leaflet."""
    from models import UnidadeSaude

    # Contagens por unidade
    por_unidade = dict(
        db.session.query(
            FormularioHanseniase.unidade_saude_form,
            func.count()
        ).filter(FormularioHanseniase.unidade_saude_form.isnot(None),
                 FormularioHanseniase.unidade_saude_form != "")
        .group_by(FormularioHanseniase.unidade_saude_form)
        .all()
    )
    por_alto = dict(
        db.session.query(
            FormularioHanseniase.unidade_saude_form,
            func.count()
        ).filter(FormularioHanseniase.nivel_suspeicao == "alto",
                 FormularioHanseniase.unidade_saude_form.isnot(None))
        .group_by(FormularioHanseniase.unidade_saude_form).all()
    )
    por_medio = dict(
        db.session.query(
            FormularioHanseniase.unidade_saude_form,
            func.count()
        ).filter(FormularioHanseniase.nivel_suspeicao == "medio",
                 FormularioHanseniase.unidade_saude_form.isnot(None))
        .group_by(FormularioHanseniase.unidade_saude_form).all()
    )
    por_baixo = dict(
        db.session.query(
            FormularioHanseniase.unidade_saude_form,
            func.count()
        ).filter(FormularioHanseniase.nivel_suspeicao == "baixo",
                 FormularioHanseniase.unidade_saude_form.isnot(None))
        .group_by(FormularioHanseniase.unidade_saude_form).all()
    )

    # Todas unidades cadastradas
    unidades_db = UnidadeSaude.query.filter_by(ativo=True).order_by(UnidadeSaude.nome).all()

    features = []

    for u in unidades_db:
        # Primeiro: coordenada definida pelo admin no banco
        if u.latitude and u.longitude:
            coords = (u.latitude, u.longitude)
        else:
            # Fallback: dicionário hardcoded enquanto unidade ainda não foi georreferenciada
            coords = _COORDS_UNIDADES.get(u.nome.strip().upper().replace("  ", " "))
            if not coords:
                coords = next(
                    (v for k, v in _COORDS_UNIDADES.items() if k in u.nome.upper() or u.nome.upper() in k),
                    None
                )
        if not coords:
            continue

        total = por_unidade.get(u.nome, 0)
        alto  = por_alto.get(u.nome, 0)
        medio = por_medio.get(u.nome, 0)
        baixo = por_baixo.get(u.nome, 0)

        # Intensidade do calor: peso maior para casos altos
        intensidade = alto * 3 + medio * 2 + baixo * 1

        features.append({
            "nome":       u.nome,
            "lat":        coords[0],
            "lng":        coords[1],
            "total":      total,
            "alto":       alto,
            "medio":      medio,
            "baixo":      baixo,
            "intensidade": intensidade,
        })

    # Normaliza pelo valor máximo (unidade mais intensa = 1.0)
    max_int = max((f["intensidade"] for f in features), default=1)
    if max_int < 1:
        max_int = 1

    heat_points = [
        [f["lat"], f["lng"], f["intensidade"] / max_int]
        for f in features if f["intensidade"] > 0
    ]

    return jsonify({"unidades": features, "heat": heat_points})


@admin_bp.route("/sincronizacoes")
@login_required
@full_admin_required
def sincronizacoes():
    logs = (LogSincronizacao.query
            .order_by(LogSincronizacao.data_hora.desc())
            .limit(100).all())
    return render_template("admin/sincronizacoes.html", logs=logs)


# ─────────────────────────────────────────────────────────────
# Unidades de Saúde
# ─────────────────────────────────────────────────────────────

@admin_bp.route("/unidades")
@login_required
@full_admin_required
def unidades():
    q        = request.args.get("q", "").strip()
    status_f = request.args.get("status", "")
    page     = request.args.get("page", 1, type=int)

    query = UnidadeSaude.query
    if q:
        query = query.filter(
            db.or_(
                UnidadeSaude.nome.ilike(f"%{q}%"),
                UnidadeSaude.cnes.ilike(f"%{q}%"),
                UnidadeSaude.gestora.ilike(f"%{q}%"),
            )
        )
    if status_f == "ativo":
        query = query.filter_by(ativo=True)
    elif status_f == "inativo":
        query = query.filter_by(ativo=False)

    total     = query.count()
    paginacao = query.order_by(UnidadeSaude.nome).paginate(page=page, per_page=25, error_out=False)
    return render_template("admin/unidades.html",
                           paginacao=paginacao, q=q, status_f=status_f, total=total)


@admin_bp.route("/unidades/nova", methods=["GET", "POST"])
@login_required
@superadmin_required
def nova_unidade():
    if request.method == "POST":
        cnes    = request.form.get("cnes", "").strip()
        nome    = request.form.get("nome", "").strip()
        gestora = request.form.get("gestora", "").strip()
        lat_str = request.form.get("latitude", "").strip()
        lng_str = request.form.get("longitude", "").strip()
        if not cnes or not nome:
            flash("CNES e nome são obrigatórios.", "danger")
            return render_template("admin/form_unidade.html", unidade=None)
        if UnidadeSaude.query.filter_by(cnes=cnes).first():
            flash("Já existe uma unidade com este CNES.", "danger")
            return render_template("admin/form_unidade.html", unidade=None)
        lat = float(lat_str) if lat_str else None
        lng = float(lng_str) if lng_str else None
        db.session.add(UnidadeSaude(cnes=cnes, nome=nome, gestora=gestora, latitude=lat, longitude=lng))
        db.session.commit()
        flash("Unidade criada com sucesso.", "success")
        return redirect(url_for("admin.unidades"))
    return render_template("admin/form_unidade.html", unidade=None)


@admin_bp.route("/unidades/<int:uid>/editar", methods=["GET", "POST"])
@login_required
@superadmin_required
def editar_unidade(uid):
    unidade = db.get_or_404(UnidadeSaude, uid)
    if request.method == "POST":
        unidade.nome    = request.form.get("nome", "").strip() or unidade.nome
        unidade.gestora = request.form.get("gestora", "").strip()
        lat_str = request.form.get("latitude", "").strip()
        lng_str = request.form.get("longitude", "").strip()
        unidade.latitude  = float(lat_str) if lat_str else None
        unidade.longitude = float(lng_str) if lng_str else None
        db.session.commit()
        flash("Unidade atualizada.", "success")
        return redirect(url_for("admin.unidades"))
    return render_template("admin/form_unidade.html", unidade=unidade)


@admin_bp.route("/unidades/<int:uid>/toggle")
@login_required
@superadmin_required
def toggle_unidade(uid):
    unidade = db.get_or_404(UnidadeSaude, uid)
    unidade.ativo = not unidade.ativo
    db.session.commit()
    flash(f"Unidade {'ativada' if unidade.ativo else 'desativada'}.", "success")
    return redirect(url_for("admin.unidades"))


@admin_bp.route("/unidades/api")
@login_required
def api_unidades():
    """Retorna lista de unidades ativas em JSON para autocomplete."""
    q = request.args.get("q", "").strip()
    query = UnidadeSaude.query.filter_by(ativo=True)
    if q:
        query = query.filter(UnidadeSaude.nome.ilike(f"%{q}%"))
    itens = query.order_by(UnidadeSaude.nome).limit(50).all()
    return jsonify([{"id": u.id, "nome": u.nome, "cnes": u.cnes} for u in itens])


# ─────────────────────────────────────────────────────────────
# Doenças
# ─────────────────────────────────────────────────────────────

@admin_bp.route("/doencas")
@login_required
@full_admin_required
def doencas():
    q        = request.args.get("q", "").strip()
    status_f = request.args.get("status", "")
    page     = request.args.get("page", 1, type=int)

    query = Doenca.query
    if q:
        query = query.filter(
            db.or_(Doenca.nome.ilike(f"%{q}%"), Doenca.codigo.ilike(f"%{q}%"))
        )
    if status_f == "ativo":
        query = query.filter_by(ativo=True)
    elif status_f == "inativo":
        query = query.filter_by(ativo=False)

    total     = query.count()
    paginacao = query.order_by(Doenca.nome).paginate(page=page, per_page=25, error_out=False)
    return render_template("admin/doencas.html",
                           paginacao=paginacao, q=q, status_f=status_f, total=total)


@admin_bp.route("/doencas/nova", methods=["GET", "POST"])
@login_required
@superadmin_required
def nova_doenca():
    if request.method == "POST":
        nome    = request.form.get("nome", "").strip()
        codigo  = request.form.get("codigo", "").strip().lower()
        descr   = request.form.get("descricao", "").strip()
        if not nome or not codigo:
            flash("Nome e código são obrigatórios.", "danger")
            return render_template("admin/form_doenca.html", doenca=None)
        if Doenca.query.filter_by(codigo=codigo).first():
            flash("Já existe uma doença com este código.", "danger")
            return render_template("admin/form_doenca.html", doenca=None)
        if Doenca.query.filter_by(nome=nome).first():
            flash("Já existe uma doença com este nome.", "danger")
            return render_template("admin/form_doenca.html", doenca=None)
        db.session.add(Doenca(nome=nome, codigo=codigo, descricao=descr))
        db.session.commit()
        flash("Doença cadastrada com sucesso.", "success")
        return redirect(url_for("admin.doencas"))
    return render_template("admin/form_doenca.html", doenca=None)


@admin_bp.route("/doencas/<int:did>/editar", methods=["GET", "POST"])
@login_required
@superadmin_required
def editar_doenca(did):
    doenca = db.get_or_404(Doenca, did)
    if request.method == "POST":
        doenca.nome     = request.form.get("nome", "").strip() or doenca.nome
        doenca.descricao = request.form.get("descricao", "").strip()
        db.session.commit()
        flash("Doença atualizada.", "success")
        return redirect(url_for("admin.doencas"))
    return render_template("admin/form_doenca.html", doenca=doenca)


@admin_bp.route("/doencas/<int:did>/toggle")
@login_required
@superadmin_required
def toggle_doenca(did):
    doenca = db.get_or_404(Doenca, did)
    doenca.ativo = not doenca.ativo
    db.session.commit()
    flash(f"Doença {'ativada' if doenca.ativo else 'desativada'}.", "success")
    return redirect(url_for("admin.doencas"))


# ─────────────────────────────────────────────────────────────
# Planos de Formulário
# ─────────────────────────────────────────────────────────────

@admin_bp.route("/planos")
@login_required
@full_admin_required
def planos():
    q        = request.args.get("q", "").strip()
    doenca_f = request.args.get("doenca_id", "", type=str)
    status_f = request.args.get("status", "")
    page     = request.args.get("page", 1, type=int)

    query = PlanoFormulario.query
    if q:
        query = query.filter(PlanoFormulario.titulo.ilike(f"%{q}%"))
    if doenca_f:
        query = query.filter_by(doenca_id=int(doenca_f))
    if status_f == "ativo":
        query = query.filter_by(ativo=True)
    elif status_f == "inativo":
        query = query.filter_by(ativo=False)

    total     = query.count()
    paginacao = query.order_by(PlanoFormulario.doenca_id, PlanoFormulario.titulo).paginate(
        page=page, per_page=25, error_out=False
    )
    lista_doencas = Doenca.query.order_by(Doenca.nome).all()
    return render_template("admin/planos.html",
                           paginacao=paginacao, q=q,
                           doenca_f=doenca_f, status_f=status_f,
                           total=total, lista_doencas=lista_doencas)


@admin_bp.route("/planos/novo", methods=["GET", "POST"])
@login_required
@superadmin_required
def novo_plano():
    lista_doencas = Doenca.query.filter_by(ativo=True).order_by(Doenca.nome).all()
    if request.method == "POST":
        import json as _json
        doenca_id      = request.form.get("doenca_id", type=int)
        titulo         = request.form.get("titulo", "").strip()
        descricao      = request.form.get("descricao", "").strip()
        perguntas_raw  = request.form.get("perguntas_json", "").strip()

        if not doenca_id or not titulo:
            flash("Doença e título são obrigatórios.", "danger")
            return render_template("admin/form_plano.html", plano=None, lista_doencas=lista_doencas)

        # Valida JSON das perguntas se fornecido
        if perguntas_raw:
            try:
                _json.loads(perguntas_raw)
            except ValueError:
                flash("JSON das perguntas inválido.", "danger")
                return render_template("admin/form_plano.html", plano=None, lista_doencas=lista_doencas)

        db.session.add(PlanoFormulario(
            doenca_id=doenca_id,
            titulo=titulo,
            descricao=descricao,
            perguntas_json=perguntas_raw or None,
        ))
        db.session.commit()
        flash("Plano criado com sucesso.", "success")
        return redirect(url_for("admin.planos"))
    return render_template("admin/form_plano.html", plano=None, lista_doencas=lista_doencas)


@admin_bp.route("/planos/<int:pid>/editar", methods=["GET", "POST"])
@login_required
@superadmin_required
def editar_plano(pid):
    import json as _json
    plano         = db.get_or_404(PlanoFormulario, pid)
    lista_doencas = Doenca.query.filter_by(ativo=True).order_by(Doenca.nome).all()
    if request.method == "POST":
        titulo        = request.form.get("titulo", "").strip() or plano.titulo
        descricao     = request.form.get("descricao", "").strip()
        perguntas_raw = request.form.get("perguntas_json", "").strip()

        if perguntas_raw:
            try:
                _json.loads(perguntas_raw)
            except ValueError:
                flash("JSON das perguntas inválido.", "danger")
                return render_template("admin/form_plano.html", plano=plano, lista_doencas=lista_doencas)

        plano.titulo         = titulo
        plano.descricao      = descricao
        plano.perguntas_json = perguntas_raw or plano.perguntas_json
        db.session.commit()
        flash("Plano atualizado.", "success")
        return redirect(url_for("admin.planos"))
    return render_template("admin/form_plano.html", plano=plano, lista_doencas=lista_doencas)


@admin_bp.route("/planos/<int:pid>/toggle")
@login_required
@superadmin_required
def toggle_plano(pid):
    plano = db.get_or_404(PlanoFormulario, pid)
    plano.ativo = not plano.ativo
    db.session.commit()
    flash(f"Plano {'ativado' if plano.ativo else 'desativado'}.", "success")
    return redirect(url_for("admin.planos"))


# ─────────────────────────────────────────────────────────────
# Importação LDAP / Active Directory
# ─────────────────────────────────────────────────────────────

@admin_bp.route("/importar-ldap")
@login_required
@superadmin_required
def importar_ldap():
    cfg = {
        "host":    "10.0.0.200",
        "porta":   389,
        "ssl":     False,
        "base_dn": "DC=guarapuava,DC=pr,DC=gov,DC=br",
        "filtro":  "(objectClass=user)",
        "limite":  500,
    }
    return render_template("admin/importar_ldap.html", cfg=cfg)


@admin_bp.route("/importar-ldap/testar", methods=["POST"])
@login_required
@superadmin_required
def ldap_testar():
    """Testa conexão e retorna info do servidor AD."""
    d = request.get_json(silent=True) or {}
    host     = d.get("host", "").strip()
    porta    = int(d.get("porta", 389))
    usuario  = d.get("usuario", "").strip()
    senha    = d.get("senha", "").strip()
    base_dn  = d.get("base_dn", "DC=guarapuava,DC=pr,DC=gov,DC=br").strip()
    use_ssl  = d.get("ssl", False)

    if not host or not usuario or not senha:
        return jsonify({"ok": False, "msg": "Preencha host, usuário e senha."})

    # Normaliza: elber.pmg → elber.pmg@guarapuava.pr.gov.br
    usuario_bind = _normalize_user(usuario, base_dn)

    uri = f"ldap://{host}" if not host.startswith("ldap") else host
    try:
        conn = _ldap.initialize(uri)
        conn.set_option(_ldap.OPT_NETWORK_TIMEOUT, 5)
        conn.set_option(_ldap.OPT_TIMEOUT, 5)
        conn.set_option(_ldap.OPT_REFERRALS, 0)
        conn.protocol_version = _ldap.VERSION3
        if use_ssl:
            conn.start_tls_s()
        conn.simple_bind_s(usuario_bind, senha)
        info = conn.search_s("", _ldap.SCOPE_BASE, "(objectClass=*)",
                             ["defaultNamingContext", "serverName"])
        ctx = ""
        if info:
            raw = info[0][1].get("defaultNamingContext", [b""])[0]
            ctx = raw.decode() if isinstance(raw, bytes) else raw
        conn.unbind_s()
        return jsonify({"ok": True, "msg": f"Conexão estabelecida com sucesso! Ligado como {usuario_bind}", "ctx": ctx})
    except _ldap.INVALID_CREDENTIALS:
        return jsonify({"ok": False, "msg": f"Credenciais inválidas para {usuario_bind}."})
    except _ldap.SERVER_DOWN:
        return jsonify({"ok": False, "msg": f"Servidor {host} inacessível. Verifique o endereço e a rede."})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})


@admin_bp.route("/importar-ldap/buscar", methods=["POST"])
@login_required
@superadmin_required
def ldap_buscar():
    """Busca usuários no AD com paged-search (suporta 10000+ usuários)."""
    d = request.get_json(silent=True) or {}
    host     = d.get("host", "").strip()
    porta    = int(d.get("porta", 389))
    usuario  = d.get("usuario", "").strip()
    senha    = d.get("senha", "").strip()
    base_dn  = d.get("base_dn", "").strip()
    filtro   = d.get("filtro", "(objectClass=user)").strip() or "(objectClass=user)"
    limite   = min(int(d.get("limite", 500)), 10000)
    nome_f   = d.get("nome_filtro", "").strip().lower()
    use_ssl  = d.get("ssl", False)

    if not host or not usuario or not senha or not base_dn:
        return jsonify({"ok": False, "msg": "Campos obrigatórios ausentes.", "usuarios": []})

    if "objectClass" not in filtro:
        filtro = "(objectClass=user)"
    filtro_final = f"(&{filtro}(sAMAccountName=*))"

    usuario_bind = _normalize_user(usuario, base_dn)
    uri = f"ldap://{host}" if not host.startswith("ldap") else host
    atributos = ["sAMAccountName", "displayName", "mail",
                 "department", "title", "distinguishedName",
                 "userAccountControl"]

    try:
        conn = _ldap.initialize(uri)
        conn.set_option(_ldap.OPT_NETWORK_TIMEOUT, 30)
        conn.set_option(_ldap.OPT_TIMEOUT, 30)
        conn.set_option(_ldap.OPT_REFERRALS, 0)
        conn.protocol_version = _ldap.VERSION3
        if use_ssl:
            conn.start_tls_s()
        conn.simple_bind_s(usuario_bind, senha)

        # ── Paged search — busca em blocos de 1000 para suportar 5000+ ──
        PAGE_SIZE = 1000
        lc = _ldap.controls.SimplePagedResultsControl(True, size=PAGE_SIZE, cookie=b"")
        raw_result = []

        while True:
            msgid = conn.search_ext(
                base_dn, _ldap.SCOPE_SUBTREE, filtro_final,
                atributos, serverctrls=[lc]
            )
            _, rdata, _, srv_ctrls = conn.result3(msgid)
            raw_result.extend(rdata)

            if len(raw_result) >= limite:
                break

            # Verifica se há mais páginas
            pctrls = [c for c in (srv_ctrls or []) if c.controlType == _PAGED_OID]
            if pctrls and pctrls[0].cookie:
                lc.cookie = pctrls[0].cookie
            else:
                break

        conn.unbind_s()

        def _s(attrs, key):
            v = attrs.get(key, [b""])[0]
            return (v.decode("utf-8", errors="replace") if isinstance(v, bytes) else str(v)).strip()

        usuarios = []
        vistos   = set()   # evita duplicatas de sAMAccountName
        for dn, attrs in raw_result:
            if dn is None:
                continue
            uac = attrs.get("userAccountControl", [b"512"])[0]
            if isinstance(uac, bytes):
                uac = int(uac.decode())
            ativo = not bool(uac & 2)

            sam   = _s(attrs, "sAMAccountName").lower()
            nome  = _s(attrs, "displayName") or sam
            mail  = _s(attrs, "mail")
            dept  = _s(attrs, "department")
            cargo = _s(attrs, "title")

            if not sam or sam.startswith("$"):
                continue  # pula contas de máquina

            if sam in vistos:
                continue  # duplicata — pula
            vistos.add(sam)

            if nome_f and nome_f not in nome.lower() and nome_f not in sam:
                continue

            existe = Usuario.query.filter(
                db.func.lower(Usuario.username) == sam
            ).first() is not None

            usuarios.append({
                "username": sam,
                "nome":     nome,
                "email":    mail,
                "dept":     dept,
                "cargo":    cargo,
                "ativo":    ativo,
                "existe":   existe,
                "dn":       dn,
            })

            if len(usuarios) >= limite:
                break

        usuarios.sort(key=lambda x: x["nome"])
        return jsonify({"ok": True, "total": len(usuarios), "usuarios": usuarios})

    except _ldap.INVALID_CREDENTIALS:
        return jsonify({"ok": False, "msg": f"Credenciais inválidas para {usuario_bind}.", "usuarios": []})
    except _ldap.SERVER_DOWN:
        return jsonify({"ok": False, "msg": "Servidor inacessível.", "usuarios": []})
    except _ldap.SIZELIMIT_EXCEEDED as e:
        # Retorna o que coletou até o limite do servidor
        usuarios_parciais = []
        return jsonify({"ok": True, "total": len(usuarios_parciais), "usuarios": usuarios_parciais,
                        "aviso": "Limite do servidor AD atingido — use o filtro por nome para refinar."})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e), "usuarios": []})


@admin_bp.route("/importar-ldap/importar", methods=["POST"])
@login_required
@superadmin_required
def ldap_importar():
    """Importa a lista de usuários selecionados para o banco local (lotes de 500)."""
    d = request.get_json(silent=True) or {}
    usuarios   = d.get("usuarios", [])
    perfil_pad = d.get("perfil_padrao", "agente")
    unidade    = d.get("unidade_saude", "").strip()

    if not usuarios:
        return jsonify({"ok": False, "msg": "Nenhum usuário selecionado."})

    criados     = 0
    atualizados = 0
    erros       = []
    LOTE        = 500

    for i, u in enumerate(usuarios):
        try:
            sam  = u.get("username", "").strip().lower()
            nome = u.get("nome", "").strip() or sam
            mail = u.get("email", "").strip()
            dept = u.get("dept", "").strip()
            if not sam:
                continue

            existente = Usuario.query.filter(
                db.func.lower(Usuario.username) == sam
            ).first()
            if existente:
                existente.nome_completo = nome
                existente.email = mail
                existente.unidade_saude = unidade or dept or existente.unidade_saude
                atualizados += 1
            else:
                novo = Usuario(
                    username=sam,
                    nome_completo=nome,
                    email=mail,
                    perfil=perfil_pad,
                    unidade_saude=unidade or dept,
                    ativo=u.get("ativo", True),
                )
                db.session.add(novo)
                criados += 1
        except Exception as e:
            erros.append(f"{u.get('username', '?')}: {e}")

        # Commit parcial a cada LOTE para evitar transações enormes
        if (i + 1) % LOTE == 0:
            db.session.commit()

    db.session.commit()
    return jsonify({
        "ok": True,
        "criados": criados,
        "atualizados": atualizados,
        "erros": erros,
        "msg": f"{criados} criado(s), {atualizados} atualizado(s)."
    })
