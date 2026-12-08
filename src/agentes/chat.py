"""Conversa com os agentes pelo terminal.

Uso:
    uv run python -m src.agentes.chat

Os agentes são montados uma vez só. Cada pergunta é respondida sozinha (sem memória entre perguntas, como no
protótipo), vira um trace no Langfuse, e a conversa inteira é uma sessão.
"""

from __future__ import annotations

import argparse
import uuid
from collections.abc import Callable

from langgraph.types import Command

from src.agentes.adapters.faixa_modelo import EstimadorModelo
from src.agentes.adapters.memoria import MemoriaEmProcesso
from src.agentes.adapters.negociacao_llm import negociacao_de_ambiente
from src.agentes.adapters.rastreio import AMBIENTES, LangfuseRastreador, configurar_ambiente, criar_rastreador
from src.agentes.adapters.salarios_rais import ConsultaRais
from src.agentes.application.negociacao import construir_grafo_negociacao
from src.agentes.application.portas import (
    AvaliadorNegociacao,
    ConsultaSalarial,
    EstimadorDeFaixa,
    MemoriaDaConversa,
    NegociadorLLM,
    Rastreador,
)
from src.agentes.demo import Responder, carregar_ambiente, montar
from src.agentes.domain.negociacao import (
    MSG_SIMULADOR_INDISPONIVEL,
    UFS_VALIDAS,
    CenarioNegociacao,
    ReferenciaSalarial,
    SimuladorIndisponivel,
    referencia_de_faixa_salarial,
)
from src.agentes.domain.perfil import (
    ESCOLARIDADES,
    EXPERIENCIA_MAXIMA,
    HORAS_MAXIMAS,
    HORAS_MINIMAS,
    ROTULO_ESCOLARIDADE,
    PerfilInformado,
    extrair_perfil,
)

BOAS_VINDAS = (
    "Artemis: pergunte sobre salário em carreiras STEM ou sobre seus direitos no trabalho.\n"
    "Eu lembro só a ocupação e o lugar da última pergunta (\"e no DF?\" funciona); não guardo seu salário nem "
    "dados pessoais. Digite /negociar para simular uma negociação salarial ou /ajuda para ver os comandos."
)
AJUDA = (
    "Comandos: /negociar inicia uma simulação de negociação salarial; /passos liga ou desliga o passo a passo "
    "dos agentes; /esquecer apaga o que lembro da conversa; /ajuda mostra esta ajuda; /sair encerra."
)
DESPEDIDA = "Até logo!"
PROMPT = "\nvocê> "
PROMPT_NEGOCIACAO = "\nvocê (negociação)> "


def _ler_opcional(ler: Callable[[str], str], pergunta: str) -> str | None:
    try:
        return ler(pergunta).strip()
    except (EOFError, KeyboardInterrupt):
        return None


def _parse_salario(texto: str) -> float | None:
    limpo = texto.strip().replace("R$", "").replace(" ", "")
    if not limpo:
        return None
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    elif limpo.count(".") == 1 and len(limpo.split(".")[1]) == 3:
        limpo = limpo.replace(".", "")
    try:
        valor = float(limpo)
        return valor if valor > 0 else None
    except ValueError:
        return None


def _parse_escolaridade(texto: str, padrao: str | None) -> str | None:
    limpo = texto.strip()
    if not limpo:
        return padrao
    if limpo in ESCOLARIDADES:
        return limpo
    return extrair_perfil(limpo).escolaridade or padrao


def _parse_numero_faixa(texto: str, padrao: float | None, minimo: float, maximo: float) -> float | None:
    limpo = texto.strip().replace(",", ".")
    if not limpo:
        return padrao
    try:
        valor = float(limpo)
        return valor if minimo <= valor <= maximo else padrao
    except ValueError:
        return None


def _parse_experiencia(texto: str, padrao: float | None) -> float | None:
    direto = _parse_numero_faixa(texto, padrao, 0.0, EXPERIENCIA_MAXIMA)
    if direto is not None or not texto.strip():
        return direto
    return extrair_perfil(texto).experiencia_anos or padrao


def _parse_jornada(texto: str, padrao: float | None) -> float | None:
    direto = _parse_numero_faixa(texto, padrao, HORAS_MINIMAS, HORAS_MAXIMAS)
    if direto is not None or not texto.strip():
        return direto
    return extrair_perfil(texto).horas_semanais or padrao


def _buscar_referencia(
    consulta: ConsultaSalarial,
    estimador: EstimadorDeFaixa | None,
    cargo: str,
    uf: str,
    perfil: PerfilInformado,
    salario_alvo: float | None,
) -> tuple[ReferenciaSalarial | None, str | None]:
    if estimador is None or perfil.escolaridade is None or perfil.experiencia_anos is None:
        return None, None
    achadas = consulta.buscar_ocupacao(cargo.lower())
    if not achadas or not achadas[0].get("cbo"):
        return None, None
    escolhida = achadas[0]
    faixa = estimador.estimar(escolhida["cbo"], uf, perfil, salario_alvo)
    referencia = referencia_de_faixa_salarial(faixa, uf)
    if referencia is None:
        return None, None
    nome_cbo = escolhida.get("cbo_nome") or cargo
    return referencia, f"{nome_cbo} (CBO {escolhida['cbo']})"


