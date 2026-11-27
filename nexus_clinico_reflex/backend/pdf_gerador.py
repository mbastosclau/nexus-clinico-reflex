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

    # Remove eventuais emojis residuais fora do plano BMP (evita '?')
    texto = re.sub(r"[\U00010000-\U0010FFFF]", "", texto)
    return texto.encode("latin-1", "replace").decode("latin-1")


def _renderizar_tabela_markdown(pdf: PDFExecutivo, linhas_tabela: list[str]) -> None:
    """Converte linhas de tabela Markdown (| a | b |) em tabela alinhada no FPDF."""
    linhas_validas: list[list[str]] = []
    for linha in linhas_tabela:
        conteudo = linha.strip().strip("|")
        celulas = [c.strip() for c in conteudo.split("|")]
        # Ignora a linha separadora (ex: --- | ---)
        if all(re.fullmatch(r":?-+:?", c.replace(" ", "")) for c in celulas if c):
            continue
        if celulas:
            linhas_validas.append(celulas)

    if not linhas_validas:
        return

    num_cols = max(len(r) for r in linhas_validas)
    largura_util = 186.0  # 210mm A4 - 24mm margens
    largura_col = largura_util / num_cols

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

        # Calcula altura necessária da linha conforme quebra de texto
        max_linhas_celula = 1
        for cel in row:
            chars_por_linha = max(int(largura_col / 1.9), 8)
            qtd = max(1, (len(cel) + chars_por_linha - 1) // chars_por_linha)
            if qtd > max_linhas_celula:
                max_linhas_celula = qtd
        altura_linha = max_linhas_celula * 4.5 + 2

        if pdf.get_y() + altura_linha > 272:
            pdf.add_page()

        y_inicio = pdf.get_y()
        x_inicio = pdf.get_x()
        pdf.set_draw_color(203, 213, 225)

        for idx_col, cel in enumerate(row):
            x_col = x_inicio + idx_col * largura_col
            pdf.rect(x_col, y_inicio, largura_col, altura_linha, style="DF")
            pdf.set_xy(x_col + 1.5, y_inicio + 1)
            pdf.multi_cell(largura_col - 3, 4.3, txt=cel, border=0, align="L")

        pdf.set_xy(x_inicio, y_inicio + altura_linha)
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

    # Bloco de identificação do paciente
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

        # Agrupa linhas consecutivas de tabela Markdown
        if texto_linha.startswith("|") and texto_linha.endswith("|"):
            buffer_tabela.append(texto_linha)
            continue
        elif buffer_tabela:
            _renderizar_tabela_markdown(pdf, buffer_tabela)
            buffer_tabela = []

        if not texto_linha:
            pdf.ln(2.5)
            continue

        # Títulos principais numerados (ex: "1. SINTESE CLINICA..." ou "2.1 Hematologia")
        eh_titulo_secao = bool(re.match(r"^\d+(\.\d+)?\s+[A-ZÀ-Ú]", texto_linha))
        eh_caixa_alta = texto_linha.isupper() and len(texto_linha) > 4 and not texto_linha.startswith("-")

        if eh_titulo_secao or eh_caixa_alta:
            pdf.ln(3.5)
            pdf.set_font("Arial", "B", 10.5)
            pdf.set_text_color(14, 116, 144)  # Ciano escuro clínico
            pdf.multi_cell(0, 5.8, txt=texto_linha)
            pdf.set_draw_color(226, 232, 240)
            pdf.line(12, pdf.get_y(), 198, pdf.get_y())
            pdf.ln(1.5)
        elif texto_linha.startswith(">"):
            # Destaque de alerta clínico (blockquote)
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