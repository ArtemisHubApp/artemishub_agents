"""Currículos fictícios para o teste comparativo dos modelos de leitura.

Todas as pessoas, e-mails, telefones, CPFs e endereços são inventados. Os CPFs têm o formato certo, mas não são
válidos; os e-mails usam o domínio reservado `exemplo.com.br`. Nenhum dado real entra aqui (LGPD).

Cada currículo tem um layout (`uma_coluna`, `duas_colunas` ou `tabela`) para medir também a ordem de leitura.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Secao:
    titulo: str
    itens: list[str]


@dataclass(frozen=True)
class Curriculo:
    id: str
    layout: str  # uma_coluna | duas_colunas | tabela
    nome: str
    cabecalho: list[str]  # contato e endereço, uma linha cada
    resumo: str
    principal: list[Secao]  # coluna principal (ou única)
    lateral: list[Secao] = field(default_factory=list)  # só no layout de duas colunas
    tabela_formacao: list[tuple[str, str, str]] = field(default_factory=list)  # (curso, instituição, período)


CURRICULOS: list[Curriculo] = [
    Curriculo(
        id="cv01",
        layout="uma_coluna",
        nome="Larissa Andrade Furtado",
        cabecalho=[
            "larissa.furtado@exemplo.com.br | (61) 99812-3047",
            "Quadra 104 Norte, Bloco C, Apto 302, Brasília - DF, CEP 70733-030",
        ],
        resumo="Estudante de Engenharia Elétrica na UnB, 7º semestre, buscando estágio em sistemas de potência ou "
        "automação. Gosto de projetos práticos e de trabalhar em equipe.",
        principal=[
            Secao("Formação", ["Engenharia Elétrica, Universidade de Brasília (UnB), 2023 a 2028 (previsão)"]),
            Secao(
                "Projetos acadêmicos",
                [
                    "Equipe de competição Eletrocarro UnB: projeto do sistema de baterias e telemetria (2024 a 2026)",
                    "Iniciação científica: previsão de demanda elétrica com séries temporais em Python",
                ],
            ),
            Secao(
                "Competências",
                ["MATLAB, Simulink, Python, Arduino, AutoCAD Elétrico", "Inglês intermediário (B1), espanhol básico"],
            ),
            Secao("Atividades", ["Monitora da disciplina Circuitos Elétricos 1 (2025)"]),
        ],
    ),
    Curriculo(
        id="cv02",
        layout="duas_colunas",
        nome="Beatriz Nogueira Sampaio",
        cabecalho=["beatriz.sampaio@exemplo.com.br | +55 62 98765-4410", "Goiânia - GO"],
        resumo="Bióloga em transição para ciência de dados, com cinco anos de experiência em ecologia de campo e "
        "análise estatística de biodiversidade.",
        principal=[
            Secao(
                "Experiência",
                [
                    "Analista de Dados Júnior, Instituto Cerrado Vivo (2024 a atual): painéis em Power BI e "
                    "modelos de distribuição de espécies em R",
                    "Bióloga de campo, Consultoria Ambiental Ipê (2019 a 2024): inventários de fauna e relatórios "
                    "de licenciamento",
                ],
            ),
            Secao(
                "Formação",
                [
                    "MBA em Ciência de Dados, USP/ESALQ, 2023 a 2025",
                    "Bacharelado em Ciências Biológicas, UFG, 2014 a 2018",
                ],
            ),
        ],
        lateral=[
            Secao("Competências", ["R e tidyverse", "Python e pandas", "SQL", "Power BI", "QGIS", "Estatística"]),
            Secao("Idiomas", ["Inglês avançado", "Francês básico"]),
            Secao("Certificações", ["AWS Cloud Practitioner (2025)"]),
        ],
    ),
    Curriculo(
        id="cv03",
        layout="tabela",
        nome="Helena Costa Bittencourt",
        cabecalho=[
            "helena.bittencourt@exemplo.com.br | (21) 3555-0192",
            "Rua Visconde de Pirajá, 330, Rio de Janeiro - RJ",
        ],
        resumo="Doutora em Física, pesquisadora sênior em óptica quântica, com 14 anos de experiência em pesquisa, "
        "orientação de pós-graduandos e coordenação de projetos financiados.",
        principal=[
            Secao(
                "Experiência",
                [
                    "Pesquisadora Titular, Centro Brasileiro de Pesquisas Físicas (CBPF), 2016 a atual",
                    "Pós-doutorado, Instituto Max Planck de Óptica Quântica, Alemanha, 2012 a 2016",
                ],
            ),
            Secao(
                "Produção e gestão",
                [
                    "42 artigos publicados, índice h 19",
                    "Coordenação de projeto CNPq Universal, R$ 1,2 milhão",
                    "Orientação de 6 mestrandos e 4 doutorandos",
                ],
            ),
            Secao("Competências", ["Python, C++, LabVIEW", "Óptica não linear, metrologia quântica"]),
        ],
        tabela_formacao=[
            ("Doutorado em Física", "UFRJ", "2008 a 2012"),
            ("Mestrado em Física", "UFRJ", "2006 a 2008"),
            ("Bacharelado em Física", "UFMG", "2002 a 2005"),
        ],
    ),
    Curriculo(
        id="cv04",
        layout="uma_coluna",
        nome="Patrícia Mendonça Leal",
        cabecalho=[
            "patricia.leal@exemplo.com.br | (11) 97701-2258",
            "Avenida Paulista, 1500, São Paulo - SP, 01310-200",
        ],
        resumo="Engenheira Química sênior, gerente de processos com 18 anos na indústria petroquímica, foco em "
        "segurança de processo e redução de emissões.",
        principal=[
            Secao(
                "Experiência",
                [
                    "Gerente de Processos, Braskol Petroquímica (2015 a atual): equipe de 22 pessoas; redução de 18% "
                    "no consumo de vapor",
                    "Engenheira de Processos Sênior, Química Paulista S.A. (2007 a 2015): estudos HAZOP e "
                    "partida de unidade de polietileno",
                ],
            ),
            Secao(
                "Formação",
                [
                    "MBA em Gestão Industrial, FGV, 2012",
                    "Engenharia Química, Unicamp, 2002 a 2006",
                ],
            ),
            Secao("Competências", ["Aspen HYSYS, Six Sigma Black Belt, NR-13, gestão de equipes"]),
        ],
    ),
    Curriculo(
        id="cv05",
        layout="duas_colunas",
        nome="Camila Rocha dos Santos",
        cabecalho=["camila.rsantos@exemplo.com.br | 61 3344-9087", "QNM 18 Conjunto F, Casa 12, Ceilândia - DF"],
        resumo="Técnica em Mecatrônica com dois anos em manutenção industrial, buscando vaga de técnica de "
        "automação.",
        principal=[
            Secao(
                "Experiência",
                [
                    "Técnica de Manutenção Júnior, Envasadora Planalto (2024 a atual): manutenção preventiva em "
                    "linhas de envase e ajuste de CLPs",
                    "Aprendiz, SENAI-DF (2022 a 2023): montagem de painéis elétricos",
                ],
            ),
            Secao("Formação", ["Técnico em Mecatrônica, Instituto Federal de Brasília (IFB), 2021 a 2023"]),
        ],
        lateral=[
            Secao("Competências", ["CLP Siemens S7", "Pneumática", "Leitura de diagramas", "NR-10", "NR-12"]),
            Secao("Cursos", ["Robótica industrial (SENAI, 40 h)", "Excel avançado"]),
        ],
    ),
    Curriculo(
        id="cv06",
        layout="tabela",
        nome="Renata Okamoto Prado",
        cabecalho=["renata.prado@exemplo.com.br | (41) 99123-5560 | CPF 123.456.789-09", "Curitiba - PR"],
        resumo="Estatística, analista de risco de crédito pleno, com experiência em modelos de escoragem e "
        "validação de modelos para o Banco Central.",
        principal=[
            Secao(
                "Experiência",
                [
                    "Analista de Risco de Crédito Pleno, Cooperativa Sul Crédito (2021 a atual): modelos de "
                    "escoragem com regressão logística e XGBoost",
                    "Estagiária de Estatística, IBGE (2019 a 2020): crítica de dados da PNAD Contínua",
                ],
            ),
            Secao("Competências", ["SAS, R, Python, SQL", "Basileia II, IFRS 9, validação de modelos"]),
        ],
        tabela_formacao=[
            ("Especialização em Finanças Quantitativas", "UFPR", "2022 a 2023"),
            ("Bacharelado em Estatística", "UFPR", "2016 a 2020"),
        ],
    ),
    Curriculo(
        id="cv07",
        layout="uma_coluna",
        nome="Júlia Fernandes Araújo",
        cabecalho=["julia.araujo@exemplo.com.br | (71) 98540-6631", "Salvador - BA"],
        resumo="Engenheira Civil recém-formada, interessada em programa de trainee em infraestrutura e "
        "saneamento.",
        principal=[
            Secao("Formação", ["Engenharia Civil, Universidade Federal da Bahia (UFBA), 2020 a 2025"]),
            Secao(
                "Experiência",
                [
                    "Estagiária de Obras, Construtora Atlântico (2024 a 2025): acompanhamento de cronograma e "
                    "medições em obra residencial",
                ],
            ),
            Secao("Competências", ["AutoCAD, Revit, MS Project, orçamento com SINAPI", "Inglês intermediário"]),
            Secao("Trabalho de conclusão", ["Reúso de água cinza em habitações de interesse social"]),
        ],
    ),
    Curriculo(
        id="cv08",
        layout="duas_colunas",
        nome="Marina Albuquerque Teles",
        cabecalho=["marina.teles@exemplo.com.br | (81) 99677-0213", "Rua da Aurora, 88, Recife - PE, CEP 50050-000"],
        resumo="Professora de Matemática no ensino médio e mestranda em Ciência da Computação, pesquisando "
        "aprendizado de máquina aplicado à educação.",
        principal=[
            Secao(
                "Experiência",
                [
                    "Professora de Matemática, Escola Estadual Joaquim Nabuco (2017 a atual)",
                    "Tutora, Olimpíada Brasileira de Matemática das Escolas Públicas (OBMEP), 2019 a 2023",
                ],
            ),
            Secao(
                "Formação",
                [
                    "Mestrado em Ciência da Computação, UFPE, 2025 a 2027 (em andamento)",
                    "Licenciatura em Matemática, UFRPE, 2012 a 2016",
                ],
            ),
        ],
        lateral=[
            Secao("Competências", ["Python", "scikit-learn", "LaTeX", "GeoGebra", "Didática"]),
            Secao("Idiomas", ["Inglês intermediário"]),
        ],
    ),
    Curriculo(
        id="cv09",
        layout="uma_coluna",
        nome="Fernanda Lima Quaresma",
        cabecalho=["fernanda.quaresma@exemplo.com.br | +55 (31) 98822-1904", "Belo Horizonte - MG"],
        resumo="Engenheira de Computação, especialista sênior em nuvem e confiabilidade (SRE), com 11 anos de "
        "experiência em infraestrutura de alta disponibilidade.",
        principal=[
            Secao(
                "Experiência",
                [
                    "Especialista em Confiabilidade, PagFácil Pagamentos (2020 a atual): migração para Kubernetes "
                    "na AWS e disponibilidade de 99,95%",
                    "Analista de Infraestrutura, Telecom Minas (2014 a 2020): automação com Ansible e Terraform",
                ],
            ),
            Secao("Formação", ["Engenharia de Computação, CEFET-MG, 2009 a 2014"]),
            Secao(
                "Competências",
                ["AWS, Kubernetes, Terraform, Prometheus, Go", "Certificação AWS Solutions Architect Professional"],
            ),
        ],
    ),
    Curriculo(
        id="cv10",
        layout="duas_colunas",
        nome="Aline Souza Barreto",
        cabecalho=["aline.barreto@exemplo.com.br | (92) 3622-7781", "Manaus - AM"],
        resumo="Química, analista de laboratório de controle de qualidade na indústria farmacêutica, com foco "
        "em cromatografia e boas práticas de fabricação.",
        principal=[
            Secao(
                "Experiência",
                [
                    "Analista de Controle de Qualidade, Farmamazon (2019 a atual): análises por HPLC e validação "
                    "de métodos segundo a RDC 166",
                    "Técnica de Laboratório, Universidade do Estado do Amazonas (2016 a 2019)",
                ],
            ),
            Secao("Formação", ["Bacharelado em Química, UFAM, 2012 a 2016"]),
        ],
        lateral=[
            Secao("Competências", ["HPLC", "Espectrofotometria UV", "BPF", "ISO 17025", "Excel"]),
            Secao("Idiomas", ["Inglês técnico"]),
        ],
    ),
]


def gabarito(cv: Curriculo) -> str:
    """Texto esperado, na ordem de leitura natural: cabeçalho, resumo, coluna principal e depois a lateral."""
    linhas = [cv.nome, *cv.cabecalho, "Resumo", cv.resumo]
    if cv.tabela_formacao:
        linhas.append("Formação")
        linhas += [f"{curso} {inst} {periodo}" for curso, inst, periodo in cv.tabela_formacao]
    for secao in cv.principal + cv.lateral:
        linhas.append(secao.titulo)
        linhas += secao.itens
    return "\n".join(linhas)
