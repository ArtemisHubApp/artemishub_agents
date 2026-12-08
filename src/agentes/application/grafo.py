"""Grafo LangGraph do protótipo: Guardrail → Classificar → Orquestrador → (Pesquisa ∥ Análise/dados) → Análise/síntese
→ Validação → resposta.

O LLM, quando ligado, só lê a pergunta (`classificar`); o roteamento é código (`decidir_destino`).
Cada nó escreve só nos seus campos do estado.
"""

from __future__ import annotations

import logging
import operator
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from types import MappingProxyType
from typing import Annotated, Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from src.agentes.application.portas import (
    BuscadorDeDireitos,
    ClassificadorDeIntencao,
    ConsultaSalarial,
    EstimadorDeFaixa,
    FonteIndisponivel,
    MemoriaDaConversa,
    Rastreador,
    RastreadorNulo,
    Redator,
)
from src.agentes.domain.destinos import (
    MSG_ANEXAR_CURRICULO,
    MSG_NEGOCIACAO_INDISPONIVEL,
    Destino,
    decidir_destino,
)
from src.agentes.domain.guardrail import verificar_entrada
from src.agentes.domain.intencao import (
    cargo_dito,
    compara_pagamento,
    conceitos_da_comparacao,
    grupos_de_ocupacao,
    nome_cobre,
)
from src.agentes.domain.leitura import Leitura, ModoIntencao, leitura_das_regras
from src.agentes.domain.modelos import (
    DadosSalariais,
    Evidencia,
    Intencao,
    Lembranca,
    Parametros,
    PedidoDeRascunho,
    Validacao,
)
from src.agentes.domain.perfil import PerfilInformado, extrair_perfil, faltando_para_faixa, sem_perfil
from src.agentes.domain.resposta import (
    MSG_FORA_DE_ESCOPO,
    formatar_abstencao,
    formatar_resposta,
    mensagem_de_pergunta,
    separar_acolhimento,
)
from src.agentes.domain.validacao import normalizar_citacoes, validar

TEMA_IGUALDADE = "igualdade salarial entre mulheres e homens na mesma função"
TOP_K = 5
MAX_TENTATIVAS = 2  # a primeira e mais uma, se a Validação reprovar
MAX_ANTERIORES = 3  # perguntas anteriores da usuária que o classificador vê

# Destinos que terminam com texto fixo do código, sem redator, RAIS nem fontes.
# "curriculo" é só o marcador (a API roda a análise); "negociacao" é o gancho até o subgrafo do #89.
TEXTO_DO_DESTINO: Mapping[Destino, str] = MappingProxyType({
    "curriculo": "",
    "anexar_curriculo": MSG_ANEXAR_CURRICULO,
    "negociacao": MSG_NEGOCIACAO_INDISPONIVEL,
})
# Para onde cada destino vai depois do orquestrador ("consulta" abre pesquisa ∥ analise_dados).
# Quando o subgrafo da negociação existir, basta trocar a linha "negociacao" pelo nó dele.
SAIDA_DO_DESTINO: Mapping[Destino, str] = MappingProxyType({
    "curriculo": "resposta",
    "anexar_curriculo": "resposta",
    "negociacao": "resposta",
    "perguntar": "resposta",
    "fora_de_escopo": "resposta",
})
_LEMBRAVEIS = ("consulta", "perguntar")  # os demais destinos não mudam a memória

log = logging.getLogger(__name__)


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
    acolhimento: str | None  # frase acolhedora do redator (já separada do texto citado); só código usa
    validacao: Validacao
    tentativas: int
    resposta_final: str
    pergunta_ao_usuario: str | None  # texto fixo quando falta o cargo; vai direto para a resposta
    pergunta_pendente: str | None
    salario_a_lembrar: float | None  # o da pergunta ou o lembrado; só código usa
    perfil_a_lembrar: PerfilInformado  # jornada, experiência e escolaridade, com a mesma regra do salário (#54)
    leitura: Leitura  # escrita só pelo nó `classificar`
    historico: list[str]  # perguntas anteriores da usuária, no máximo MAX_ANTERIORES
    tem_curriculo: bool  # o texto do currículo nunca entra no estado
    destino: Destino
    passos: Annotated[list[str], operator.add]


