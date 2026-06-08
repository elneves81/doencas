from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from models import db, Paciente, FormularioHanseniase, AvaliacaoDoenca, UnidadeSaude, PlanoFormulario, Doenca
from datetime import datetime, date
import json as _json
import re
from triagem_doacao import avaliar_triagem_doacao, status_doacao_from_nivel, is_doacao_sangue_code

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

        # Normaliza CPF — obrigatório
        cep = request.form.get("cep", "").strip()
        cpf_raw = request.form.get("cpf", "").strip()
        cpf_digits = re.sub(r'\D', '', cpf_raw)
        if len(cpf_digits) != 11:
            flash("CPF inválido ou não informado. O CPF é obrigatório para identificar o paciente.", "danger")
            unidades = UnidadeSaude.query.filter_by(ativo=True).order_by(UnidadeSaude.nome).all()
            return render_template("agente/hanseniase.html", unidades=unidades,
                                   form_data=request.form)
        cpf = f"{cpf_digits[:3]}.{cpf_digits[3:6]}.{cpf_digits[6:9]}-{cpf_digits[9:]}"

        # Busca ou cria paciente — CPF tem prioridade
        paciente = None
        if cpf:
            paciente = Paciente.query.filter(
                db.or_(Paciente.cpf == cpf, Paciente.cpf == cpf_digits)
            ).first()
        if not paciente:
            paciente = Paciente.query.filter_by(nome=nome, telefone=telefone).first()
        if not paciente:
            paciente = Paciente(
                nome=nome,
                idade=idade,
                endereco=endereco,
                telefone=telefone,
                cep=cep,
                cpf=cpf,
                unidade_saude=current_user.unidade_saude,
                criado_por=current_user.id,
            )
            db.session.add(paciente)
        else:
            if cep:
                paciente.cep = cep
            if cpf and not paciente.cpf:
                paciente.cpf = cpf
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


@agente_bp.route("/hanseniase/<int:fid>/editar", methods=["GET", "POST"])
@login_required
@agente_required
def editar_hanseniase(fid):
    form = db.get_or_404(FormularioHanseniase, fid)
    unidades = UnidadeSaude.query.filter_by(ativo=True).order_by(UnidadeSaude.nome).all()

    if request.method == "POST":
        def chk(campo):
            return request.form.get(campo) == "on"

        form.dormencia_maos_pes         = chk("dormencia_maos_pes")
        form.formigamentos              = chk("formigamentos")
        form.areas_adormecidas_pele     = chk("areas_adormecidas_pele")
        form.caimbras                   = chk("caimbras")
        form.sensacao_picadas           = chk("sensacao_picadas")
        form.manchas_pele               = chk("manchas_pele")
        form.dor_nervos                 = chk("dor_nervos")
        form.carocos_corpo              = chk("carocos_corpo")
        form.inchaço_maos_pes           = chk("inchaco_maos_pes")
        form.inchaco_resto              = chk("inchaco_resto")
        form.fraqueza_maos              = chk("fraqueza_maos")
        form.fraqueza_pes               = chk("fraqueza_pes")
        form.perda_cilios_sobrancelhas  = chk("perda_cilios_sobrancelhas")
        form.historico_familiar         = chk("historico_familiar")
        form.observacoes = request.form.get("observacoes", "").strip()
        unidade_nome = request.form.get("unidade_saude_form", "").strip()
        if unidade_nome:
            form.unidade_saude_form = unidade_nome

        form.calcular_suspeicao()
        db.session.commit()

        flash(f"Respostas atualizadas! Suspeição: {form.nivel_suspeicao.upper()}.", "success")
        return redirect(url_for("agente.detalhe_hanseniase", fid=fid))

    return render_template("agente/editar_hanseniase.html", form=form, unidades=unidades)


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

        # Normaliza CPF — obrigatório
        cpf_raw = request.form.get("cpf", "").strip()
        cpf_digits = re.sub(r'\D', '', cpf_raw)
        if len(cpf_digits) != 11:
            flash("CPF inválido ou não informado. O CPF é obrigatório para identificar o paciente.", "danger")
            return render_template("agente/avaliacao_form.html",
                                   plano=plano, perguntas=perguntas, unidades=unidades,
                                   form_data=request.form)
        cpf = f"{cpf_digits[:3]}.{cpf_digits[3:6]}.{cpf_digits[6:9]}-{cpf_digits[9:]}"

        # Busca ou cria paciente — CPF tem prioridade
        paciente = None
        if cpf:
            paciente = Paciente.query.filter(
                db.or_(Paciente.cpf == cpf, Paciente.cpf == cpf_digits)
            ).first()
        if not paciente:
            paciente = Paciente.query.filter_by(nome=nome, telefone=telefone).first()
        if not paciente:
            cep = request.form.get("cep", "").strip()
            paciente = Paciente(
                nome=nome,
                idade=request.form.get("idade", type=int),
                endereco=request.form.get("endereco", "").strip(),
                telefone=telefone,
                cep=cep,
                cpf=cpf,
                unidade_saude=current_user.unidade_saude,
                criado_por=current_user.id,
            )
            db.session.add(paciente)
        else:
            cep = request.form.get("cep", "").strip()
            if cep and not paciente.cep:
                paciente.cep = cep
            if cpf and not paciente.cpf:
                paciente.cpf = cpf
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

        if is_doacao_sangue_code(aval.doenca):
            flash(f"Triagem salva! Classificação: {status_doacao_from_nivel(aval.nivel_suspeicao)}.", "success")
        else:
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
    triagem_doacao = None
    status_doacao = status_doacao_from_nivel(aval.nivel_suspeicao)
    if is_doacao_sangue_code(aval.doenca):
        triagem_doacao = avaliar_triagem_doacao(respostas)
        status_doacao = status_doacao_from_nivel(triagem_doacao["nivel_suspeicao"])
    return render_template("agente/detalhe_avaliacao.html",
                           aval=aval, perguntas=perguntas, respostas=respostas,
                           triagem_doacao=triagem_doacao,
                           status_doacao=status_doacao)


