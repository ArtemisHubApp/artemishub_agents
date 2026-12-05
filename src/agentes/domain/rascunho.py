"""Agente de Análise: as variáveis do prompt (o texto do prompt mora só no Langfuse) e o rascunho padrão, sem LLM."""

from __future__ import annotations

from src.agentes.domain.formatacao import brl, pct
from src.agentes.domain.modelos import DadosSalariais, FaixaSalarial, PedidoDeRascunho

RACAS = {"branca": "brancas", "preta": "pretas", "parda": "pardas", "amarela": "amarelas", "indigena": "indígenas"}
REGIOES = {"norte": "Norte", "nordeste": "Nordeste", "centro_oeste": "Centro-Oeste", "sudeste": "Sudeste",
           "sul": "Sul", "brasil": "Brasil"}
FALTANDO = {"estado": "o estado", "escolaridade": "a escolaridade", "experiencia": "o tempo de experiência"}

LIMITE_TRECHO = 280

# Variáveis do prompt chat `artemis/analise-resposta` no Langfuse ({{pergunta}}, {{ocupacao}}...).
VARIAVEIS_DO_PROMPT = ("pergunta", "ocupacao", "dados_salariais", "evidencias", "correcao")


def _linhas_salariais(dados: DadosSalariais | None) -> list[str]:
    if not dados or not dados.get("suficiente"):
        return ["Sem dados salariais suficientes para esse recorte."]
    local = "Brasil" if dados["uf_usada"] == "BR" else dados["uf_usada"]
    grupo = f"{dados['cbo_familia_nome']} (família {dados['cbo_familia']})"
    linhas = [f"Grupo da CBO: {grupo}, {local}, RAIS {dados['ano']}."]
    rotulos = {"feminino": "Mulheres", "masculino": "Homens", "todos": "Todas as pessoas"}
    for sexo, n in dados["por_sexo"].items():
        linha = (f"{rotulos[sexo]}: mediana {brl(n['p50'])}, faixa do meio de {brl(n['p25'])} a {brl(n['p75'])}, "
                 f"{n['n']} vínculos")
        if n.get("p50_tempo_integral") is not None:
            linha += f", mediana em tempo integral (40 h ou mais) {brl(n['p50_tempo_integral'])}"
        linhas.append(linha + ".")
    diferenca = dados.get("diferenca_bruta_mediana_pct")
    if diferenca is not None:
        sentido = "abaixo" if diferenca > 0 else "acima"
        linhas.append(f"Diferença bruta entre as medianas de mulheres e homens: {pct(diferenca)} ({sentido} delas).")
    faixa = dados.get("faixa")
    geral = dados["por_sexo"].get("todos")
    if faixa:
        linhas += _linhas_da_faixa(faixa)
    elif dados.get("faixa_faltando"):
        faltam = [FALTANDO[f] for f in dados["faixa_faltando"] if f in FALTANDO]
        if faltam:
            linhas.append("Faixa para negociar do perfil dela: ainda não calculada; falta saber "
                          + _juntar(faltam) + ".")
    if geral and not faixa:
        linhas.append(f"Referência provisória para negociar (mediana geral nesta ocupação e UF): {brl(geral['p50'])}.")
    informado = dados.get("salario_informado")
    if informado:
        linhas.append(f"Salário informado: {brl(informado['valor'])}.")
        for chave, rotulo in (("feminino", "das mulheres"), ("masculino", "dos homens"), ("todos", "geral")):
            valor = informado.get(f"vs_mediana_{chave}_pct")
            if valor is not None:
                linhas.append(f"Ele está {pct(valor)} {'acima' if valor >= 0 else 'abaixo'} da mediana {rotulo}.")
    linhas += [f"Aviso: {aviso}" for aviso in dados.get("avisos", [])]
    return linhas


def _faixa_em_texto(f: dict[str, float]) -> str:
    return f"de {brl(f['p25'])} a {brl(f['p75'])} (meio da faixa: {brl(f['p50'])})"


