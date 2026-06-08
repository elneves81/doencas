def _to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "sim", "s", "on", "yes"}
    return False


def _to_float(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        v = value.strip().replace(",", ".")
        if not v:
            return None
        try:
            return float(v)
        except ValueError:
            return None
    return None


def is_doacao_sangue_code(codigo):
    if not codigo:
        return False
    normalizado = str(codigo).strip().lower().replace("-", "_")
    if normalizado == "doacao_sangue":
        return True
    return "doacao" in normalizado and "sangue" in normalizado


def avaliar_triagem_doacao(respostas):
    """
    Retorna classificacao da triagem de doacao de sangue.

    Estrutura de retorno:
    {
      "classificacao": "apto|inapto_temporario|inapto_definitivo",
      "nivel_suspeicao": "nenhum|medio|alto",
      "total_bloqueios": int,
      "motivos_definitivos": [str],
      "motivos_temporarios": [str],
      "orientacoes_dia": [str],
      "contatos": [str],
      "endereco": str,
    }
    """
    respostas = respostas or {}

    motivos_definitivos = []
    motivos_temporarios = []

    idade_ok = _to_bool(respostas.get("idade_16_69"))
    primeira_doacao = _to_bool(respostas.get("primeira_doacao"))
    menor_autorizado = _to_bool(respostas.get("menor_autorizado"))
    peso = _to_float(respostas.get("peso_kg"))

    if not idade_ok:
        motivos_definitivos.append("Fora da faixa etaria permitida (16 a 69 anos).")

    if primeira_doacao and not _to_bool(respostas.get("primeira_doacao_ate_60")):
        motivos_definitivos.append("Primeira doacao deve ocorrer ate 60 anos.")

    if not menor_autorizado and _to_bool(respostas.get("menor_de_18")):
        motivos_temporarios.append("Menor de 18 anos sem autorizacao do responsavel.")

    if peso is not None:
        if peso < 50:
            motivos_definitivos.append("Peso abaixo de 50 kg.")
        elif peso > 150:
            motivos_temporarios.append("Peso fora da faixa operacional informada (51 a 150 kg).")

    if _to_bool(respostas.get("doenca_cardiaca_diabetes_hepatite")):
        motivos_definitivos.append("Doenca cardiaca, diabetes ou hepatite apos os 10 anos.")

    if _to_bool(respostas.get("tomou_vacina_30_dias")):
        tipo_vac = (respostas.get("tipo_vacina_30_dias") or "").strip().lower()
        if "raiva" in tipo_vac:
            motivos_temporarios.append("Vacina antirrabica recente (aguardar 12 meses).")
        else:
            motivos_temporarios.append("Vacina recente (aguardar 2 dias para vacinas de calendario).")

    if _to_bool(respostas.get("usa_insulina")):
        motivos_definitivos.append("Uso de insulina para diabetes.")

    if _to_bool(respostas.get("usa_anticoagulante")):
        motivos_definitivos.append("Uso de anticoagulantes.")

    if _to_bool(respostas.get("usa_remedio_cardiaco_arritmia")):
        motivos_definitivos.append("Tratamento para cardiopatia/arritmia grave.")

    if _to_bool(respostas.get("antibiotico_antiinflamatorio_14dias")):
        motivos_temporarios.append("Uso recente de antibiotico/anti-inflamatorio (aguardar 14 dias).")

    if _to_bool(respostas.get("usa_anabolizante")):
        motivos_temporarios.append("Uso de hormonio esteroide/anabolizante (aguardar 12 meses).")

    if _to_bool(respostas.get("ferritina_alterada")):
        ferritina_tipo = (respostas.get("ferritina_tipo") or "").strip().lower()
        if ferritina_tipo == "baixa":
            motivos_temporarios.append("Ferritina baixa (aguardar normalizacao).")
        # Ferritina alta segue apto conforme regra informada pelo usuario.

    if _to_bool(respostas.get("dengue_30_dias")):
        motivos_temporarios.append("Dengue nos ultimos 30 dias (aguardar 30 dias).")

    cirurgia_tipo = (respostas.get("cirurgia_tipo") or "").strip().lower()
    if cirurgia_tipo == "bariatrica":
        motivos_temporarios.append("Cirurgia bariatrica (aguardar minimo de 12 meses).")
    elif cirurgia_tipo == "pequeno_porte":
        motivos_temporarios.append("Cirurgia de pequeno porte (aguardar 3 meses).")
    elif cirurgia_tipo == "medio_grande_porte":
        motivos_temporarios.append("Cirurgia de medio/grande porte (aguardar 6 meses).")

    odontologico_tipo = (respostas.get("tratamento_odontologico_tipo") or "").strip().lower()
    if odontologico_tipo == "simples":
        motivos_temporarios.append("Tratamento odontologico simples (aguardar 7 dias).")
    elif odontologico_tipo == "cirurgia_grande_porte":
        motivos_temporarios.append("Cirurgia odontologica de grande porte (aguardar 6 meses).")

    if _to_bool(respostas.get("endoscopia_colonoscopia_6m")):
        motivos_temporarios.append("Endoscopia/colonoscopia recente (aguardar 6 meses).")

    if _to_bool(respostas.get("tatuagem_piercing_acupuntura_12m")):
        motivos_temporarios.append("Tatuagem/piercing/acupuntura/micropigmentacao recentes (aguardar 12 meses).")

    if _to_bool(respostas.get("novo_parceiro_6m")):
        motivos_temporarios.append("Novo parceiro(a) sexual nos ultimos 6 meses (aguardar 12 meses).")

    if motivos_definitivos:
        classificacao = "inapto_definitivo"
        nivel = "alto"
    elif motivos_temporarios:
        classificacao = "inapto_temporario"
        nivel = "medio"
    else:
        classificacao = "apto"
        nivel = "nenhum"

    return {
        "classificacao": classificacao,
        "nivel_suspeicao": nivel,
        "total_bloqueios": len(motivos_definitivos) + len(motivos_temporarios),
        "motivos_definitivos": motivos_definitivos,
        "motivos_temporarios": motivos_temporarios,
        "orientacoes_dia": [
            "Dormir pelo menos 6 horas na noite anterior.",
            "Vir alimentado e evitar alimentos gordurosos no dia anterior e no dia da doacao.",
            "Nao doar em jejum.",
            "Beber bastante liquido (minimo de 2 litros).",
            "Levar documento oficial com foto.",
            "Sem acompanhante/criancas.",
            "Em caso de desistenca, avisar com pelo menos 1 dia de antecedencia.",
        ],
        "contatos": [
            "(42) 98878-6311 - WhatsApp",
            "(42) 3621-3678 - Telefone",
        ],
        "endereco": "Rua Afonso Botelho, 134 - Trianon",
    }


def status_doacao_from_nivel(nivel):
    if nivel == "alto":
        return "INAPTO DEFINITIVO"
    if nivel == "medio":
        return "INAPTO TEMPORARIO"
    return "APTO"