def _ler_uf(ler: Callable[[str], str], escrever: Callable[..., None], padrao: str) -> str | None:
    while True:
        uf_in = _ler_opcional(ler, f"UF [{padrao}]: ")
        if uf_in is None:
            return None
        candidata = (uf_in or padrao).strip().upper()
        if candidata in UFS_VALIDAS:
            return candidata
        escrever("UF inválida. Informe a sigla de um estado brasileiro (ex: SP, DF, RJ).")


def _config_negociacao(rastreador: Rastreador | None) -> dict[str, object]:
    config: dict[str, object] = {
        "configurable": {"thread_id": f"neg-{uuid.uuid4().hex[:10]}"},
        "run_name": "simular-negociacao",
    }
    if isinstance(rastreador, LangfuseRastreador):
        from langfuse.langchain import CallbackHandler

        config["callbacks"] = [CallbackHandler()]
    return config


def criar_simulador_negociacao(
    consulta: ConsultaSalarial,
    negociador: NegociadorLLM,
    avaliador: AvaliadorNegociacao,
    estimador: EstimadorDeFaixa | None = None,
    memoria: MemoriaDaConversa | None = None,
    sessao: str | None = None,
    rastreador: Rastreador | None = None,
) -> Callable[[Callable[[str], str], Callable[..., None]], None]:
    """Cria o fluxo interativo do comando `/negociar` no terminal."""
    grafo = construir_grafo_negociacao(negociador, avaliador, rastreador=rastreador)

    def simular(ler: Callable[[str], str], escrever: Callable[..., None]) -> None:
        lembranca = memoria.recuperar(sessao) if memoria and sessao else None
        cargo_padrao = (lembranca.ocupacao or lembranca.cbo_familia_nome) if lembranca else None
        uf_padrao = lembranca.uf if lembranca and lembranca.uf else "SP"
        esc_padrao = lembranca.escolaridade if lembranca else None
        exp_padrao = lembranca.experiencia_anos if lembranca else None
        horas_padrao = lembranca.horas_semanais if lembranca else None

        escrever("\n--- Simulação de Negociação Salarial ---")
        escrever("Cenários: [1] Pedido de aumento/promoção  [2] Entrevista/proposta de nova vaga")
        escolha = _ler_opcional(ler, "Escolha o cenário (1 ou 2, padrão 2): ")
        if escolha is None:
            return
        cenario: CenarioNegociacao = "aumento_promocao" if escolha == "1" else "nova_vaga"

        dica_cargo = f" [{cargo_padrao}]" if cargo_padrao else ""
        cargo_in = _ler_opcional(ler, f"Cargo{dica_cargo}: ")
        if cargo_in is None:
            return
        cargo = cargo_in or cargo_padrao or "Profissional de tecnologia"

        uf = _ler_uf(ler, escrever, uf_padrao)
        if uf is None:
            return

        dica_esc = f" [{ROTULO_ESCOLARIDADE.get(esc_padrao, esc_padrao)}]" if esc_padrao else ""
        esc_in = _ler_opcional(ler, f"Escolaridade (ex: ensino médio, superior completo, mestrado){dica_esc}: ")
        if esc_in is None:
            return
        escolaridade = _parse_escolaridade(esc_in, esc_padrao)

        dica_exp = f" [{exp_padrao:g}]" if exp_padrao is not None else ""
        exp_in = _ler_opcional(ler, f"Anos de experiência{dica_exp}: ")
        if exp_in is None:
            return
        experiencia = _parse_experiencia(exp_in, exp_padrao)

        dica_horas = f" [{horas_padrao:g}]" if horas_padrao is not None else " (opcional, padrão 40h)"
        horas_in = _ler_opcional(ler, f"Horas semanais{dica_horas}: ")
        if horas_in is None:
            return
        horas = _parse_jornada(horas_in, horas_padrao)

        alvo_in = _ler_opcional(ler, "Salário alvo em R$ (opcional, Enter para pular): ")
        if alvo_in is None:
            return
        salario_alvo = _parse_salario(alvo_in)
        perfil = PerfilInformado(horas_semanais=horas, experiencia_anos=experiencia, escolaridade=escolaridade)
        referencia, ocupacao_cbo = _buscar_referencia(consulta, estimador, cargo, uf, perfil, salario_alvo)
        if referencia is None:
            if perfil.escolaridade is None or perfil.experiencia_anos is None:
                escrever(
                    "Aviso: informe escolaridade e anos de experiência para calcular a referência salarial; "
                    "seguindo sem âncora."
                )
            else:
                escrever(
                    "Aviso: referência salarial Oaxaca-Blinder indisponível para este recorte; seguindo sem âncora."
                )
        elif ocupacao_cbo:
            escrever(f"Referência salarial baseada em: {ocupacao_cbo}.")

        escrever(f"\nIniciando simulação para {cargo} ({uf}). Digite /encerrar a qualquer momento para ir ao feedback.")
        config = _config_negociacao(rastreador)
        try:
            estado = grafo.invoke(
                {
                    "cenario": cenario,
                    "cargo": cargo,
                    "uf": uf,
                    "referencia": referencia,
                    "salario_alvo": salario_alvo,
                },
                config=config,
            )
            ultimo_evento_exibido = 0
            while "__interrupt__" in estado:
                fala_recrutador = estado.get("ultima_resposta_recrutador", "")
                evento_atual = int(estado.get("eventos", 0))
                if fala_recrutador and evento_atual != ultimo_evento_exibido:
                    escrever(f"\nrecrutador> {fala_recrutador}")
                    ultimo_evento_exibido = evento_atual
                fala_usuaria = _ler_opcional(ler, PROMPT_NEGOCIACAO)
                resposta_retomada = fala_usuaria if fala_usuaria is not None else "/encerrar"
                if not resposta_retomada:
                    continue
                estado = grafo.invoke(Command(resume=resposta_retomada), config=config)

            fala_final = estado.get("ultima_resposta_recrutador", "")
            evento_final = int(estado.get("eventos", 0))
            if fala_final and evento_final != ultimo_evento_exibido:
                escrever(f"\nrecrutador> {fala_final}")
            escrever(f"\n--- Feedback da Simulação ---\n{estado['feedback']}")
        finally:
            if isinstance(rastreador, LangfuseRastreador):
                rastreador.cliente.flush()

    return simular


