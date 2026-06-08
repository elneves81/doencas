from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from triagem_doacao import avaliar_triagem_doacao, is_doacao_sangue_code

db = SQLAlchemy()


class Usuario(UserMixin, db.Model):
    __tablename__ = "usuarios"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    nome_completo = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(150))
    perfil = db.Column(db.String(20), nullable=False, default="agente")  # superadmin | admin | coordenador | agente
    ativo = db.Column(db.Boolean, default=True)
    unidade_saude = db.Column(db.String(200))
    senha_hash = db.Column(db.String(256))  # fallback local sem LDAP
    criado_em = db.Column(db.DateTime, default=datetime.now)
    ultimo_acesso = db.Column(db.DateTime)

    formularios = db.relationship("FormularioHanseniase", backref="agente", lazy="dynamic")
    avaliacoes = db.relationship("AvaliacaoDoenca", backref="agente_avaliador", lazy="dynamic")

    def __repr__(self):
        return f"<Usuario {self.username}>"

    def is_superadmin(self):
        return self.perfil == "superadmin"

    def is_admin(self):
        """True para qualquer perfil com acesso ao painel administrativo."""
        return self.perfil in ("admin", "superadmin", "coordenador")

    def is_coordenador(self):
        """True apenas para coordenador de unidade."""
        return self.perfil == "coordenador"

    def is_full_admin(self):
        """True para admin e superadmin (exclui coordenador)."""
        return self.perfil in ("admin", "superadmin")


class Paciente(db.Model):
    __tablename__ = "pacientes"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(200), nullable=False)
    idade = db.Column(db.Integer)
    endereco = db.Column(db.String(300))
    telefone = db.Column(db.String(20))
    cep = db.Column(db.String(10))
    cpf = db.Column(db.String(14), unique=True)
    data_nascimento = db.Column(db.Date)
    unidade_saude = db.Column(db.String(200))
    criado_em = db.Column(db.DateTime, default=datetime.now)
    criado_por = db.Column(db.Integer, db.ForeignKey("usuarios.id"))

    formularios_hanseniase = db.relationship("FormularioHanseniase", backref="paciente", lazy="dynamic")
    avaliacoes = db.relationship("AvaliacaoDoenca", backref="paciente", lazy="dynamic")

    def __repr__(self):
        return f"<Paciente {self.nome}>"


class FormularioHanseniase(db.Model):
    __tablename__ = "formularios_hanseniase"

    id = db.Column(db.Integer, primary_key=True)
    uuid_offline = db.Column(db.String(36), unique=True)  # UUID gerado offline no tablet

    paciente_id = db.Column(db.Integer, db.ForeignKey("pacientes.id"), nullable=False)
    agente_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)

    # Dados do formulário
    dormencia_maos_pes = db.Column(db.Boolean, default=False)
    formigamentos = db.Column(db.Boolean, default=False)
    areas_adormecidas_pele = db.Column(db.Boolean, default=False)
    caimbras = db.Column(db.Boolean, default=False)
    sensacao_picadas = db.Column(db.Boolean, default=False)
    manchas_pele = db.Column(db.Boolean, default=False)
    dor_nervos = db.Column(db.Boolean, default=False)
    carocos_corpo = db.Column(db.Boolean, default=False)
    inchaço_maos_pes = db.Column(db.Boolean, default=False)
    inchaco_resto = db.Column(db.Boolean, default=False)
    fraqueza_maos = db.Column(db.Boolean, default=False)
    fraqueza_pes = db.Column(db.Boolean, default=False)
    perda_cilios_sobrancelhas = db.Column(db.Boolean, default=False)
    historico_familiar = db.Column(db.Boolean, default=False)

    # Localização
    cidade = db.Column(db.String(100), default="Guarapuava")
    unidade_saude_form = db.Column(db.String(300))

    # Contagem de positivos
    total_positivos = db.Column(db.Integer, default=0)
    nivel_suspeicao = db.Column(db.String(20))  # baixo | medio | alto

    observacoes = db.Column(db.Text)
    status = db.Column(db.String(20), default="pendente")  # pendente | revisado | recebido | sincronizado | descartado

    # Controle offline/online
    sincronizado = db.Column(db.Boolean, default=False)
    data_preenchimento = db.Column(db.DateTime, nullable=False)
    data_sincronizacao = db.Column(db.DateTime)
    criado_em = db.Column(db.DateTime, default=datetime.now)

    def calcular_suspeicao(self):
        # Perguntas 1-13 valem 1 ponto; pergunta 14 (histórico familiar) vale 2 pontos
        campos_simples = [
            self.dormencia_maos_pes, self.formigamentos, self.areas_adormecidas_pele,
            self.caimbras, self.sensacao_picadas, self.manchas_pele, self.dor_nervos,
            self.carocos_corpo, self.inchaço_maos_pes, self.inchaco_resto,
            self.fraqueza_maos, self.fraqueza_pes, self.perda_cilios_sobrancelhas,
        ]
        total = sum(1 for c in campos_simples if c)
        if self.historico_familiar:
            total += 2  # peso 2
        self.total_positivos = total
        if total == 0:
            self.nivel_suspeicao = "nenhum"
        elif total <= 3:
            self.nivel_suspeicao = "baixo"
        elif total <= 7:
            self.nivel_suspeicao = "medio"
        else:
            self.nivel_suspeicao = "alto"
        return self.nivel_suspeicao


