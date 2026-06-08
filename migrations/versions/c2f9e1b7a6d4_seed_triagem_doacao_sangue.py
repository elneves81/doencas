"""seed triagem doacao sangue

Revision ID: c2f9e1b7a6d4
Revises: 48123c195983
Create Date: 2026-06-03 09:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
import json


# revision identifiers, used by Alembic.
revision = "c2f9e1b7a6d4"
down_revision = "48123c195983"
branch_labels = None
depends_on = None


DOENCA_CODIGO = "doacao_sangue"
DOENCA_NOME = "Triagem para Doacao de Sangue"
PLANO_TITULO = "Questionario de Aptidao para Doacao de Sangue"


PERGUNTAS = [
    {"campo": "idade_16_69", "label": "Tem entre 16 e 69 anos?", "tipo": "boolean"},
    {"campo": "menor_de_18", "label": "Tem menos de 18 anos?", "tipo": "boolean"},
    {"campo": "menor_autorizado", "label": "Se menor de 18, possui autorizacao do responsavel?", "tipo": "boolean"},
    {"campo": "primeira_doacao", "label": "Esta sera a primeira doacao de sangue?", "tipo": "boolean"},
    {"campo": "primeira_doacao_ate_60", "label": "A primeira doacao foi/sera feita ate 60 anos?", "tipo": "boolean"},
    {"campo": "peso_kg", "label": "Peso atual (kg)", "tipo": "number"},
    {"campo": "doenca_cardiaca_diabetes_hepatite", "label": "Possui doenca cardiaca, diabetes ou hepatite apos os 10 anos?", "tipo": "boolean"},
    {"campo": "tomou_vacina_30_dias", "label": "Tomou alguma vacina nos ultimos 30 dias?", "tipo": "boolean"},
    {
        "campo": "tipo_vacina_30_dias",
        "label": "Qual vacina tomou?",
        "tipo": "select",
        "opcoes": [
            "Vacinas de calendario vacinal",
            "Vacina da raiva",
            "Outra vacina",
        ],
    },
    {"campo": "usa_insulina", "label": "Faz uso de insulina?", "tipo": "boolean"},
    {"campo": "usa_anticoagulante", "label": "Faz uso de anticoagulantes?", "tipo": "boolean"},
    {"campo": "usa_remedio_cardiaco_arritmia", "label": "Faz tratamento para cardiopatia/arritmia grave?", "tipo": "boolean"},
    {"campo": "antibiotico_antiinflamatorio_14dias", "label": "Usou antibiotico ou anti-inflamatorio recentemente?", "tipo": "boolean"},
    {"campo": "usa_anabolizante", "label": "Faz uso de hormonios esteroides/anabolizantes?", "tipo": "boolean"},
    {"campo": "ferritina_alterada", "label": "Possui alteracao de ferritina?", "tipo": "boolean"},
    {
        "campo": "ferritina_tipo",
        "label": "Tipo de alteracao da ferritina",
        "tipo": "select",
        "opcoes": ["baixa", "alta"],
    },
    {"campo": "dengue_30_dias", "label": "Teve dengue nos ultimos 30 dias?", "tipo": "boolean"},
    {
        "campo": "cirurgia_tipo",
        "label": "Fez cirurgia recentemente?",
        "tipo": "select",
        "opcoes": ["nao", "pequeno_porte", "medio_grande_porte", "bariatrica"],
    },
    {
        "campo": "tratamento_odontologico_tipo",
        "label": "Fez tratamento odontologico no ultimo mes?",
        "tipo": "select",
        "opcoes": ["nao", "simples", "cirurgia_grande_porte"],
    },
    {"campo": "endoscopia_colonoscopia_6m", "label": "Fez endoscopia/colonoscopia nos ultimos meses?", "tipo": "boolean"},
    {"campo": "tatuagem_piercing_acupuntura_12m", "label": "Fez tatuagem, piercing, acupuntura ou micropigmentacao nos ultimos 12 meses?", "tipo": "boolean"},
    {"campo": "novo_parceiro_6m", "label": "Teve novo parceiro(a) sexual nos ultimos 6 meses?", "tipo": "boolean"},
    {"campo": "ja_agendou_doacao", "label": "Ja agendou a doacao?", "tipo": "boolean"},
]


def upgrade():
    conn = op.get_bind()

    doenca_id = conn.execute(
        sa.text("SELECT id FROM doencas WHERE codigo = :codigo"),
        {"codigo": DOENCA_CODIGO},
    ).scalar()

    if not doenca_id:
        conn.execute(
            sa.text(
                """
                INSERT INTO doencas (nome, codigo, descricao, ativo, criado_em)
                VALUES (:nome, :codigo, :descricao, :ativo, CURRENT_TIMESTAMP)
                """
            ),
            {
                "nome": DOENCA_NOME,
                "codigo": DOENCA_CODIGO,
                "descricao": "Triagem de aptidao para doacao de sangue no hemocentro.",
                "ativo": True,
            },
        )
        doenca_id = conn.execute(
            sa.text("SELECT id FROM doencas WHERE codigo = :codigo"),
            {"codigo": DOENCA_CODIGO},
        ).scalar()

    plano_id = conn.execute(
        sa.text(
            "SELECT id FROM planos_formulario WHERE doenca_id = :doenca_id AND titulo = :titulo"
        ),
        {"doenca_id": doenca_id, "titulo": PLANO_TITULO},
    ).scalar()

    if not plano_id:
        conn.execute(
            sa.text(
                """
                INSERT INTO planos_formulario (doenca_id, titulo, descricao, perguntas_json, ativo, criado_em)
                VALUES (:doenca_id, :titulo, :descricao, :perguntas_json, :ativo, CURRENT_TIMESTAMP)
                """
            ),
            {
                "doenca_id": doenca_id,
                "titulo": PLANO_TITULO,
                "descricao": "Triagem com classificacao em apto, inapto temporario e inapto definitivo.",
                "perguntas_json": json.dumps(PERGUNTAS, ensure_ascii=False),
                "ativo": True,
            },
        )


def downgrade():
    conn = op.get_bind()

    doenca_id = conn.execute(
        sa.text("SELECT id FROM doencas WHERE codigo = :codigo"),
        {"codigo": DOENCA_CODIGO},
    ).scalar()

    if doenca_id:
        conn.execute(
            sa.text(
                "DELETE FROM planos_formulario WHERE doenca_id = :doenca_id AND titulo = :titulo"
            ),
            {"doenca_id": doenca_id, "titulo": PLANO_TITULO},
        )

        # Remove a doenca apenas se nao houver outros planos vinculados.
        restantes = conn.execute(
            sa.text("SELECT COUNT(1) FROM planos_formulario WHERE doenca_id = :doenca_id"),
            {"doenca_id": doenca_id},
        ).scalar() or 0
        if restantes == 0:
            conn.execute(
                sa.text("DELETE FROM doencas WHERE id = :id"),
                {"id": doenca_id},
            )