def construir_grafo(
    buscador: BuscadorDeDireitos,
    consulta: ConsultaSalarial,
    redator: Redator,
    rastreador: Rastreador | None = None,
    memoria: MemoriaDaConversa | None = None,
    classificador: ClassificadorDeIntencao | None = None,
    modo: ModoIntencao = "desligada",
    estimador: EstimadorDeFaixa | None = None,
) -> Any:
    """Monta e compila o grafo. As dependências chegam prontas (a montagem fica em `demo.py`)."""
    rastreio = rastreador or RastreadorNulo()

    def _lembranca(estado: Estado) -> Lembranca | None:
        """A lembrança que veio no pedido ou, sem ela, a da memória da sessão."""
        lembranca, sessao = estado.get("lembranca"), estado.get("sessao")
        if lembranca is None and memoria and sessao:
            lembranca = memoria.recuperar(sessao)
        return lembranca

    def guardrail(estado: Estado) -> dict[str, Any]:
        pergunta = estado["pergunta"]
        with rastreio.etapa("verificar-entrada", "guardrail", {"pergunta": pergunta}) as etapa:
            bloqueio = verificar_entrada(pergunta)
            etapa.registrar({"bloqueada": bloqueio is not None, "mensagem": bloqueio})
        if bloqueio:
            return {"bloqueio": bloqueio, "passos": ["orquestrador: pergunta bloqueada pelo guardrail"]}
        return {"bloqueio": None}

    def rotear_guardrail(estado: Estado) -> str:
        return "resposta" if estado.get("bloqueio") else "classificar"

    def classificar(estado: Estado, config: RunnableConfig) -> dict[str, Any]:
        """Grava só a `leitura`. Sem classificador ou com o modo desligado, a das regras (o comportamento de sempre)."""
        regras = leitura_das_regras(estado["pergunta"])
        if modo not in ("ligada", "sombra") or classificador is None:  # valor desconhecido vale desligada
            return {"leitura": regras}
        # o rastreio nunca recebe a pergunta nem o valor do salário (o guardrail já registra a pergunta)
        entrada = {"modo": modo, "perguntas_anteriores": len(estado.get("historico", []))}
        with rastreio.etapa("classificar-intencao", "evaluator", entrada) as etapa:
            do_llm = _ler_com_llm(estado, config)
            usada = do_llm if modo == "ligada" and do_llm else regras
            saida: dict[str, Any] = {"origem": usada.origem, "leitura_llm": _resumo(do_llm)}
            if modo == "sombra":
                saida["divergencias"] = _divergencias(do_llm, regras) if do_llm else None
            etapa.registrar(saida, {"intencao_origem": usada.origem, "modo": modo})
        if usada.origem == "llm":
            passo = "classificar: leitura do LLM"
        else:
            passo = f"classificar: leitura por regras ({'sombra' if modo == 'sombra' else 'reserva'})"
        return {"leitura": usada, "passos": [passo]}

    def _ler_com_llm(estado: Estado, config: RunnableConfig) -> Leitura | None:
        """A leitura do LLM, ou None se ele falhar de qualquer jeito: o pedido nunca cai por causa dele."""
        try:
            return classificador.classificar(estado["pergunta"], estado.get("historico", []),
                                             _lembranca(estado), config)
        except Exception as erro:  # qualquer falha (cota, tempo, bug) vira reserva por regras
            log.warning("classificador de intenção falhou (%s); leitura por regras", type(erro).__name__)
            return None

    def orquestrador(estado: Estado) -> dict[str, Any]:
        pergunta, leitura = estado["pergunta"], estado["leitura"]
        lembranca = _lembranca(estado)
        intencao = Intencao(salario="salario" in leitura.assuntos, direitos="direitos" in leitura.assuntos)
        uf, termo = leitura.uf, leitura.cargo or ""
        # nas regras, os grupos saem da pergunta sem jornada e experiência (como o termo da leitura); no LLM, do
        # cargo que ele leu
        grupos_ocupacao = grupos_de_ocupacao(sem_perfil(pergunta) if leitura.origem == "regras" else termo)
        # jornada, experiência e escolaridade: sempre por regras, com a mesma regra de lembrança do salário (#54)
        dito_agora = extrair_perfil(pergunta)
        # "são 30 horas semanais": só dado do perfil, sem cargo, continua a conversa de salário (#110)
        so_perfil = (lembranca is not None and lembranca.salario and not dito_agora.vazio
                     and not cargo_dito(pergunta))
        achadas = []
        if termo and (intencao.salario or lembranca):
            # conferência na CBO: cargo que não bate com nada não vira ocupação
            achadas = (consulta.buscar_ocupacao_por_grupos(grupos_ocupacao) if grupos_ocupacao
                       else consulta.buscar_ocupacao(termo))
        if so_perfil and achadas and not nome_cobre(achadas[0]["cbo_nome"], grupos_ocupacao):
            # a busca aproximada acha ocupação para qualquer palavra solta ("verdade"): só troca se o nome cobre todas
            achadas = []
        herdados: list[str] = []
        if compara_pagamento(pergunta) and not intencao.salario:
            achadas = _ocupacoes_citadas(pergunta)
            intencao = Intencao(bool(achadas), True)  # a lei sempre; os números só com ocupação reconhecida
        # "e no DF?": sem tema próprio, mas com lugar ou ocupação, continua o assunto da pergunta anterior
        if intencao.fora_de_escopo and lembranca and (uf or achadas or so_perfil):
            intencao = Intencao(lembranca.salario, lembranca.direitos)
            herdados.append("intenção")
        familia, nome, ocupacao, cbo = None, None, None, None
        # cargo novo que a CBO não conhece: não herda a ocupação (nem o salário dela) da conversa
        dito = bool(termo) if leitura.origem == "llm" else cargo_dito(pergunta)
        cargo_novo_nao_achado = dito and not achadas
        if intencao.salario and achadas:
            achada = achadas[0]
            familia, nome, ocupacao = achada["cbo_familia"], achada["cbo_familia_nome"], achada["cbo_nome"]
            cbo = achada.get("cbo")
        elif intencao.salario and lembranca and lembranca.cbo_familia and not cargo_novo_nao_achado:
            familia, nome, ocupacao = lembranca.cbo_familia, lembranca.cbo_familia_nome, lembranca.ocupacao
            cbo = lembranca.cbo
            herdados.append("ocupação")
        if not uf and lembranca and lembranca.uf != "BR" and not intencao.fora_de_escopo:
            uf = lembranca.uf
            herdados.append("UF")
        salario = leitura.salario_informado
        a_lembrar = (salario if salario is not None
                     else lembranca.salario_informado if lembranca and not cargo_novo_nao_achado else None)
        # o salário lembrado só vale para a mesma ocupação (ou para a resposta ao que foi perguntado)
        mesma_ocupacao = bool(familia) and lembranca is not None and familia == lembranca.cbo_familia
        herda_salario = lembranca is not None and not cargo_novo_nao_achado
        if salario is None and herda_salario and (lembranca.pergunta_pendente or mesma_ocupacao):
            salario = lembranca.salario_informado
        perfil_a_lembrar = dito_agora.completar_com(lembranca.perfil if herda_salario else None)
        perfil = (perfil_a_lembrar if herda_salario and (lembranca.pergunta_pendente or mesma_ocupacao)
                  else dito_agora)
        parametros = Parametros(termo, familia, nome, uf or "BR", salario, ocupacao=ocupacao, cbo=cbo,
                                horas_semanais=perfil.horas_semanais, experiencia_anos=perfil.experiencia_anos,
                                escolaridade=perfil.escolaridade)
        destino = decidir_destino(_com_intencao(leitura, intencao), tem_curriculo=estado.get("tem_curriculo", False),
                                  cargo_reconhecido=bool(familia))
        base = {"bloqueio": None, "intencao": intencao, "parametros": parametros, "tentativas": 0,
                "destino": destino, "perfil_a_lembrar": perfil_a_lembrar}
        if destino == "perguntar":
            pendente = "cargo" if uf else "cargo_uf"
            return {**base, "pergunta_pendente": pendente, "salario_a_lembrar": a_lembrar,
                    "validacao": Validacao(True),  # texto fixo: nada a validar
                    "pergunta_ao_usuario": mensagem_de_pergunta(salario_conhecido=a_lembrar is not None,
                                                                 cargo_dito=dito),
                    "passos": [f"orquestrador: salário sem cargo reconhecido; pergunta {pendente.replace('_', ' e ')}"]}
        if destino in TEXTO_DO_DESTINO:
            return {**base, "validacao": Validacao(True), "passos": [f"orquestrador: destino {destino}"]}
        temas = [t for t, pedido in (("salário", intencao.salario), ("direitos", intencao.direitos)) if pedido]
        passo = f"orquestrador: intenção {' + '.join(temas) or 'fora de escopo'}"
        if intencao.salario:
            familia_texto = f"família {familia}: {nome}" if familia else "família não encontrada"
            passo += f"; ocupação {ocupacao or termo} ({familia_texto}), UF {parametros.uf}"
        if herdados:
            passo += f" ({', '.join(herdados)} {'lembradas' if len(herdados) > 1 else 'lembrada'} da conversa)"
        return {**base, "salario_a_lembrar": a_lembrar, "passos": [passo]}

    def _ocupacoes_citadas(pergunta: str) -> list[dict[str, str]]:
        """Ocupações cujo nome cobre tudo o que sobra da pergunta; na dúvida, nenhuma."""
        conceitos = conceitos_da_comparacao(pergunta)
        if not conceitos:
            return []
        candidatas = consulta.buscar_ocupacao_por_grupos(conceitos)
        return [c for c in candidatas if nome_cobre(c["cbo_nome"], conceitos)]

    def rotear_entrada(estado: Estado) -> str | list[str]:
        destino, intencao = estado.get("destino"), estado.get("intencao")
        if destino == "consulta" and intencao:
            nos = [no for no, ativo in (("pesquisa", intencao.direitos), ("analise_dados", intencao.salario)) if ativo]
            return nos or "resposta"
        return SAIDA_DO_DESTINO.get(destino, "resposta")  # valor inesperado: reserva na resposta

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
        dados, sobre_a_faixa = _com_faixa(dados, parametros)
        return {"dados_salariais": dados,
                "passos": [f"analise_dados: {dados['uf_usada']}, mediana mulheres {mulheres}, homens {homens}; "
                           + sobre_a_faixa]}

    def _com_faixa(dados: DadosSalariais, parametros: Parametros) -> tuple[DadosSalariais, str]:
        """Os dados da RAIS com a faixa do modelo (#54), ou com o que falta para ela. Nunca no lugar da RAIS."""
        if estimador is None:
            return dados, "sem modelo de faixa"
        perfil = parametros.perfil
        faltando = faltando_para_faixa(parametros.uf, perfil)
        if not parametros.cbo:
            faltando = ("ocupacao", *faltando)
        faixa = None
        if not faltando:
            # o rastreio é um log: quais dados ela disse, nunca os valores nem o salário
            ditos = [campo for campo in ("horas_semanais", "experiencia_anos", "escolaridade")
                     if getattr(perfil, campo) is not None]
            entrada = {"cbo": parametros.cbo, "uf": parametros.uf, "perfil_informado": ditos,
                       "salario_informado": parametros.salario is not None}
            with rastreio.etapa("estimar-faixa", "tool", entrada) as etapa:
                faixa = estimador.estimar(parametros.cbo, parametros.uf, perfil, parametros.salario)
                etapa.registrar({"faixa": faixa is not None})
        dados = {**dados, "faixa": faixa, "faixa_faltando": list(faltando)}
        if faixa:
            return dados, f"faixa do modelo (referência: {faixa['grupo_referencia']})"
        return dados, ("faixa: faltam " + ", ".join(faltando)) if faltando else "faixa: o modelo não estimou"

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
        texto, acolhimento = separar_acolhimento(redator.redigir(pedido, config))
        rascunho = normalizar_citacoes(texto)
        tentativa = estado.get("tentativas", 0) + 1
        return {"rascunho": rascunho, "acolhimento": acolhimento,
                "passos": [f"analise_sintese: rascunho {tentativa} ({len(rascunho)} caracteres)"]}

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
        destino = estado.get("destino")
        if estado.get("bloqueio"):
            texto = estado["bloqueio"]
        elif destino in TEXTO_DO_DESTINO:
            texto = TEXTO_DO_DESTINO[destino]
        elif estado.get("pergunta_ao_usuario"):
            texto = estado["pergunta_ao_usuario"]
        elif destino != "consulta":  # fora de escopo ou valor inesperado
            texto = MSG_FORA_DE_ESCOPO
        elif estado.get("pergunta_ao_usuario"):
            texto = estado["pergunta_ao_usuario"]
        elif estado["validacao"].aprovado:
            texto = formatar_resposta(estado["rascunho"], estado.get("evidencias", []), estado.get("dados_salariais"),
                                      contexto=estado.get("intencao"), acolhimento=estado.get("acolhimento"),
                                      perfil=parametros.perfil if (parametros := estado.get("parametros")) else None)
        else:
            texto = formatar_abstencao(estado.get("evidencias", []), estado.get("dados_salariais"))
        return {"resposta_final": texto, "lembranca_nova": _lembrar(estado),
                "passos": ["resposta: formatada pelo Orquestrador"]}

    def _lembrar(estado: Estado) -> Lembranca | None:
        """Intenção, ocupação, UF, salário informado e pendência; só consulta e pergunta de cargo mudam a memória."""
        sessao, intencao, parametros = estado.get("sessao"), estado.get("intencao"), estado.get("parametros")
        if estado.get("bloqueio") or not intencao or estado.get("destino") not in _LEMBRAVEIS:
            return None
        nova = Lembranca(intencao.salario, intencao.direitos, parametros.cbo_familia,
                         parametros.cbo_familia_nome, parametros.ocupacao, parametros.uf,
                         estado.get("pergunta_pendente"), estado.get("salario_a_lembrar"), parametros.cbo,
                         *_campos_do_perfil(estado.get("perfil_a_lembrar")))
        if memoria and sessao:
            memoria.lembrar(sessao, nova)
        return nova

    grafo = StateGraph(Estado)
    for nome, funcao in (("guardrail", guardrail), ("classificar", classificar), ("orquestrador", orquestrador),
                         ("pesquisa", pesquisa), ("analise_dados", analise_dados), ("analise_sintese", analise_sintese),
                         ("validacao", validacao), ("resposta", resposta)):
        grafo.add_node(nome, funcao)
    grafo.add_edge(START, "guardrail")
    grafo.add_conditional_edges("guardrail", rotear_guardrail, {"classificar": "classificar", "resposta": "resposta"})
    grafo.add_edge("classificar", "orquestrador")
    grafo.add_conditional_edges("orquestrador", rotear_entrada,
                                {"pesquisa": "pesquisa", "analise_dados": "analise_dados", "resposta": "resposta"})
    grafo.add_edge("pesquisa", "analise_sintese")
    grafo.add_edge("analise_dados", "analise_sintese")
    grafo.add_edge("analise_sintese", "validacao")
    grafo.add_conditional_edges("validacao", rotear_validacao, ["analise_sintese", "resposta"])
    grafo.add_edge("resposta", END)
    return grafo.compile()


