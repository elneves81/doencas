"""API REST para sincronização offline dos tablets PWA."""
import json
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from models import db, Paciente, FormularioHanseniase, AvaliacaoDoenca, PlanoFormulario, LogSincronizacao
from datetime import datetime
from zoneinfo import ZoneInfo

_TZ_LOCAL = ZoneInfo("America/Sao_Paulo")


def _parse_dt(s):
    """Converte ISO string (UTC do JS ou local) para datetime naive no fuso de Brasília."""
    if not s:
        return datetime.now()
    try:
        # Python 3.11+ aceita 'Z'; substituímos para compatibilidade
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(_TZ_LOCAL).replace(tzinfo=None)
        return dt
    except (ValueError, AttributeError):
        return datetime.now()

api_bp = Blueprint("api", __name__)


@api_bp.before_request
def _verificar_auth():
    """Retorna JSON 401 em vez de redirecionar para login."""
    from flask_login import current_user
    from flask import request as req
    if req.endpoint and req.endpoint not in ('api.status',) and not current_user.is_authenticated:
        return jsonify({"erro": "Sessão expirada. Faça login novamente."}), 401


def _log_sync(agente_id, tipo, enviados, recebidos, status, msg, ip):
    log = LogSincronizacao(
        agente_id=agente_id,
        tipo=tipo,
        registros_enviados=enviados,
        registros_recebidos=recebidos,
        status=status,
        mensagem=msg,
        ip_origem=ip,
    )
    db.session.add(log)
    db.session.commit()


def _salvar_paciente(item):
    pac_nome = item.get("paciente_nome", "").strip()
    pac_tel  = item.get("paciente_telefone", "").strip()
    paciente = Paciente.query.filter_by(nome=pac_nome, telefone=pac_tel).first()
    if not paciente:
        paciente = Paciente(
            nome=pac_nome,
            idade=item.get("paciente_idade"),
            endereco=item.get("paciente_endereco", ""),
            telefone=pac_tel,
            cep=item.get("paciente_cep", ""),
            unidade_saude=item.get("unidade_saude_form") or current_user.unidade_saude,
            criado_por=current_user.id,
        )
        db.session.add(paciente)
        db.session.flush()
    return paciente


@api_bp.route("/status")
def status():
    return jsonify({"status": "online", "versao": "1.0.0", "timestamp": datetime.now().isoformat()})


