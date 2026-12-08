"""Tipos do domínio dos agentes: o que circula entre os nós, sem depender de framework."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from src.agentes.domain.perfil import PerfilInformado

DadosSalariais = dict[str, Any]
"""Saída de `src.salarios.consultar`: números por sexo, diferença bruta, fonte e avisos.

Com o modelo salarial (#54), ganha `faixa` (a `FaixaSalarial`, ou None) e `faixa_faltando` (o que a usuária ainda
não disse e o modelo precisa: "estado", "escolaridade", "experiencia").
"""

FaixaSalarial = dict[str, Any]
"""Saída do `EstimadorDeFaixa`: `referencia` e `mercado` (p25, p50, p75 na base de 40 h), `na_jornada`,
`diferenca_pct`, `grupo_referencia`, `diferenca_bruta_por_raca`, `aviso_diferenca_bruta`, `salario_informado`,
`avisos`, `mes_referencia`, `fonte` e `ano`."""


@dataclass(frozen=True)
class Evidencia:
    """Trecho recuperado do RAG. `id` é o rótulo citável (`FONTE 1`, `FONTE 2`...)."""

    id: str
    titulo: str
    url: str
    pagina: str | None
    artigo: str | None
    texto: str


@dataclass(frozen=True)
class Intencao:
    salario: bool
    direitos: bool

    @property
    def fora_de_escopo(self) -> bool:
        return not (self.salario or self.direitos)


@dataclass(frozen=True)
class Parametros:
    termo_ocupacao: str | None
    cbo_familia: str | None
    cbo_familia_nome: str | None
    uf: str
    salario: float | None
    ocupacao: str | None = None  # nome da ocupação encontrada na CBO (6 dígitos), para a resposta falar dela
    cbo: str | None = None  # código de 6 dígitos dessa ocupação: é com ele que o modelo salarial estima (#54)
    horas_semanais: float | None = None
    experiencia_anos: float | None = None
    escolaridade: str | None = None  # categoria da RAIS, como "superior_completo"

    @property
    def perfil(self) -> PerfilInformado:
        return PerfilInformado(self.horas_semanais, self.experiencia_anos, self.escolaridade)


@dataclass(frozen=True)
class Lembranca:
    """O que a conversa lembra entre perguntas: intenção, ocupação, lugar, o que foi perguntado e o salário dela.

    Nunca o sexo, a raça ou a origem da usuária: memória com dados pessoais é vetor de viés em LLMs (relatório de
    vieses do projeto) e exige decisão de LGPD. O salário que ela informou passou a ser lembrado por decisão de
    03/12 (sem isso a Artemis pergunta a toda hora). O valor não aparece nos `passos`, nos logs, no span
    `consultar-rais` (só um booleano) nem em prompt de classificação de intenção. Mas o `CallbackHandler` do
    LangGraph grava o estado de cada nó no Langfuse, então `parametros.salario` e `lembranca.salario_informado`
    chegam lá como o salário digitado na pergunta já chegava (decisão de 24/11). Só vale para a mesma ocupação
    da lembrança (ou para a resposta ao que foi perguntado); o resto segue como salário digitado (consulta à
    RAIS, rascunho, prompt do redator e resposta).
    """

    salario: bool
    direitos: bool
    cbo_familia: str | None
    cbo_familia_nome: str | None
    ocupacao: str | None
    uf: str
    pergunta_pendente: Literal["cargo", "uf", "cargo_uf"] | None = None  # o que a Artemis perguntou e espera
    salario_informado: float | None = None
    # #54: lembrados com a mesma regra do salário (só para a mesma ocupação) e só com a lembrança estendida
    cbo: str | None = None
    horas_semanais: float | None = None
    experiencia_anos: float | None = None
    escolaridade: str | None = None

    @property
    def perfil(self) -> PerfilInformado:
        return PerfilInformado(self.horas_semanais, self.experiencia_anos, self.escolaridade)


@dataclass(frozen=True)
class Validacao:
    aprovado: bool
    motivo: str | None = None


@dataclass(frozen=True)
class PedidoDeRascunho:
    """Tudo o que a Análise recebe para escrever o rascunho: só campos tipados, nunca texto livre de outro agente."""

    pergunta: str
    intencao: Intencao
    parametros: Parametros
    dados_salariais: DadosSalariais | None
    evidencias: list[Evidencia]
    motivo_reprovacao: str | None = None