def responder(grafo: Any, pergunta: str, config: RunnableConfig | None = None, sessao: str | None = None,
              lembranca: Lembranca | None = None, historico: Sequence[str] = (), tem_curriculo: bool = False) -> Estado:
    """Roda o grafo para uma pergunta e devolve o estado final (a resposta está em `resposta_final`).

    `historico` são as perguntas anteriores da usuária (só as dela); ficam as últimas `MAX_ANTERIORES`.
    Do currículo só entra `tem_curriculo`; com destino "curriculo" quem chama roda a análise.
    """
    anteriores = list(historico)[-MAX_ANTERIORES:] if historico else []
    entrada = {"pergunta": pergunta, "sessao": sessao, "lembranca": lembranca, "historico": anteriores,
               "tem_curriculo": tem_curriculo, "passos": []}
    return grafo.invoke(entrada, config=config)


def _campos_do_perfil(perfil: PerfilInformado | None) -> tuple[float | None, float | None, str | None]:
    perfil = perfil or PerfilInformado()
    return perfil.horas_semanais, perfil.experiencia_anos, perfil.escolaridade


def _com_intencao(leitura: Leitura, intencao: Intencao) -> Leitura:
    """A leitura com salário e direitos já resolvidos pelo orquestrador (comparação, "e no DF?")."""
    outros = leitura.assuntos & {"curriculo", "negociacao"}
    temas = {nome for nome, ativo in (("salario", intencao.salario), ("direitos", intencao.direitos)) if ativo}
    return replace(leitura, assuntos=frozenset(outros | temas or {"outro"}))


def _resumo(leitura: Leitura | None) -> dict[str, Any] | None:
    """A leitura para o rastreio: do salário, só se foi informado (nunca o valor)."""
    if leitura is None:
        return None
    return {"assuntos": sorted(leitura.assuntos), "cargo": leitura.cargo, "uf": leitura.uf,
            "salario_informado": leitura.salario_informado is not None, "refere_curriculo": leitura.refere_curriculo}


def _divergencias(do_llm: Leitura, regras: Leitura) -> dict[str, bool]:
    def cargo(leitura: Leitura) -> str:
        return (leitura.cargo or "").strip().lower()

    return {"assuntos": do_llm.assuntos != regras.assuntos, "cargo": cargo(do_llm) != cargo(regras),
            "uf": do_llm.uf != regras.uf}
