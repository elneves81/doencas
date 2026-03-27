from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from models import db, Paciente, FormularioHanseniase, AvaliacaoDoenca, UnidadeSaude, PlanoFormulario, Doenca
from datetime import datetime
import json as _json

agente_bp = Blueprint("agente", __name__)


def agente_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


@agente_bp.route("/")
@login_required
@agente_required
def dashboard():
    meus_h = (FormularioHanseniase.query
              .filter_by(agente_id=current_user.id)
              .order_by(FormularioHanseniase.criado_em.desc())
              .limit(10).all())
    meus_a = (AvaliacaoDoenca.query
              .filter_by(agente_id=current_user.id)
              .order_by(AvaliacaoDoenca.criado_em.desc())
              .limit(10).all())

    total = (FormularioHanseniase.query.filter_by(agente_id=current_user.id).count()
             + AvaliacaoDoenca.query.filter_by(agente_id=current_user.id).count())
    pendentes_sync = (FormularioHanseniase.query
                      .filter_by(agente_id=current_user.id, sincronizado=False).count()
                      + AvaliacaoDoenca.query
                      .filter_by(agente_id=current_user.id, sincronizado=False).count())

    planos_ativos = (PlanoFormulario.query
                     .filter_by(ativo=True)
                     .join(Doenca)
                     .filter(Doenca.ativo == True)
                     .order_by(Doenca.nome, PlanoFormulario.titulo)
                     .all())

    return render_template("agente/dashboard.html",
                           formularios_h=meus_h,
                           formularios_a=meus_a,
                           total=total,
                           pendentes_sync=pendentes_sync,
                           planos_ativos=planos_ativos)


@agente_bp.route("/hanseniase/novo", methods=["GET", "POST"])
@login_required
@agente_required
def novo_hanseniase():
    if request.method == "POST":
        # Dados do paciente
        nome = request.form.get("nome", "").strip()
        idade = request.form.get("idade", type=int)
        endereco = request.form.get("endereco", "").strip()
        telefone = request.form.get("telefone", "").strip()

        if not nome:
            flash("Nome do paciente é obrigatório.", "danger")
            return render_template("agente/hanseniase.html")

        # Busca ou cria paciente
        cep = request.form.get("cep", "").strip()
        paciente = Paciente.query.filter_by(nome=nome, telefone=telefone).first()
        if not paciente:
            paciente = Paciente(
                nome=nome,
                idade=idade,
                endereco=endereco,
                telefone=telefone,
                cep=cep,
                unidade_saude=current_user.unidade_saude,
                criado_por=current_user.id,
            )
            db.session.add(paciente)
        else:
            if cep:
                paciente.cep = cep
        db.session.flush()

        def chk(campo):
            return request.form.get(campo) == "on"

        unidade_nome = request.form.get("unidade_saude_form", "").strip()
        cidade = request.form.get("cidade", "Guarapuava").strip() or "Guarapuava"

        form = FormularioHanseniase(
            uuid_offline=request.form.get("uuid_offline"),
            paciente_id=paciente.id,
            agente_id=current_user.id,
            cidade=cidade,
            unidade_saude_form=unidade_nome,
            dormencia_maos_pes=chk("dormencia_maos_pes"),
            formigamentos=chk("formigamentos"),
            areas_adormecidas_pele=chk("areas_adormecidas_pele"),
            caimbras=chk("caimbras"),
            sensacao_picadas=chk("sensacao_picadas"),
            manchas_pele=chk("manchas_pele"),
            dor_nervos=chk("dor_nervos"),
            carocos_corpo=chk("carocos_corpo"),
            inchaço_maos_pes=chk("inchaco_maos_pes"),
            inchaco_resto=chk("inchaco_resto"),
            fraqueza_maos=chk("fraqueza_maos"),
            fraqueza_pes=chk("fraqueza_pes"),
            perda_cilios_sobrancelhas=chk("perda_cilios_sobrancelhas"),
            historico_familiar=chk("historico_familiar"),
            observacoes=request.form.get("observacoes", "").strip(),
            data_preenchimento=datetime.now(),
            sincronizado=True,
        )
        form.calcular_suspeicao()
        db.session.add(form)
        db.session.commit()

        flash(f"Formulário salvo! Nível de suspeição: {form.nivel_suspeicao.upper()}.", "success")
        return redirect(url_for("agente.detalhe_hanseniase", fid=form.id))

    unidades = UnidadeSaude.query.filter_by(ativo=True).order_by(UnidadeSaude.nome).all()
    return render_template("agente/hanseniase.html", unidades=unidades)


@agente_bp.route("/hanseniase/<int:fid>")
@login_required
@agente_required
def detalhe_hanseniase(fid):
    form = db.get_or_404(FormularioHanseniase, fid)
    return render_template("agente/detalhe_hanseniase.html", form=form)


