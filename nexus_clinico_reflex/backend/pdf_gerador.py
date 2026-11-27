import re
from datetime import datetime
from fpdf import FPDF


class PDFExecutivo(FPDF):
    def header(self):
        self.set_font("Arial", "B", 13)
        self.set_text_color(15, 23, 42)
        self.cell(0, 8, "NEXUS CLINICO - DOSSIE EXECUTIVO", border=0, ln=1, align="C")
        self.set_draw_color(6, 182, 212)
        self.set_line_width(0.6)
        self.line(12, 20, 198, 20)
        self.ln(8)

    def footer(self):
        self.set_y(-14)
        self.set_font("Arial", "I", 8)
        self.set_text_color(120, 130, 145)
        self.cell(
            0,
            10,
            f"Pagina {self.page_no()}/{{nb}} | Nexus Clinico - Sistema de Apoio a Decisao Clinica (CDS)",
            0,
            0,
            "C",
        )


def _sanitizar_texto_latin1(texto: str) -> str:
    """Converte emojis, símbolos Unicode e marcações Markdown para texto compatível com Latin-1."""
    mapa_emojis_simbolos = {
        "🔴": "[ALTO]",
        "🟠": "[ALTO]",
        "🟡": "[MEDIO]",
        "⚠️": "[ATENCAO]",
        "⚠": "[ATENCAO]",
        "✅": "[OK]",
        "✔️": "[OK]",
        "✔": "[OK]",
        "❌": "[CRITICO]",
        "🧬": "",
        "🩸": "",
        "🩺": "",
        "📊": "",
        "💊": "",
        "📋": "",
        "→": "->",
        "➔": "->",
        "•": "-",
        "–": "-",
        "—": "-",
        "≥": ">=",
        "≤": "<=",
        "≈": "~",
        "“": '"',
        "”": '"',
        "’": "'",
        "‘": "'",
        "µ": "u",
        "º": "o",
        "ª": "a",
        "**": "",
        "###": "",
        "##": "",
        "#": "",
    }
    for origem, destino in mapa_emojis_simbolos.items():
        texto = texto.replace(origem, destino)

    texto = re.sub(r"[\U00010000-\U0010FFFF]", "", texto)
    return texto.encode("latin-1", "replace").decode("latin-1")


def _calcular_larguras_colunas(num_cols: int, largura_total: float = 186.0) -> list[float]:
    """Define larguras proporcionais para evitar colunas esmagadas em tabelas clínicas."""
    proporcoes: dict[int, list[float]] = {
        3: [0.22, 0.36, 0.42],
        4: [0.08, 0.27, 0.46, 0.19],
        5: [0.11, 0.21, 0.15, 0.17, 0.36],
        6: [0.10, 0.18, 0.12, 0.15, 0.11, 0.34],
    }
    if num_cols in proporcoes:
        return [largura_total * p for p in proporcoes[num_cols]]
    return [largura_total / num_cols] * num_cols


def _contar_linhas_celula(pdf: PDFExecutivo, texto: str, largura_util_celula: float) -> int:
    """Calcula com precisão quantas linhas o multi_cell ocupará com base na largura real da fonte."""
    if not texto:
        return 1
    largura_segura = max(largura_util_celula - 0.5, 4.0)
    total_linhas = 0

    for paragrafo in texto.split("\n"):
        palavras = paragrafo.split(" ")
        if not palavras:
            total_linhas += 1
            continue
        linha_atual = ""
        linhas_par = 1
        for palavra in palavras:
            candidato = f"{linha_atual} {palavra}".strip() if linha_atual else palavra
            if pdf.get_string_width(candidato) <= largura_segura:
                linha_atual = candidato
            else:
                if linha_atual:
                    linhas_par += 1
                largura_palavra = pdf.get_string_width(palavra)
                if largura_palavra > largura_segura:
                    linhas_par += int(largura_palavra / largura_segura)
                    linha_atual = ""
                else:
                    linha_atual = palavra
        total_linhas += linhas_par

    return max(1, total_linhas)