class AvaliacaoDoenca(db.Model):
    """Avaliação genérica gerada a partir de um PlanoFormulario."""
    __tablename__ = "avaliacoes_doencas"

    id = db.Column(db.Integer, primary_key=True)
    uuid_offline = db.Column(db.String(36), unique=True)

    doenca = db.Column(db.String(50), nullable=False)  # código da doença: dengue, tuberculose...
    plano_id = db.Column(db.Integer, db.ForeignKey("planos_formulario.id", name="fk_avaliacao_plano"), nullable=True)
    paciente_id = db.Column(db.Integer, db.ForeignKey("pacientes.id"), nullable=False)
    agente_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)

    dados_json = db.Column(db.Text)  # JSON: {campo: valor, ...}
    total_positivos = db.Column(db.Integer, default=0)
    nivel_suspeicao = db.Column(db.String(20))
    observacoes = db.Column(db.Text)
    status = db.Column(db.String(20), default="pendente")

    cidade = db.Column(db.String(100))
    unidade_saude_form = db.Column(db.String(300))

    sincronizado = db.Column(db.Boolean, default=False)
    data_preenchimento = db.Column(db.DateTime, nullable=False)
    data_sincronizacao = db.Column(db.DateTime)
    criado_em = db.Column(db.DateTime, default=datetime.now)

    plano = db.relationship("PlanoFormulario", foreign_keys=[plano_id])

    def calcular_suspeicao(self, perguntas):
        """Calcula suspeição baseado nas respostas booleanas."""
        import json as _json
        respostas = _json.loads(self.dados_json) if self.dados_json else {}

        # Fluxo especial: triagem de aptidao para doacao de sangue.
        if is_doacao_sangue_code(self.doenca):
            triagem = avaliar_triagem_doacao(respostas)
            self.total_positivos = triagem["total_bloqueios"]
            self.nivel_suspeicao = triagem["nivel_suspeicao"]
            return self.nivel_suspeicao

        bool_qs = [p for p in perguntas if p.get("tipo") == "boolean"]
        if not bool_qs:
            self.total_positivos = 0
            self.nivel_suspeicao = "nenhum"
            return "nenhum"
        total = len(bool_qs)
        positivos = sum(1 for p in bool_qs if respostas.get(p["campo"]) is True)
        self.total_positivos = positivos
        ratio = positivos / total
        if positivos == 0:
            self.nivel_suspeicao = "nenhum"
        elif ratio <= 0.30:
            self.nivel_suspeicao = "baixo"
        elif ratio <= 0.60:
            self.nivel_suspeicao = "medio"
        else:
            self.nivel_suspeicao = "alto"
        return self.nivel_suspeicao


class Doenca(db.Model):
    """Catálogo de doenças suportadas pelo sistema."""
    __tablename__ = "doencas"

    id        = db.Column(db.Integer, primary_key=True)
    nome      = db.Column(db.String(100), unique=True, nullable=False)
    codigo    = db.Column(db.String(30), unique=True, nullable=False)  # slug: 'hanseniase', 'dengue'
    descricao = db.Column(db.Text)
    ativo     = db.Column(db.Boolean, default=True)
    criado_em = db.Column(db.DateTime, default=datetime.now)

    planos = db.relationship("PlanoFormulario", backref="doenca", lazy="dynamic")

    def __repr__(self):
        return f"<Doenca {self.codigo}>"


class PlanoFormulario(db.Model):
    """Plano de perguntas/triagem para uma doença."""
    __tablename__ = "planos_formulario"

    id             = db.Column(db.Integer, primary_key=True)
    doenca_id      = db.Column(db.Integer, db.ForeignKey("doencas.id"), nullable=False)
    titulo         = db.Column(db.String(200), nullable=False)
    descricao      = db.Column(db.Text)
    perguntas_json = db.Column(db.Text)  # JSON: [{"campo":"...","label":"...","tipo":"boolean|text|number"}]
    ativo          = db.Column(db.Boolean, default=True)
    criado_em      = db.Column(db.DateTime, default=datetime.now)

    def __repr__(self):
        return f"<PlanoFormulario {self.titulo}>"


class LogSincronizacao(db.Model):
    __tablename__ = "logs_sincronizacao"

    id = db.Column(db.Integer, primary_key=True)
    agente_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"))
    tipo = db.Column(db.String(30))  # upload | download
    registros_enviados = db.Column(db.Integer, default=0)
    registros_recebidos = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20))  # sucesso | erro
    mensagem = db.Column(db.Text)
    ip_origem = db.Column(db.String(45))
    data_hora = db.Column(db.DateTime, default=datetime.now)


class UnidadeSaude(db.Model):
    __tablename__ = "unidades_saude"

    id         = db.Column(db.Integer, primary_key=True)
    cnes       = db.Column(db.String(20), unique=True, nullable=False)
    nome       = db.Column(db.String(300), nullable=False)
    gestora    = db.Column(db.String(300))
    ativo      = db.Column(db.Boolean, default=True)
    criado_em  = db.Column(db.DateTime, default=datetime.now)
    latitude   = db.Column(db.Float, nullable=True)
    longitude  = db.Column(db.Float, nullable=True)

    def __repr__(self):
        return f"<UnidadeSaude {self.cnes} {self.nome}>"