@api_bp.route("/sync/upload", methods=["POST"])
@login_required
def sync_upload():
    """
    Recebe lista de formulários preenchidos offline e persiste no servidor.
    Suporta dois tipos pelo campo 'tipo': 'hanseniase' (padrão) e 'avaliacao'.
    """
    data = request.get_json(silent=True)
    if not data or "formularios" not in data:
        return jsonify({"erro": "Payload inválido."}), 400

    salvos = 0
    erros  = []

    for item in data["formularios"]:
        try:
            uuid = item.get("uuid_offline")
            tipo = item.get("tipo", "hanseniase")

            if tipo == "avaliacao":
                # ── Avaliação genérica (PlanoFormulario) ──
                if uuid and AvaliacaoDoenca.query.filter_by(uuid_offline=uuid).first():
                    continue
                paciente    = _salvar_paciente(item)
                data_preen  = _parse_dt(item.get("data_preenchimento"))
                plano_id    = item.get("plano_id")
                perguntas   = []
                if plano_id:
                    plano = PlanoFormulario.query.get(plano_id)
                    if plano and plano.perguntas_json:
                        perguntas = json.loads(plano.perguntas_json)

                aval = AvaliacaoDoenca(
                    uuid_offline=uuid,
                    doenca=item.get("doenca", ""),
                    plano_id=plano_id,
                    paciente_id=paciente.id,
                    agente_id=current_user.id,
                    dados_json=json.dumps(item.get("respostas", {})),
                    observacoes=item.get("observacoes", ""),
                    cidade=item.get("cidade", ""),
                    unidade_saude_form=item.get("unidade_saude_form", ""),
                    data_preenchimento=data_preen,
                    sincronizado=True,
                    data_sincronizacao=datetime.now(),
                )
                aval.calcular_suspeicao(perguntas)
                db.session.add(aval)
                salvos += 1

            else:
                # ── Hanseníase (legado) ──
                if uuid and FormularioHanseniase.query.filter_by(uuid_offline=uuid).first():
                    continue
                paciente   = _salvar_paciente(item)
                data_preen = _parse_dt(item.get("data_preenchimento"))

                form = FormularioHanseniase(
                    uuid_offline=uuid,
                    paciente_id=paciente.id,
                    agente_id=current_user.id,
                    dormencia_maos_pes=item.get("dormencia_maos_pes", False),
                    formigamentos=item.get("formigamentos", False),
                    areas_adormecidas_pele=item.get("areas_adormecidas_pele", False),
                    caimbras=item.get("caimbras", False),
                    sensacao_picadas=item.get("sensacao_picadas", False),
                    manchas_pele=item.get("manchas_pele", False),
                    dor_nervos=item.get("dor_nervos", False),
                    carocos_corpo=item.get("carocos_corpo", False),
                    inchaço_maos_pes=item.get("inchaco_maos_pes", False),
                    inchaco_resto=item.get("inchaco_resto", False),
                    fraqueza_maos=item.get("fraqueza_maos", False),
                    fraqueza_pes=item.get("fraqueza_pes", False),
                    perda_cilios_sobrancelhas=item.get("perda_cilios_sobrancelhas", False),
                    historico_familiar=item.get("historico_familiar", False),
                    observacoes=item.get("observacoes", ""),
                    cidade=item.get("cidade", "Guarapuava"),
                    unidade_saude_form=item.get("unidade_saude_form", ""),
                    data_preenchimento=data_preen,
                    sincronizado=True,
                    data_sincronizacao=datetime.now(),
                )
                form.calcular_suspeicao()
                db.session.add(form)
                salvos += 1

        except Exception as e:
            erros.append(str(e))

    db.session.commit()

    try:
        _log_sync(
            agente_id=current_user.id,
            tipo="upload",
            enviados=len(data["formularios"]),
            recebidos=salvos,
            status="sucesso" if not erros else "parcial",
            msg="; ".join(erros) if erros else "OK",
            ip=request.remote_addr,
        )
    except Exception:
        pass

    return jsonify({"salvos": salvos, "erros": erros, "total_enviado": len(data["formularios"])})


@api_bp.route("/sync/check")
@login_required
def sync_check():
    """Retorna UUIDs já sincronizados (hanseníase + avaliações genéricas)."""
    uuids_h = [f.uuid_offline for f in
               FormularioHanseniase.query.filter_by(agente_id=current_user.id)
               .filter(FormularioHanseniase.uuid_offline.isnot(None))
               .with_entities(FormularioHanseniase.uuid_offline).all()]
    uuids_a = [f.uuid_offline for f in
               AvaliacaoDoenca.query.filter_by(agente_id=current_user.id)
               .filter(AvaliacaoDoenca.uuid_offline.isnot(None))
               .with_entities(AvaliacaoDoenca.uuid_offline).all()]
    return jsonify({"uuids_sincronizados": uuids_h + uuids_a})


@api_bp.route("/planos-ativos")
@login_required
def planos_ativos():
    """Retorna os planos ativos em JSON — usado pelo SW/offline para montar formulários."""
    from models import Doenca
    planos = (PlanoFormulario.query.filter_by(ativo=True)
              .join(Doenca).filter(Doenca.ativo == True)
              .order_by(Doenca.nome, PlanoFormulario.titulo).all())
    return jsonify([{
        "id": p.id,
        "titulo": p.titulo,
        "doenca": p.doenca.nome,
        "doenca_codigo": p.doenca.codigo,
        "perguntas": json.loads(p.perguntas_json) if p.perguntas_json else [],
    } for p in planos])
