"""Quantos dados pessoais dos currículos fictícios o leitor marca, por condição (PDF, escaneado, fotos).

É o número que importa para o RNF-16: o que não é marcado aqui depende da máscara do backend e da conferência.
Uso: uv run python avaliacao/leitor/avaliar_trechos.py data/leitor
"""

from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).parent))
from curriculos_ficticios import CURRICULOS  # noqa: E402

from src.leitor.adapters.modelo_tesseract import ModeloTesseract  # noqa: E402
from src.leitor.application.ler import ler  # noqa: E402
from src.leitor.domain.trechos import trechos_pessoais  # noqa: E402

PADROES = {
    "email": re.compile(r"[\w.+-]+@[\w.-]+"),
    "telefone": re.compile(r"(?:\+55 )?\(?\d{2}\)? ?\d{4,5}-\d{4}"),
    "cpf": re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}"),
    "cep": re.compile(r"(?<!\d)\d{5}-\d{3}(?!\d)"),
}
ARQUIVOS = {"pdf_texto": ".pdf", "escaneado": ".pdf", "foto_boa": ".jpg", "foto_ruim": ".jpg"}


def _digitos_ou_texto(categoria: str, valor: str) -> str:
    return valor.split("@")[0][:6].lower() if categoria == "email" else re.sub(r"\D", "", valor)


def main(pasta: Path) -> None:
    modelo = ModeloTesseract()
    marcados, total = collections.Counter(), collections.Counter()
    for cv in CURRICULOS:
        esperados = [(cat, m.group()) for linha in cv.cabecalho for cat, p in PADROES.items()
                     for m in p.finditer(linha)]
        for condicao, ext in ARQUIVOS.items():
            caminho = pasta / f"{cv.id}_{condicao}{ext}"
            leitura = ler(caminho.read_bytes(), "pdf" if ext == ".pdf" else "jpeg", modelo)
            achados = trechos_pessoais(leitura.texto)
            for categoria, valor in esperados:
                chave = _digitos_ou_texto(categoria, valor)
                total[(condicao, categoria)] += 1
                if any(t.categoria == categoria and chave in _digitos_ou_texto(categoria, t.texto).replace(" ", "")
                       for t in achados):
                    marcados[(condicao, categoria)] += 1
    print("| Condição | E-mail | Telefone | CPF | CEP | Total |")
    print("|---|---|---|---|---|---|")
    for condicao in ARQUIVOS:
        celulas, m_tot, t_tot = [], 0, 0
        for categoria in PADROES:
            t, m = total[(condicao, categoria)], marcados[(condicao, categoria)]
            m_tot, t_tot = m_tot + m, t_tot + t
            celulas.append(f"{m}/{t}" if t else "-")
        print(f"| {condicao} | {' | '.join(celulas)} | {m_tot}/{t_tot} |")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "data/leitor"))