def _juntar(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def _linhas_da_faixa(faixa: FaixaSalarial) -> list[str]:
    """A faixa do modelo para o prompt da Análise: os mesmos números que a Validação aceita.

    Decisão do grupo (#102): a resposta mostra a faixa para negociar e a comparação com o salário dela. O grupo de
    referência, a faixa de mercado e a diferença por raça são detalhes, só para quando ela pedir.
    """
    grupo = faixa["grupo_referencia"]
    linhas = [
        f"Faixa para negociar (modelo do Artemis treinado na RAIS {faixa['ano']}, base de 40 h, valores de "
        f"{faixa['mes_referencia']}): {_faixa_em_texto(faixa['referencia'])}.",
        f"Detalhes (só se ela pedir; não use na resposta de agora): a faixa para negociar é o que ganham {grupo} com "
        f"o mesmo perfil. Faixa de mercado (mulheres com o mesmo perfil, base de 40 h): "
        f"{_faixa_em_texto(faixa['mercado'])}; o meio da faixa para negociar passa o dela em "
        f"{pct(faixa['diferenca_pct'])}.",
    ]
    if faixa.get("na_jornada"):
        horas = f"{faixa['horas_semanais']:g}".replace(".", ",")
        linhas.append(f"Na jornada informada de {horas} h por semana: para negociar "
                      f"{_faixa_em_texto(faixa['na_jornada']['referencia'])}; mercado "
                      f"{_faixa_em_texto(faixa['na_jornada']['mercado'])}.")
    comparacao = faixa.get("salario_informado")
    if comparacao:
        base = "na jornada informada" if comparacao["base"] == "jornada" else "supondo 40 h por semana"
        partes = [f"{pct(v)} {'acima' if v >= 0 else 'abaixo'} do meio da faixa {rotulo}"
                  for v, rotulo in ((comparacao["vs_referencia_pct"], "para negociar"),
                                    (comparacao["vs_mercado_pct"], "de mercado"))]
        linhas.append(f"Salário informado, {base}: " + " e ".join(partes) + ".")
    racas = faixa.get("diferenca_bruta_por_raca", [])
    if racas:
        partes = [f"{RACAS.get(r['raca'], r['raca'])} {pct(r['diferenca_pct'])} "
                  f"{'abaixo' if r['diferenca_pct'] < 0 else 'acima'} "
                  f"({REGIOES.get(r['abrangencia'], r['abrangencia'])})"
                  for r in racas]
        linhas.append(f"Detalhes (só se ela pedir): diferença bruta por raça (mediana das mulheres de cada raça "
                      f"contra a de {grupo}, nesta "
                      f"família da CBO): {'; '.join(partes)}. {faixa['aviso_diferenca_bruta']}")
    linhas += [f"Aviso da faixa: {aviso}" for aviso in faixa.get("avisos", [])]
    return linhas


def _paragrafo_da_faixa(faixa: FaixaSalarial) -> str:
    """A faixa para negociar em frases fixas, sem o grupo de referência nem o mercado (decisão do grupo, #102)."""
    na_jornada = faixa.get("na_jornada")
    referencia = na_jornada["referencia"] if na_jornada else faixa["referencia"]
    onde = (f"na sua jornada de {faixa['horas_semanais']:g} h por semana".replace(".", ",") if na_jornada
            else "na base de 40 h por semana")
    texto = f"Para o seu perfil, a faixa para negociar vai {_faixa_em_texto(referencia)}, {onde} [RAIS]."
    comparacao = faixa.get("salario_informado")
    if comparacao:
        v = comparacao["vs_referencia_pct"]
        sentido = "acima" if v >= 0 else "abaixo"
        texto += f" O seu salário está {pct(v)} {sentido} do meio da faixa para negociar [RAIS]."
    return texto


def variaveis_do_prompt(pedido: PedidoDeRascunho) -> dict[str, str]:
    """Valores das variáveis do prompt da Análise. Cada fonte de dados vai entre delimitadores no prompt."""
    evidencias = "\n".join(
        f"[{e.id}] {e.titulo}" + (f", {e.artigo}" if e.artigo else "") + (f", página {e.pagina}" if e.pagina else "")
        + f"\n{e.texto[:1200]}"
        for e in pedido.evidencias
    ) or "Nenhuma evidência recuperada."
    return {
        "pergunta": pedido.pergunta,
        "ocupacao": pedido.parametros.ocupacao or "",
        "dados_salariais": "\n".join(_linhas_salariais(pedido.dados_salariais)),
        "evidencias": evidencias,
        "correcao": pedido.motivo_reprovacao or "",
    }


def _trecho(texto: str) -> str:
    limpo = " ".join(texto.split())
    return limpo if len(limpo) <= LIMITE_TRECHO else limpo[:LIMITE_TRECHO].rsplit(" ", 1)[0] + "…"


def rascunho_padrao(pedido: PedidoDeRascunho) -> str:
    """Rascunho sem LLM: os mesmos fatos, em frases fixas. Usado quando o LLM não está configurado."""
    paragrafos: list[str] = []
    dados = pedido.dados_salariais
    if pedido.intencao.salario and dados and dados.get("suficiente"):
        por_sexo = dados["por_sexo"]
        local = "no Brasil" if dados["uf_usada"] == "BR" else f"em {dados['uf_usada']}"
        if {"feminino", "masculino"} <= por_sexo.keys():
            f, m = por_sexo["feminino"], por_sexo["masculino"]
            paragrafos.append(
                f"Para {dados['cbo_familia_nome'].lower()} {local}, a mediana salarial das mulheres é {brl(f['p50'])} "
                f"e a dos homens é {brl(m['p50'])}, segundo a RAIS {dados['ano']} [RAIS]."
            )
        else:
            todos = por_sexo.get("todos") or next(iter(por_sexo.values()))
            paragrafos.append(f"Para {dados['cbo_familia_nome'].lower()} {local}, a mediana salarial é "
                              f"{brl(todos['p50'])}, segundo a RAIS {dados['ano']} [RAIS].")
        diferenca = dados.get("diferenca_bruta_mediana_pct")
        if diferenca is not None:
            sentido = "abaixo" if diferenca > 0 else "acima"
            paragrafos.append(
                f"A mediana das mulheres fica {pct(diferenca)} {sentido} da dos homens. É uma diferença bruta: "
                "não controla escolaridade, tempo de casa nem jornada, mas mostra desigualdade no grupo [RAIS]."
            )
        informado = dados.get("salario_informado")
        if informado:
            comparacoes = [
                f"{pct(v)} {'acima' if v >= 0 else 'abaixo'} da mediana {rotulo}"
                for chave, rotulo in (("feminino", "das mulheres"), ("masculino", "dos homens"))
                if (v := informado.get(f"vs_mediana_{chave}_pct")) is not None
            ]
            paragrafos.append(f"O salário que você informou, {brl(informado['valor'])}, está "
                              + " e ".join(comparacoes) + " [RAIS].")
        faixa = dados.get("faixa")
        if faixa:
            paragrafos.append(_paragrafo_da_faixa(faixa))
    if pedido.intencao.direitos:
        for evidencia in pedido.evidencias[:2]:
            referencia = evidencia.titulo + (f", {evidencia.artigo}" if evidencia.artigo else "")
            paragrafos.append(f"Sobre seus direitos, {referencia} diz: “{_trecho(evidencia.texto)}” [{evidencia.id}].")
    return "\n\n".join(paragrafos)
