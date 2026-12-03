"""Grafo LangGraph do protótipo: Orquestrador → (Pesquisa ∥ Análise/dados) → Análise/síntese → Validação → resposta.

O roteamento é código, nunca decisão do LLM. Cada nó escreve só nos seus campos do estado.
"""

from __future__ import annotations

import operator
from dataclasses import asdict
from typing import Annotated, Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from src.agentes.application.portas import (
    BuscadorDeDireitos,
    ConsultaSalarial,
    FonteIndisponivel,
    MemoriaDaConversa,
    Rastreador,
    RastreadorNulo,
    Redator,
)
from src.agentes.domain.guardrail import verificar_entrada
from src.agentes.domain.intencao import (
    compara_pagamento,
    conceitos_da_comparacao,
    extrair_salario,
    extrair_uf,
    grupos_de_ocupacao,
    interpretar,
    nome_cobre,
    termo_de_ocupacao,
)
from src.agentes.domain.modelos import (
    DadosSalariais,
    Evidencia,
    Intencao,
    Lembranca,
    Parametros,
    PedidoDeRascunho,
    Validacao,
)
from src.agentes.domain.resposta import (
    MSG_FORA_DE_ESCOPO,
    formatar_abstencao,
    formatar_resposta,
    mensagem_de_pergunta,
)
from src.agentes.domain.validacao import normalizar_citacoes, validar

TEMA_IGUALDADE = "igualdade salarial entre mulheres e homens na mesma função"
TOP_K = 5
MAX_TENTATIVAS = 2  # a primeira e mais uma, se a Validação reprovar


class Estado(TypedDict, total=False):
    pergunta: str
    sessao: str | None
    lembranca: Lembranca | None  # a que veio no pedido (API)
    lembranca_nova: Lembranca | None  # a que o pedido gerou; None quando não muda a memória
    bloqueio: str | None
    intencao: Intencao
    parametros: Parametros
    evidencias: list[Evidencia]
    falha_pesquisa: str | None
    dados_salariais: DadosSalariais | None
    rascunho: str
    validacao: Validacao
    tentativas: int
    resposta_final: str
    pergunta_ao_usuario: str | None  # texto fixo quando falta o cargo; vai direto para a resposta
    pergunta_pendente: str | None
    salario_a_lembrar: float | None  # o da pergunta ou o lembrado; só código usa
    passos: Annotated[list[str], operator.add]