@agente_bp.route("/avaliacao/<int:aid>/editar", methods=["GET", "POST"])
@login_required
@agente_required
def editar_avaliacao(aid):
    aval = db.get_or_404(AvaliacaoDoenca, aid)
    plano = aval.plano
    perguntas = _json.loads(plano.perguntas_json) if plano and plano.perguntas_json else []
    unidades = UnidadeSaude.query.filter_by(ativo=True).order_by(UnidadeSaude.nome).all()

    if request.method == "POST":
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

        aval.dados_json = _json.dumps(respostas)
        aval.observacoes = request.form.get("observacoes", "").strip()
        unidade_nome = request.form.get("unidade_saude_form", "").strip()
        if unidade_nome:
            aval.unidade_saude_form = unidade_nome

        aval.calcular_suspeicao(perguntas)
        db.session.commit()

        if is_doacao_sangue_code(aval.doenca):
            flash(f"Respostas atualizadas! Classificação: {status_doacao_from_nivel(aval.nivel_suspeicao)}.", "success")
        else:
            flash(f"Respostas atualizadas! Suspeição: {aval.nivel_suspeicao.upper()}.", "success")
        return redirect(url_for("agente.detalhe_avaliacao", aid=aid))

    respostas = _json.loads(aval.dados_json) if aval.dados_json else {}
    return render_template("agente/editar_avaliacao.html",
                           aval=aval, plano=plano, perguntas=perguntas,
                           respostas=respostas, unidades=unidades)


# ─────────────────────────────────────────────────────────────
# Edição de dados do paciente
# ─────────────────────────────────────────────────────────────

@agente_bp.route("/paciente/<int:pid>/editar", methods=["GET", "POST"])
@login_required
@agente_required
def editar_paciente(pid):
    paciente = db.get_or_404(Paciente, pid)

    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        if not nome:
            flash("Nome do paciente é obrigatório.", "danger")
            return render_template("agente/editar_paciente.html", paciente=paciente)

        cpf_raw = request.form.get("cpf", "").strip()
        cpf_digits = re.sub(r'\D', '', cpf_raw)
        if len(cpf_digits) != 11:
            flash("CPF inválido ou não informado. O CPF é obrigatório.", "danger")
            return render_template("agente/editar_paciente.html",
                                   paciente=paciente, next_url=next_url)
        cpf = f"{cpf_digits[:3]}.{cpf_digits[3:6]}.{cpf_digits[6:9]}-{cpf_digits[9:]}"

        # Garante que o CPF não duplica outro paciente — se duplicar, oferece unificação
        if cpf:
            conflito = Paciente.query.filter(
                db.or_(Paciente.cpf == cpf, Paciente.cpf == cpf_digits),
                Paciente.id != pid
            ).first()
            if conflito:
                unif_url = url_for("agente.unificar_paciente", pid=conflito.id)
                flash(
                    f"O CPF informado já pertence a <strong>{conflito.nome}</strong>. "
                    f'<a href="{unif_url}">Clique aqui para unificar os cadastros</a>.',
                    "warning"
                )
                return render_template("agente/editar_paciente.html",
                                       paciente=paciente, next_url=next_url,
                                       conflito=conflito)

        paciente.nome = nome
        paciente.cpf = cpf
        idade_str = request.form.get("idade", "").strip()
        if idade_str.isdigit():
            paciente.idade = int(idade_str)
        dn_str = request.form.get("data_nascimento", "").strip()
        if dn_str:
            try:
                paciente.data_nascimento = date.fromisoformat(dn_str)
            except ValueError:
                pass
        paciente.telefone = request.form.get("telefone", "").strip() or paciente.telefone
        paciente.endereco = request.form.get("endereco", "").strip() or paciente.endereco
        paciente.cep = request.form.get("cep", "").strip() or paciente.cep

        db.session.commit()
        flash("Dados do paciente atualizados com sucesso.", "success")
        next_url = request.form.get("next") or url_for("agente.dashboard")
        return redirect(next_url)

    next_url = request.referrer or url_for("agente.dashboard")
    return render_template("agente/editar_paciente.html", paciente=paciente, next_url=next_url)