def conversar(
    responder: Responder,
    ler: Callable[[str], str] = input,
    escrever: Callable[..., None] = print,
    esquecer: Callable[[], None] | None = None,
    negociar: Callable[[Callable[[str], str], Callable[..., None]], None] | None = None,
) -> int:
    """Laço da conversa. Devolve 0 ao sair (por /sair, Ctrl+D ou Ctrl+C)."""
    mostrar_passos = False
    escrever(BOAS_VINDAS)
    while True:
        try:
            entrada = ler(PROMPT).strip()
        except (EOFError, KeyboardInterrupt):
            escrever(f"\n{DESPEDIDA}")
            return 0
        if not entrada:
            continue
        if entrada.startswith("/"):
            comando = entrada.lower()
            if comando in ("/sair", "/exit", "/quit"):
                escrever(DESPEDIDA)
                return 0
            if comando == "/negociar":
                if not negociar:
                    escrever(f"artemis> {MSG_SIMULADOR_INDISPONIVEL}")
                    continue
                try:
                    negociar(ler, escrever)
                except SimuladorIndisponivel:
                    escrever(f"artemis> {MSG_SIMULADOR_INDISPONIVEL}")
                except Exception as erro:
                    escrever(f"artemis> Não consegui continuar a simulação agora ({type(erro).__name__}).")
                continue
            if comando == "/passos":
                mostrar_passos = not mostrar_passos
                escrever(f"Passo a passo {'ligado' if mostrar_passos else 'desligado'}.")
            elif comando == "/esquecer" and esquecer:
                esquecer()
                escrever("Esqueci a ocupação e o lugar desta conversa.")
            elif comando == "/ajuda":
                escrever(AJUDA)
            else:
                escrever(f"Comando desconhecido: {entrada}. {AJUDA}")
            continue
        try:
            estado, link = responder(entrada)
        except Exception as erro:  # a conversa continua; o erro aparece para quem está testando
            escrever(f"artemis> Não consegui responder agora ({type(erro).__name__}: {erro}).")
            continue
        if mostrar_passos:
            escrever("\n".join(f"  · {passo}" for passo in estado.get("passos", [])))
        escrever(f"\nartemis> {estado['resposta_final']}")
        if link:
            escrever(f"\n(trace: {link})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Conversa com os agentes do Artemis pelo terminal")
    parser.add_argument("--ambiente", choices=AMBIENTES, help="environment no Langfuse (padrão: o do .env)")
    args = parser.parse_args()
    carregar_ambiente()
    configurar_ambiente(args.ambiente)
    sessao = f"chat-{uuid.uuid4().hex[:12]}"
    print("Montando os agentes...")
    memoria = MemoriaEmProcesso()
    consulta = ConsultaRais()
    estimador = EstimadorModelo.de_ambiente()
    rastreador = criar_rastreador()
    responder = montar(
        sessao=sessao,
        interface="chat",
        memoria=memoria,
        consulta=consulta,
        estimador=estimador,
        rastreador=rastreador,
    )
    par_negociacao = negociacao_de_ambiente()
    simular = (
        criar_simulador_negociacao(
            consulta=consulta,
            negociador=par_negociacao[0],
            avaliador=par_negociacao[1],
            estimador=estimador,
            memoria=memoria,
            sessao=sessao,
            rastreador=rastreador,
        )
        if par_negociacao
        else None
    )
    raise SystemExit(conversar(responder, esquecer=lambda: memoria.esquecer(sessao), negociar=simular))


if __name__ == "__main__":
    main()