def _renderizar_tabela_markdown(pdf: PDFExecutivo, linhas_tabela: list[str]) -> None:
    """Converte linhas de tabela Markdown (| a | b |) em tabela alinhada sem corte de células."""
    linhas_validas: list[list[str]] = []
    for linha in linhas_tabela:
        conteudo = linha.strip().strip("|")
        celulas = [c.strip() for c in conteudo.split("|")]
        if all(re.fullmatch(r":?-+:?", c.replace(" ", "")) for c in celulas if c):
            continue
        if celulas:
            linhas_validas.append(celulas)

    if not linhas_validas:
        return

    num_cols = max(len(r) for r in linhas_validas)
    larguras = _calcular_larguras_colunas(num_cols, 186.0)
    altura_texto = 4.3
    padding_v = 1.4

    pdf.ln(2)
    for idx_row, row in enumerate(linhas_validas):
        while len(row) < num_cols:
            row.append("")

        is_header = idx_row == 0
        if is_header:
            pdf.set_fill_color(226, 232, 240)
            pdf.set_font("Arial", "B", 8.5)
            pdf.set_text_color(15, 23, 42)
        else:
            pdf.set_fill_color(248, 250, 252) if idx_row % 2 == 1 else pdf.set_fill_color(255, 255, 255)
            pdf.set_font("Arial", "", 8.5)
            pdf.set_text_color(30, 41, 59)

        max_linhas_celula = 1
        for idx_col, cel in enumerate(row):
            qtd = _contar_linhas_celula(pdf, cel, larguras[idx_col] - 3.0)
            if qtd > max_linhas_celula:
                max_linhas_celula = qtd

        altura_linha = max_linhas_celula * altura_texto + (padding_v * 2)

        if pdf.get_y() + altura_linha > 274:
            pdf.add_page()

        y_inicio = pdf.get_y()
        x_cursor = pdf.l_margin
        pdf.set_draw_color(203, 213, 225)

        pdf.set_auto_page_break(auto=False)
        for idx_col, cel in enumerate(row):
            w_col = larguras[idx_col]
            pdf.rect(x_cursor, y_inicio, w_col, altura_linha, style="DF")
            pdf.set_xy(x_cursor + 1.5, y_inicio + padding_v)
            pdf.multi_cell(w_col - 3.0, altura_texto, txt=cel, border=0, align="L")
            x_cursor += w_col
        pdf.set_auto_page_break(auto=True, margin=16)

        pdf.set_xy(pdf.l_margin, y_inicio + altura_linha)
    pdf.ln(3)


def gerar_pdf_simples(texto_laudo: str, nome_paciente: str) -> bytes:
    """Gera o PDF clínico formatado com suporte a tabelas e quebra limpa de página."""
    pdf = PDFExecutivo()
    pdf.set_margins(12, 12, 12)
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.alias_nb_pages()
    pdf.add_page()

    nome_formatado = _sanitizar_texto_latin1(nome_paciente.strip().title())
    texto_limpo = _sanitizar_texto_latin1(texto_laudo)

    data_atual = datetime.now().strftime("%d/%m/%Y as %H:%M")
    pdf.set_fill_color(241, 245, 249)
    pdf.set_draw_color(203, 213, 225)
    pdf.set_font("Arial", "B", 10.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 7.5, f"  Paciente: {nome_formatado}", border="LTR", ln=1, fill=True)
    pdf.set_font("Arial", "", 9)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(0, 6.5, f"  Data da Analise: {data_atual}", border="LBR", ln=1, fill=True)
    pdf.ln(5)

    linhas = texto_limpo.split("\n")
    buffer_tabela: list[str] = []

    for linha in linhas:
        texto_linha = linha.strip()

        if texto_linha.startswith("|") and texto_linha.endswith("|"):
            buffer_tabela.append(texto_linha)
            continue
        elif buffer_tabela:
            _renderizar_tabela_markdown(pdf, buffer_tabela)
            buffer_tabela = []

        if not texto_linha:
            pdf.ln(2.5)
            continue

        eh_titulo_secao = bool(re.match(r"^\d+(\.\d+)?\s+[A-ZÀ-Ú]", texto_linha))
        eh_caixa_alta = texto_linha.isupper() and len(texto_linha) > 4 and not texto_linha.startswith("-")

        if eh_titulo_secao or eh_caixa_alta:
            pdf.ln(3.5)
            pdf.set_font("Arial", "B", 10.5)
            pdf.set_text_color(14, 116, 144)
            pdf.multi_cell(0, 5.8, txt=texto_linha)
            pdf.set_draw_color(226, 232, 240)
            pdf.line(12, pdf.get_y(), 198, pdf.get_y())
            pdf.ln(1.5)
        elif texto_linha.startswith(">"):
            texto_alerta = texto_linha.lstrip("> ").strip()
            pdf.ln(1.5)
            pdf.set_fill_color(254, 242, 242)
            pdf.set_font("Arial", "B", 9.5)
            pdf.set_text_color(153, 27, 27)
            pdf.multi_cell(0, 5.2, txt=texto_alerta, fill=True)
            pdf.ln(1.5)
        elif "RESSALVA LEGAL" in texto_linha.upper() or "RESPONSABILIDADE" in texto_linha.upper():
            pdf.ln(3)
            pdf.set_font("Arial", "BI", 8.5)
            pdf.set_text_color(153, 27, 27)
            pdf.multi_cell(0, 4.8, txt=texto_linha)
        else:
            pdf.set_font("Arial", "", 9.5)
            pdf.set_text_color(30, 41, 59)
            pdf.multi_cell(0, 5.2, txt=texto_linha)

    if buffer_tabela:
        _renderizar_tabela_markdown(pdf, buffer_tabela)

    saida = pdf.output(dest="S")
    return saida.encode("latin-1") if isinstance(saida, str) else bytes(saida)