def construir_grafo(
    buscador: BuscadorDeDireitos,
    consulta: ConsultaSalarial,
    redator: Redator,
    rastreador: Rastreador | None = None,
    memoria: MemoriaDaConversa | None = None,
) -> Any:
    """Monta e compila o grafo. As dependências chegam prontas (a montagem fica em `demo.py`)."""
    rastreio = rastreador or RastreadorNulo()

    def orquestrador(estado: Estado) -> dict[str, Any]:
        pergunta = estado["pergunta"]
        with rastreio.etapa("verificar-entrada", "guardrail", {"pergunta": pergunta}) as etapa:
            bloqueio = verificar_entrada(pergunta)
            etapa.registrar({"bloqueada": bloqueio is not None, "mensagem": bloqueio})
        if bloqueio:
            return {"bloqueio": bloqueio, "passos": ["orquestrador: pergunta bloqueada pelo guardrail"]}
        sessao = estado.get("sessao")
        lembranca = estado.get("lembranca")
        if lembranca is None and memoria and sessao:
            lembranca = memoria.recuperar(sessao)
        intencao, uf, termo = interpretar(pergunta), extrair_uf(pergunta), termo_de_ocupacao(pergunta)
        grupos_ocupacao = grupos_de_ocupacao(pergunta)
        achadas = []
        if termo and (intencao.salario or lembranca):
            achadas = (consulta.buscar_ocupacao_por_grupos(grupos_ocupacao) if grupos_ocupacao
                       else consulta.buscar_ocupacao(termo))
        herdados: list[str] = []
        if compara_pagamento(pergunta) and not intencao.salario:
            achadas = _ocupacoes_citadas(pergunta)
            intencao = Intencao(bool(achadas), True)  # a lei sempre; os números só com ocupação reconhecida
        # "e no DF?": sem tema próprio, mas com lugar ou ocupação, continua o assunto da pergunta anterior
        if intencao.fora_de_escopo and lembranca and (uf or achadas):
            intencao = Intencao(lembranca.salario, lembranca.direitos)
            herdados.append("intenção")
        familia, nome, ocupacao = None, None, None
        if intencao.salario and achadas:
            familia, nome, ocupacao = achadas[0]["cbo_familia"], achadas[0]["cbo_familia_nome"], achadas[0]["cbo_nome"]
        elif intencao.salario and lembranca and lembranca.cbo_familia:
            familia, nome, ocupacao = lembranca.cbo_familia, lembranca.cbo_familia_nome, lembranca.ocupacao
            herdados.append("ocupação")
        if not uf and lembranca and lembranca.uf != "BR" and not intencao.fora_de_escopo:
            uf = lembranca.uf
            herdados.append("UF")
        salario = extrair_salario(pergunta)
        a_lembrar = salario if salario is not None else lembranca.salario_informado if lembranca else None
        # o salário lembrado só vale para a mesma ocupação (ou para a resposta ao que foi perguntado)
        mesma_ocupacao = bool(familia) and lembranca is not None and familia == lembranca.cbo_familia
        if salario is None and lembranca and (lembranca.pergunta_pendente or mesma_ocupacao):
            salario = lembranca.salario_informado
        parametros = Parametros(termo, familia, nome, uf or "BR", salario, ocupacao=ocupacao)
        if intencao.salario and not intencao.direitos and not familia:
            pendente = "cargo" if uf else "cargo_uf"
            return {"bloqueio": None, "intencao": intencao, "parametros": parametros, "tentativas": 0,
                    "pergunta_pendente": pendente, "salario_a_lembrar": a_lembrar,
                    "validacao": Validacao(True),  # texto fixo: nada a validar
                    "pergunta_ao_usuario": mensagem_de_pergunta(salario_conhecido=a_lembrar is not None),
                    "passos": [f"orquestrador: salário sem cargo reconhecido; pergunta {pendente.replace('_', ' e ')}"]}
        temas = [t for t, pedido in (("salário", intencao.salario), ("direitos", intencao.direitos)) if pedido]
        passo = f"orquestrador: intenção {' + '.join(temas) or 'fora de escopo'}"
        if intencao.salario:
            familia_texto = f"família {familia}: {nome}" if familia else "família não encontrada"
            passo += f"; ocupação {ocupacao or termo} ({familia_texto}), UF {parametros.uf}"
        if herdados:
            passo += f" ({', '.join(herdados)} {'lembradas' if len(herdados) > 1 else 'lembrada'} da conversa)"
        return {"bloqueio": None, "intencao": intencao, "parametros": parametros, "tentativas": 0,
                "salario_a_lembrar": a_lembrar, "passos": [passo]}

    def _ocupacoes_citadas(pergunta: str) -> list[dict[str, str]]:
        """Ocupações cujo nome cobre tudo o que sobra da pergunta; na dúvida, nenhuma."""
        conceitos = conceitos_da_comparacao(pergunta)
        if not conceitos:
            return []
        candidatas = consulta.buscar_ocupacao_por_grupos(conceitos)
        return [c for c in candidatas if nome_cobre(c["cbo_nome"], conceitos)]

    def rotear_entrada(estado: Estado) -> str | list[str]:
        intencao = estado.get("intencao")
        if estado.get("bloqueio") or intencao is None or intencao.fora_de_escopo or estado.get("pergunta_ao_usuario"):
            return "resposta"
        return [no for no, ativo in (("pesquisa", intencao.direitos), ("analise_dados", intencao.salario)) if ativo]

    def pesquisa(estado: Estado) -> dict[str, Any]:
        # Pergunta só sobre direitos: busca pela própria pergunta. Pergunta mista: pelo tema de igualdade salarial.
        tema = TEMA_IGUALDADE if estado["intencao"].salario else estado["pergunta"]
        with rastreio.etapa("buscar-direitos", "retriever", {"tema": tema, "top_k": TOP_K}) as etapa:
            try:
                evidencias = buscador.buscar(tema, TOP_K)
            except FonteIndisponivel as erro:
                etapa.registrar({"erro": str(erro)}, {"falhou": True})
                return {"evidencias": [], "falha_pesquisa": str(erro), "passos": [f"pesquisa: falhou ({erro})"]}
            etapa.registrar([asdict(e) for e in evidencias], {"quantidade": len(evidencias)})
        titulos = "; ".join(f"{e.id} {e.titulo}" for e in evidencias) or "nenhum trecho"
        return {"evidencias": evidencias, "falha_pesquisa": None, "passos": [f"pesquisa: {titulos}"]}

    def analise_dados(estado: Estado) -> dict[str, Any]:
        parametros = estado["parametros"]
        if not parametros.cbo_familia:
            return {"dados_salariais": None, "passos": ["analise_dados: ocupação não encontrada na CBO"]}
        # o rastreio é um log: só diz se há salário, nunca o valor
        entrada = {"cbo_familia": parametros.cbo_familia, "uf": parametros.uf,
                   "salario_informado": parametros.salario is not None}
        with rastreio.etapa("consultar-rais", "tool", entrada) as etapa:
            dados = consulta.consultar(parametros.cbo_familia, parametros.uf, parametros.salario)
            etapa.registrar({**dados, "salario_informado": dados.get("salario_informado") is not None})
        if not dados.get("suficiente"):
            return {"dados_salariais": dados, "passos": ["analise_dados: sem vínculos suficientes"]}
        mulheres = dados["por_sexo"].get("feminino", {}).get("p50")
        homens = dados["por_sexo"].get("masculino", {}).get("p50")
        return {"dados_salariais": dados,
                "passos": [f"analise_dados: {dados['uf_usada']}, mediana mulheres {mulheres}, homens {homens}"]}

    def analise_sintese(estado: Estado, config: RunnableConfig) -> dict[str, Any]:
        validacao = estado.get("validacao")
        pedido = PedidoDeRascunho(
            pergunta=estado["pergunta"],
            intencao=estado["intencao"],
            parametros=estado["parametros"],
            dados_salariais=estado.get("dados_salariais"),
            evidencias=estado.get("evidencias", []),
            motivo_reprovacao=validacao.motivo if validacao and not validacao.aprovado else None,
        )
        # o texto normalizado é o que a Validação confere e o que vai para a resposta
        rascunho = normalizar_citacoes(redator.redigir(pedido, config))
        tentativa = estado.get("tentativas", 0) + 1
        return {"rascunho": rascunho, "passos": [f"analise_sintese: rascunho {tentativa} ({len(rascunho)} caracteres)"]}

    def validacao(estado: Estado) -> dict[str, Any]:
        rascunho, evidencias = estado["rascunho"], estado.get("evidencias", [])
        with rastreio.etapa("validar-rascunho", "evaluator", {"rascunho": rascunho}) as etapa:
            resultado = validar(rascunho, evidencias, estado.get("dados_salariais"))
            etapa.registrar(asdict(resultado))
        tentativas = estado.get("tentativas", 0) + 1
        veredito = "aprovado" if resultado.aprovado else f"reprovado ({resultado.motivo})"
        return {"validacao": resultado, "tentativas": tentativas, "passos": [f"validacao: {veredito}"]}

    def rotear_validacao(estado: Estado) -> str:
        if estado["validacao"].aprovado or estado["tentativas"] >= MAX_TENTATIVAS:
            return "resposta"
        return "analise_sintese"

    def resposta(estado: Estado) -> dict[str, Any]:
        if estado.get("bloqueio"):
            texto = estado["bloqueio"]
        elif estado["intencao"].fora_de_escopo:
            texto = MSG_FORA_DE_ESCOPO
        elif estado.get("pergunta_ao_usuario"):
            texto = estado["pergunta_ao_usuario"]
        elif estado["validacao"].aprovado:
            texto = formatar_resposta(estado["rascunho"], estado.get("evidencias", []), estado.get("dados_salariais"))
        else:
            texto = formatar_abstencao(estado.get("evidencias", []), estado.get("dados_salariais"))
        return {"resposta_final": texto, "lembranca_nova": _lembrar(estado),
                "passos": ["resposta: formatada pelo Orquestrador"]}

    def _lembrar(estado: Estado) -> Lembranca | None:
        """Intenção, ocupação, UF, salário informado e pendência; pergunta bloqueada ou fora de escopo não muda nada."""
        sessao, intencao, parametros = estado.get("sessao"), estado.get("intencao"), estado.get("parametros")
        if estado.get("bloqueio") or not intencao or intencao.fora_de_escopo:
            return None
        nova = Lembranca(intencao.salario, intencao.direitos, parametros.cbo_familia,
                         parametros.cbo_familia_nome, parametros.ocupacao, parametros.uf,
                         estado.get("pergunta_pendente"), estado.get("salario_a_lembrar"))
        if memoria and sessao:
            memoria.lembrar(sessao, nova)
        return nova

    grafo = StateGraph(Estado)
    for nome, funcao in (("orquestrador", orquestrador), ("pesquisa", pesquisa), ("analise_dados", analise_dados),
                         ("analise_sintese", analise_sintese), ("validacao", validacao), ("resposta", resposta)):
        grafo.add_node(nome, funcao)
    grafo.add_edge(START, "orquestrador")
    grafo.add_conditional_edges("orquestrador", rotear_entrada, ["pesquisa", "analise_dados", "resposta"])
    grafo.add_edge("pesquisa", "analise_sintese")
    grafo.add_edge("analise_dados", "analise_sintese")
    grafo.add_edge("analise_sintese", "validacao")
    grafo.add_conditional_edges("validacao", rotear_validacao, ["analise_sintese", "resposta"])
    grafo.add_edge("resposta", END)
    return grafo.compile()


def responder(grafo: Any, pergunta: str, config: RunnableConfig | None = None, sessao: str | None = None,
              lembranca: Lembranca | None = None) -> Estado:
    """Roda o grafo para uma pergunta e devolve o estado final (a resposta está em `resposta_final`)."""
    entrada = {"pergunta": pergunta, "sessao": sessao, "lembranca": lembranca, "passos": []}
    return grafo.invoke(entrada, config=config)
