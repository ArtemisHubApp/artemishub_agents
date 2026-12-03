"""Mede a leitura da pergunta (agents#86) nos casos em JSONL, no formato do golden set.

Uso: uv run python avaliacao/intencao/medir.py --arquivo casos.jsonl --modo regras|llm|sombra [--saida r.json]
Os modos com LLM real gastam a cota gratuita: exigem --confirmo-cota e respeitam --max-chamadas.
A saída só traz ids e campos estruturados, nunca o texto das perguntas.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.agentes.domain.leitura import Leitura  # noqa: E402

MAX_CHAMADAS_PADRAO = 20
MODOS = ("regras", "llm", "sombra")
_MODO_DO_GRAFO = {"regras": "desligada", "llm": "ligada", "sombra": "sombra"}


def carregar_casos(caminho: Path) -> list[dict[str, Any]]:
    with Path(caminho).open(encoding="utf-8") as arquivo:
        return [json.loads(linha) for linha in arquivo if linha.strip()]


def _conta(contagem: dict[str, list[int]], campo: str, certo: bool) -> None:
    acertos, total = contagem.setdefault(campo, [0, 0])
    contagem[campo] = [acertos + certo, total + 1]


def _esperados(esperado: dict[str, Any]) -> dict[str, Any]:
    """Só os campos presentes e não nulos entram na conta."""
    intencao = esperado.get("intencao")
    campos = {
        "intencao": (bool(intencao["salario"]), bool(intencao["direitos"])) if intencao else None,
        "cargo": (esperado.get("cargo") or "").strip().lower() or None,
        "uf": esperado.get("uf_usada"),
        "cbo_familia": esperado.get("cbo_familia"),
        "destino": esperado.get("destino"),
    }
    return {campo: valor for campo, valor in campos.items() if valor is not None}


def _taxas(contagem: dict[str, list[int]]) -> dict[str, float]:
    return {campo: acertos / total for campo, (acertos, total) in contagem.items()}


def acuracia(casos: Iterable[dict[str, Any]], classificar: Callable[[str], Leitura]) -> dict[str, float]:
    """Acerto por campo (`intencao`, `cargo`, `uf`) da leitura da última fala de cada caso.

    Um campo só conta nos casos em que o esperado o traz; campo sem nenhum caso fica fora do resultado.
    """
    contagem: dict[str, list[int]] = {}
    for caso in casos:
        esperado = _esperados(caso["esperado"])
        leitura = classificar(caso["conversa"][-1])
        obtido = {
            "intencao": ("salario" in leitura.assuntos, "direitos" in leitura.assuntos),
            "cargo": (leitura.cargo or "").strip().lower() or None,
            "uf": leitura.uf,
        }
        for campo in ("intencao", "cargo", "uf"):
            if campo in esperado:
                _conta(contagem, campo, obtido[campo] == esperado[campo])
    return _taxas(contagem)


def _observado(estado: dict[str, Any]) -> dict[str, Any]:
    intencao, parametros, dados = estado.get("intencao"), estado.get("parametros"), estado.get("dados_salariais")
    saida: dict[str, Any] = {"destino": estado.get("destino")}
    if intencao is not None:
        saida["intencao"] = (intencao.salario, intencao.direitos)
    if parametros is not None:
        saida["cbo_familia"] = parametros.cbo_familia
        saida["uf"] = dados["uf_usada"] if dados and dados.get("suficiente") else parametros.uf
    return saida


def _rodar_conversa(grafo: Any, caso: dict[str, Any]) -> dict[str, Any]:
    from src.agentes.application.grafo import responder

    lembranca, historico, estado = None, [], {}
    for fala in caso["conversa"]:
        estado = responder(grafo, fala, lembranca=lembranca, historico=historico,
                           tem_curriculo=bool(caso.get("com_curriculo")))
        lembranca = estado.get("lembranca_nova") or lembranca
        historico.append(fala)
    return estado


def avaliar_grafo(casos: Sequence[dict[str, Any]], classificador: Any, modo: str) -> dict[str, Any]:
    """Roda o grafo inteiro (sem RAG, RAIS real, redator padrão) e compara a última fala com o esperado."""
    from src.agentes.adapters.llm import RedatorPadrao
    from src.agentes.adapters.salarios_rais import ConsultaRais
    from src.agentes.application.grafo import construir_grafo

    class SemRag:
        def buscar(self, *_: Any, **__: Any) -> list:
            return []

    grafo = construir_grafo(SemRag(), ConsultaRais(), RedatorPadrao(), classificador=classificador, modo=modo)
    contagem: dict[str, list[int]] = {}
    falhas: list[dict[str, Any]] = []
    for caso in casos:
        obtido = _observado(_rodar_conversa(grafo, caso))
        erradas = {}
        for campo, esperado in _esperados(caso["esperado"]).items():
            certo = obtido.get(campo) == esperado
            _conta(contagem, campo, certo)
            if not certo:
                erradas[campo] = {"esperado": esperado, "obtido": obtido.get(campo)}
        if erradas:
            falhas.append({"id": caso["id"], "campos": erradas})
    return {"total": len(casos), "acuracia": _taxas(contagem), "falhas": falhas}


def conferir_limite(casos: Sequence[dict[str, Any]], max_chamadas: int) -> None:
    turnos = sum(len(caso["conversa"]) for caso in casos)
    if turnos > max_chamadas:
        raise SystemExit(f"{turnos} falas chamariam o LLM, acima do limite de {max_chamadas} (--max-chamadas).")


def _argumentos(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--arquivo", action="append", required=True, type=Path)
    parser.add_argument("--modo", choices=MODOS, required=True)
    parser.add_argument("--saida", type=Path)
    parser.add_argument("--max-chamadas", type=int, default=MAX_CHAMADAS_PADRAO)
    parser.add_argument("--confirmo-cota", action="store_true",
                        help="autoriza chamadas reais ao LLM (cota gratuita limitada)")
    args = parser.parse_args(argv)
    if args.modo != "regras" and not args.confirmo_cota:
        parser.error(f"o modo {args.modo} chama o LLM de verdade e gasta a cota: passe --confirmo-cota")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = _argumentos(argv)
    casos = [caso for arquivo in args.arquivo for caso in carregar_casos(arquivo)]
    classificador = None
    if args.modo != "regras":
        conferir_limite(casos, args.max_chamadas)
        from src.agentes.adapters.llm_intencao import classificador_de_ambiente

        classificador = classificador_de_ambiente(_MODO_DO_GRAFO[args.modo])
        if classificador is None:
            raise SystemExit("Classificador indisponível: faltam LLM_API_KEY, LLM_MODEL ou as chaves do Langfuse.")
    relatorio = avaliar_grafo(casos, classificador, _MODO_DO_GRAFO[args.modo])
    relatorio["modo"] = args.modo
    print(f"modo {args.modo}: {relatorio['total']} casos")
    for campo, taxa in relatorio["acuracia"].items():
        print(f"  {campo}: {taxa:.0%}")
    for falha in relatorio["falhas"]:
        print(f"  FALHA {falha['id']}: {json.dumps(falha['campos'], ensure_ascii=False)}")
    if args.saida:
        args.saida.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