# ─────────────────────────────────────────────────────────────
# Busca de paciente por CPF (AJAX — apenas online)
# ─────────────────────────────────────────────────────────────

@agente_bp.route("/api/paciente/cpf/<string:cpf_param>")
@login_required
@agente_required
def buscar_paciente_cpf(cpf_param):
    cpf_digits = re.sub(r'\D', '', cpf_param)
    if len(cpf_digits) != 11:
        return jsonify({"encontrado": False})
    cpf_fmt = f"{cpf_digits[:3]}.{cpf_digits[3:6]}.{cpf_digits[6:9]}-{cpf_digits[9:]}"
    paciente = Paciente.query.filter(
        db.or_(Paciente.cpf == cpf_fmt, Paciente.cpf == cpf_digits)
    ).first()
    if not paciente:
        return jsonify({"encontrado": False})
    return jsonify({
        "encontrado": True,
        "id": paciente.id,
        "nome": paciente.nome,
        "idade": paciente.idade,
        "endereco": paciente.endereco or "",
        "telefone": paciente.telefone or "",
        "cep": paciente.cep or "",
    })


# ─────────────────────────────────────────────────────────────
# Unificação de pacientes duplicados
# ─────────────────────────────────────────────────────────────

@agente_bp.route("/paciente/<int:pid>/unificar", methods=["GET"])
@login_required
@agente_required
def unificar_paciente(pid):
    """Exibe possíveis duplicatas de um paciente para o agente escolher qual manter."""
    paciente = db.get_or_404(Paciente, pid)

    # Busca candidatos: mesmo nome normalizado OU mesmo telefone OU mesmo CPF sem ser o mesmo id
    nome_like = f"%{paciente.nome.strip()}%"
    candidatos = Paciente.query.filter(
        Paciente.id != pid,
        db.or_(
            Paciente.nome.ilike(nome_like),
            Paciente.telefone == paciente.telefone if paciente.telefone else db.false(),
        )
    ).order_by(Paciente.nome).limit(20).all()

    return render_template("agente/unificar_pacientes.html",
                           paciente=paciente, candidatos=candidatos)


@agente_bp.route("/paciente/unificar/confirmar", methods=["POST"])
@login_required
@agente_required
def unificar_confirmar():
    """
    Unifica dois pacientes: transfere todos os formulários/avaliações do duplicado
    para o registro principal e exclui o duplicado.
    manter_id  → paciente que fica
    remover_id → paciente que será excluído após migração
    """
    manter_id  = request.form.get("manter_id",  type=int)
    remover_id = request.form.get("remover_id", type=int)

    if not manter_id or not remover_id or manter_id == remover_id:
        flash("Seleção inválida.", "danger")
        return redirect(url_for("agente.dashboard"))

    manter  = db.get_or_404(Paciente, manter_id)
    remover = db.get_or_404(Paciente, remover_id)

    # Migra formulários de hanseníase
    FormularioHanseniase.query.filter_by(paciente_id=remover_id).update(
        {"paciente_id": manter_id}, synchronize_session=False
    )
    # Migra avaliações
    AvaliacaoDoenca.query.filter_by(paciente_id=remover_id).update(
        {"paciente_id": manter_id}, synchronize_session=False
    )

    # Preenche dados faltantes no registro que ficará
    if not manter.cpf and remover.cpf:
        manter.cpf = remover.cpf
    if not manter.telefone and remover.telefone:
        manter.telefone = remover.telefone
    if not manter.endereco and remover.endereco:
        manter.endereco = remover.endereco
    if not manter.cep and remover.cep:
        manter.cep = remover.cep
    if not manter.data_nascimento and remover.data_nascimento:
        manter.data_nascimento = remover.data_nascimento

    db.session.delete(remover)
    db.session.commit()

    total = (manter.formularios_hanseniase.count() + manter.avaliacoes.count())
    flash(
        f"Pacientes unificados com sucesso. "
        f"\"{manter.nome}\" agora possui {total} registro(s).",
        "success"
    )
    return redirect(url_for("agente.editar_paciente", pid=manter_id))