@agente_bp.route("/hanseniase/<int:fid>/imprimir")
@login_required
@agente_required
def imprimir_hanseniase(fid):
    form = db.get_or_404(FormularioHanseniase, fid)
    return render_template("agente/imprimir_hanseniase.html", form=form)


@agente_bp.route("/meus-formularios")
@login_required
@agente_required
def meus_formularios():
    page = request.args.get("page", 1, type=int)
    page_a = request.args.get("page_a", 1, type=int)
    paginacao = (FormularioHanseniase.query
                 .filter_by(agente_id=current_user.id)
                 .order_by(FormularioHanseniase.data_preenchimento.desc())
                 .paginate(page=page, per_page=20, error_out=False))
    paginacao_a = (AvaliacaoDoenca.query
                   .filter_by(agente_id=current_user.id)
                   .order_by(AvaliacaoDoenca.data_preenchimento.desc())
                   .paginate(page=page_a, per_page=20, error_out=False))
    return render_template("agente/meus_formularios.html",
                           paginacao=paginacao, paginacao_a=paginacao_a)


# ─────────────────────────────────────────────────────────────
# Avaliações genéricas (planos dinâmicos)
# ─────────────────────────────────────────────────────────────

@agente_bp.route("/avaliacao/<int:plano_id>/novo", methods=["GET", "POST"])
@login_required
@agente_required
def novo_avaliacao(plano_id):
    plano = db.get_or_404(PlanoFormulario, plano_id)
    if not plano.ativo or not plano.doenca.ativo:
        flash("Este formulário não está disponível.", "warning")
        return redirect(url_for("agente.dashboard"))

    perguntas = _json.loads(plano.perguntas_json) if plano.perguntas_json else []
    unidades = UnidadeSaude.query.filter_by(ativo=True).order_by(UnidadeSaude.nome).all()

    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        if not nome:
            flash("Nome do paciente é obrigatório.", "danger")
            return render_template("agente/avaliacao_form.html",
                                   plano=plano, perguntas=perguntas, unidades=unidades)

        telefone = request.form.get("telefone", "").strip()
        paciente = Paciente.query.filter_by(nome=nome, telefone=telefone).first()
        if not paciente:
            cep = request.form.get("cep", "").strip()
            paciente = Paciente(
                nome=nome,
                idade=request.form.get("idade", type=int),
                endereco=request.form.get("endereco", "").strip(),
                telefone=telefone,
                cep=cep,
                unidade_saude=current_user.unidade_saude,
                criado_por=current_user.id,
            )
            db.session.add(paciente)
        db.session.flush()

        # Coleta respostas
        respostas = {}
        for p in perguntas:
            campo = p["campo"]
            tipo  = p.get("tipo", "boolean")
            if tipo == "boolean":
                respostas[campo] = request.form.get(campo) == "on"
            elif tipo == "number":
                val = request.form.get(campo, "")
                respostas[campo] = float(val) if val else None
            else:
                respostas[campo] = request.form.get(campo, "").strip()

        unidade_nome = request.form.get("unidade_saude_form", "").strip()
        cidade = request.form.get("cidade", "Guarapuava").strip() or "Guarapuava"

        aval = AvaliacaoDoenca(
            uuid_offline=request.form.get("uuid_offline"),
            doenca=plano.doenca.codigo,
            plano_id=plano.id,
            paciente_id=paciente.id,
            agente_id=current_user.id,
            dados_json=_json.dumps(respostas),
            observacoes=request.form.get("observacoes", "").strip(),
            cidade=cidade,
            unidade_saude_form=unidade_nome,
            data_preenchimento=datetime.now(),
            sincronizado=True,
            data_sincronizacao=datetime.now(),
        )
        aval.calcular_suspeicao(perguntas)
        db.session.add(aval)
        db.session.commit()

        flash(f"Formulário salvo! Suspeição: {aval.nivel_suspeicao.upper()}.", "success")
        return redirect(url_for("agente.detalhe_avaliacao", aid=aval.id))

    return render_template("agente/avaliacao_form.html",
                           plano=plano, perguntas=perguntas, unidades=unidades)


@agente_bp.route("/avaliacao/<int:aid>")
@login_required
@agente_required
def detalhe_avaliacao(aid):
    aval = db.get_or_404(AvaliacaoDoenca, aid)
    perguntas = _json.loads(aval.plano.perguntas_json) if aval.plano and aval.plano.perguntas_json else []
    respostas = _json.loads(aval.dados_json) if aval.dados_json else {}
    return render_template("agente/detalhe_avaliacao.html",
                           aval=aval, perguntas=perguntas, respostas=respostas)
