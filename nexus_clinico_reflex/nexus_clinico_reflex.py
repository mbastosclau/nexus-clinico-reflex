from typing import Any
import reflex as rx
from .state import ClinicoState


# ==============================================================================
# ESTILOS E PALETA CLÍNICA
# ==============================================================================
BG_DARK = "#090d16"
BG_CARD = "#111827"
BG_INPUT = "#0f172a"
BORDER_SUBTLE = "#1e293b"
ACCENT_CYAN = "#06b6d4"


def badge_cota_sidebar() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.text(
                    "Cota Mensal de Dossiês",
                    size="1",
                    weight="medium",
                    color="#94a3b8",
                ),
                rx.spacer(),
                rx.badge(
                    f"{ClinicoState.laudos_mes_atual} / {ClinicoState.cota_mensal_limite}",
                    color_scheme=ClinicoState.cor_barra_cota,
                    variant="soft",
                    size="1",
                ),
                width="100%",
                align="center",
            ),
            rx.progress(
                value=ClinicoState.percentual_cota,
                max=100,
                color_scheme=ClinicoState.cor_barra_cota,
                size="1",
                width="100%",
            ),
            spacing="2",
            width="100%",
        ),
        padding="12px",
        border_radius="10px",
        bg=BG_INPUT,
        border=f"1px solid {BORDER_SUBTLE}",
        width="100%",
    )


# ==============================================================================
# TELA DE AUTENTICAÇÃO (LOGIN / REGISTRO PROFISSIONAL)
# ==============================================================================
def tela_autenticacao() -> rx.Component:
    return rx.center(
        rx.box(
            rx.vstack(
                rx.hstack(
                    rx.icon("activity", size=28, color=ACCENT_CYAN),
                    rx.heading("Nexus Clínico", size="6", color="white"),
                    align="center",
                    spacing="2",
                ),
                rx.text(
                    "Inteligência Clínica, Hematologia, Bioquímica e Bioimpedância",
                    size="2",
                    color="#94a3b8",
                    text_align="center",
                ),
                rx.tabs.root(
                    rx.tabs.list(
                        rx.tabs.trigger("Entrar", value="login"),
                        rx.tabs.trigger("Novo Profissional", value="registro"),
                        width="100%",
                    ),
                    rx.tabs.content(
                        rx.vstack(
                            rx.input(
                                placeholder="E-mail profissional",
                                value=ClinicoState.email_login,
                                on_change=ClinicoState.set_email_login,
                                type="email",
                                size="3",
                                width="100%",
                            ),
                            rx.input(
                                placeholder="Senha",
                                value=ClinicoState.senha_login,
                                on_change=ClinicoState.set_senha_login,
                                type="password",
                                size="3",
                                width="100%",
                            ),
                            rx.button(
                                rx.cond(
                                    ClinicoState.em_processamento,
                                    rx.spinner(size="2"),
                                    rx.icon("log-in", size=18),
                                ),
                                "Acessar Plataforma",
                                on_click=ClinicoState.fazer_login,
                                disabled=ClinicoState.em_processamento,
                                color_scheme="cyan",
                                size="3",
                                width="100%",
                                cursor="pointer",
                            ),
                            spacing="3",
                            padding_top="16px",
                            width="100%",
                        ),
                        value="login",
                    ),
                    rx.tabs.content(
                        rx.vstack(
                            rx.input(
                                placeholder="Nome completo (ex: Dr. Marcelo Bastos)",
                                value=ClinicoState.nome_registro,
                                on_change=ClinicoState.set_nome_registro,
                                size="3",
                                width="100%",
                            ),
                            rx.input(
                                placeholder="E-mail profissional",
                                value=ClinicoState.email_login,
                                on_change=ClinicoState.set_email_login,
                                type="email",
                                size="3",
                                width="100%",
                            ),
                            rx.input(
                                placeholder="Senha (mínimo 6 caracteres)",
                                value=ClinicoState.senha_login,
                                on_change=ClinicoState.set_senha_login,
                                type="password",
                                size="3",
                                width="100%",
                            ),
                            rx.button(
                                rx.cond(
                                    ClinicoState.em_processamento,
                                    rx.spinner(size="2"),
                                    rx.icon("user-plus", size=18),
                                ),
                                "Criar Conta Profissional",
                                on_click=ClinicoState.registrar_profissional,
                                disabled=ClinicoState.em_processamento,
                                color_scheme="teal",
                                size="3",
                                width="100%",
                                cursor="pointer",
                            ),
                            spacing="3",
                            padding_top="16px",
                            width="100%",
                        ),
                        value="registro",
                    ),
                    default_value="login",
                    width="100%",
                ),
                rx.text(
                    "Ambiente protegido por criptografia e isolamento RLS (LGPD).",
                    size="1",
                    color="#64748b",
                    text_align="center",
                ),
                spacing="4",
                align="center",
                width="100%",
            ),
            padding="32px",
            border_radius="16px",
            bg=BG_CARD,
            border=f"1px solid {BORDER_SUBTLE}",
            width="100%",
            max_width="440px",
            box_shadow="0 20px 40px rgba(0,0,0,0.45)",
        ),
        min_height="100vh",
        bg=BG_DARK,
        padding="20px",
    )


# ==============================================================================
# SIDEBAR CLÍNICA (PACIENTES, BIOMETRIA, COTA E ADMIN)
# ==============================================================================
def sidebar_clinica() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.icon("activity", size=24, color=ACCENT_CYAN),
                rx.vstack(
                    rx.heading("Nexus Clínico", size="4", color="white"),
                    rx.text(
                        ClinicoState.nome_profissional,
                        size="1",
                        color="#94a3b8",
                        trim="both",
                    ),
                    spacing="0",
                    align="start",
                ),
                rx.spacer(),
                rx.button(
                    rx.icon("log-out", size=15),
                    on_click=ClinicoState.logout,
                    variant="ghost",
                    color_scheme="red",
                    size="1",
                    title="Encerrar sessão",
                    cursor="pointer",
                ),
                width="100%",
                align="center",
            ),
            badge_cota_sidebar(),
            rx.cond(
                ClinicoState.is_admin,
                rx.button(
                    rx.icon("shield-check", size=16),
                    "Painel Administrativo & TCC",
                    on_click=rx.redirect("/admin"),
                    variant="soft",
                    color_scheme="amber",
                    size="2",
                    width="100%",
                    cursor="pointer",
                ),
            ),
            rx.divider(border_color=BORDER_SUBTLE),
            rx.text("PRONTUÁRIO DO PACIENTE", size="1", weight="bold", color="#64748b"),
            rx.segmented_control.root(
                rx.segmented_control.item("Selecionar", value="Selecionar Existente"),
                rx.segmented_control.item("Novo Cadastro", value="Novo Paciente"),
                value=ClinicoState.modo_paciente,
                on_change=ClinicoState.set_modo_paciente,
                size="1",
                width="100%",
            ),
            rx.cond(
                ClinicoState.modo_paciente == "Selecionar Existente",
                rx.vstack(
                    rx.select(
                        ClinicoState.lista_pacientes,
                        value=ClinicoState.paciente_ativo,
                        on_change=ClinicoState.set_paciente_ativo,
                        placeholder="Selecione um paciente...",
                        width="100%",
                    ),
                    rx.cond(
                        ClinicoState.paciente_ativo != "",
                        rx.button(
                            rx.icon("trash-2", size=14),
                            "Excluir Prontuário (LGPD)",
                            on_click=ClinicoState.excluir_paciente,
                            variant="ghost",
                            color_scheme="red",
                            size="1",
                            width="100%",
                            cursor="pointer",
                        ),
                    ),
                    spacing="2",
                    width="100%",
                ),
                rx.vstack(
                    rx.input(
                        placeholder="Nome completo do paciente",
                        value=ClinicoState.novo_nome_paciente,
                        on_change=ClinicoState.set_novo_nome_paciente,
                        width="100%",
                    ),
                    rx.button(
                        rx.icon("user-plus", size=15),
                        "Cadastrar Paciente",
                        on_click=ClinicoState.confirmar_novo_paciente,
                        color_scheme="cyan",
                        size="2",
                        width="100%",
                        cursor="pointer",
                    ),
                    spacing="2",
                    width="100%",
                ),
            ),
            rx.divider(border_color=BORDER_SUBTLE),
            rx.text("BIOMETRIA E CONTEXTO", size="1", weight="bold", color="#64748b"),
            rx.hstack(
                rx.vstack(
                    rx.text("Idade", size="1", color="#94a3b8"),
                    rx.input(
                        value=ClinicoState.idade_paciente,
                        on_change=ClinicoState.set_idade_paciente,
                        width="100%",
                    ),
                    spacing="1",
                    width="50%",
                ),
                rx.vstack(
                    rx.text("Peso (kg)", size="1", color="#94a3b8"),
                    rx.input(
                        value=ClinicoState.peso_paciente,
                        on_change=ClinicoState.set_peso_paciente,
                        width="100%",
                    ),
                    spacing="1",
                    width="50%",
                ),
                width="100%",
                spacing="2",
            ),
            rx.vstack(
                rx.text("Sexo Biológico", size="1", color="#94a3b8"),
                rx.select(
                    ["Masculino", "Feminino"],
                    value=ClinicoState.sexo_paciente,
                    on_change=ClinicoState.set_sexo_paciente,
                    width="100%",
                ),
                spacing="1",
                width="100%",
            ),
            rx.vstack(
                rx.text("Nível de Atividade Física", size="1", color="#94a3b8"),
                rx.select(
                    [
                        "Sedentário",
                        "Leve (1-2x/semana)",
                        "Moderado (Musculação 3-4x)",
                        "Intenso / Atleta (5-6x/semana)",
                    ],
                    value=ClinicoState.atividade_fisica,
                    on_change=ClinicoState.set_atividade_fisica,
                    width="100%",
                ),
                spacing="1",
                width="100%",
            ),
            rx.vstack(
                rx.text("Objetivo Clínico", size="1", color="#94a3b8"),
                rx.select(
                    [
                        "Emagrecimento (Foco Clínico / Síndrome Metabólica)",
                        "Hipertrofia e Recomposição Corporal",
                        "Longevidade, Saúde Hormonal e Prevenção",
                        "Investigação de Fadiga / Alterações Metabólicas",
                    ],
                    value=ClinicoState.objetivo_paciente,
                    on_change=ClinicoState.set_objetivo_paciente,
                    width="100%",
                ),
                spacing="1",
                width="100%",
            ),
            rx.button(
                rx.icon("save", size=15),
                "Salvar Biometria",
                on_click=ClinicoState.salvar_perfil_biometrico,
                variant="soft",
                color_scheme="cyan",
                size="2",
                width="100%",
                cursor="pointer",
            ),
            spacing="3",
            width="100%",
        ),
        width="330px",
        min_width="330px",
        min_height="100vh",
        padding="20px",
        bg=BG_CARD,
        border_right=f"1px solid {BORDER_SUBTLE}",
    )


# ==============================================================================
# ÁREA PRINCIPAL DE ANÁLISE, GRÁFICOS EVOLUTIVOS E HISTÓRICO LONGITUDINAL
# ==============================================================================
def card_upload_exames() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.icon("file-scan", size=20, color=ACCENT_CYAN),
                rx.heading("1. Importação de Exames (PDF)", size="4", color="white"),
                rx.spacer(),
                rx.button(
                    rx.icon("rotate-ccw", size=14),
                    "Limpar Anexos",
                    on_click=ClinicoState.limpar_uploads,
                    variant="ghost",
                    color_scheme="gray",
                    size="1",
                    cursor="pointer",
                ),
                width="100%",
                align="center",
            ),
            rx.grid(
                rx.box(
                    rx.vstack(
                        rx.text(
                            "Hematologia & Bioquímica (Sangue)",
                            size="2",
                            weight="bold",
                            color="#e2e8f0",
                        ),
                        rx.upload(
                            rx.vstack(
                                rx.icon("upload", size=20, color=ACCENT_CYAN),
                                rx.text(
                                    "Arraste PDFs ou clique para selecionar",
                                    size="1",
                                    color="#94a3b8",
                                ),
                                align="center",
                                spacing="1",
                            ),
                            id="up_sangue",
                            accept={"application/pdf": [".pdf"]},
                            multiple=True,
                            border=f"1px dashed {ACCENT_CYAN}",
                            border_radius="8px",
                            padding="14px",
                            width="100%",
                            cursor="pointer",
                        ),
                        rx.foreach(
                            rx.selected_files("up_sangue"),
                            lambda f: rx.text(f"• {f}", size="1", color="#cbd5e1"),
                        ),
                        rx.button(
                            "Confirmar Exames de Sangue",
                            on_click=ClinicoState.confirmar_sangue(
                                rx.upload_files(upload_id="up_sangue")
                            ),
                            size="2",
                            color_scheme="cyan",
                            variant="soft",
                            width="100%",
                            cursor="pointer",
                        ),
                        rx.foreach(
                            ClinicoState.arquivos_sangue,
                            lambda arq: rx.badge(
                                f"✓ {arq}", color_scheme="green", variant="soft", size="1"
                            ),
                        ),
                        spacing="2",
                        width="100%",
                    ),
                    padding="14px",
                    border_radius="10px",
                    bg=BG_INPUT,
                    border=f"1px solid {BORDER_SUBTLE}",
                ),
                rx.box(
                    rx.vstack(
                        rx.text(
                            "Bioimpedância / Composição Corporal",
                            size="2",
                            weight="bold",
                            color="#e2e8f0",
                        ),
                        rx.upload(
                            rx.vstack(
                                rx.icon("activity", size=20, color="#14b8a6"),
                                rx.text(
                                    "Arraste laudo InBody / Bioimpedância",
                                    size="1",
                                    color="#94a3b8",
                                ),
                                align="center",
                                spacing="1",
                            ),
                            id="up_bio",
                            accept={"application/pdf": [".pdf"]},
                            multiple=True,
                            border="1px dashed #14b8a6",
                            border_radius="8px",
                            padding="14px",
                            width="100%",
                            cursor="pointer",
                        ),
                        rx.foreach(
                            rx.selected_files("up_bio"),
                            lambda f: rx.text(f"• {f}", size="1", color="#cbd5e1"),
                        ),
                        rx.button(
                            "Confirmar Bioimpedância",
                            on_click=ClinicoState.confirmar_bio(
                                rx.upload_files(upload_id="up_bio")
                            ),
                            size="2",
                            color_scheme="teal",
                            variant="soft",
                            width="100%",
                            cursor="pointer",
                        ),
                        rx.foreach(
                            ClinicoState.arquivos_bio,
                            lambda arq: rx.badge(
                                f"✓ {arq}", color_scheme="green", variant="soft", size="1"
                            ),
                        ),
                        spacing="2",
                        width="100%",
                    ),
                    padding="14px",
                    border_radius="10px",
                    bg=BG_INPUT,
                    border=f"1px solid {BORDER_SUBTLE}",
                ),
                columns="2",
                spacing="4",
                width="100%",
            ),
            spacing="3",
            width="100%",
        ),
        padding="20px",
        border_radius="12px",
        bg=BG_CARD,
        border=f"1px solid {BORDER_SUBTLE}",
        width="100%",
    )


def card_configuracao_analise() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.icon("brain-circuit", size=20, color=ACCENT_CYAN),
                rx.heading("2. Diretriz de Análise e Anamnese", size="4", color="white"),
                align="center",
                spacing="2",
            ),
            rx.select(
                [
                    "Performance, Emagrecimento e Endocrinologia",
                    "Hematologia Clínica e Metabolismo do Ferro",
                    "Risco Cardiometabólico e Perfil Lipídico Avançado",
                    "Check-up Preventivo Integral",
                ],
                value=ClinicoState.modulo_analise,
                on_change=ClinicoState.set_modulo_analise,
                size="3",
                width="100%",
            ),
            rx.text_area(
                placeholder="Descreva queixas atuais, medicamentos em uso, suplementação ou observações clínicas relevantes...",
                value=ClinicoState.contexto_clinico,
                on_change=ClinicoState.set_contexto_clinico,
                rows="3",
                width="100%",
            ),
            rx.button(
                rx.cond(
                    ClinicoState.em_processamento,
                    rx.spinner(size="2"),
                    rx.icon("sparkles", size=18),
                ),
                rx.cond(
                    ClinicoState.em_processamento,
                    "Processando Dossiê Clínico...",
                    "Gerar Dossiê Clínico Completo",
                ),
                on_click=ClinicoState.processar_laudo,
                disabled=ClinicoState.em_processamento,
                color_scheme="cyan",
                size="3",
                width="100%",
                cursor="pointer",
            ),
            spacing="3",
            width="100%",
        ),
        padding="20px",
        border_radius="12px",
        bg=BG_CARD,
        border=f"1px solid {BORDER_SUBTLE}",
        width="100%",
    )


def linha_comparativa_evolucao(item: dict[str, str]) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(item["marcador"], weight="bold", color="white")),
        rx.table.cell(rx.text(item["unidade"], size="1", color="#94a3b8")),
        rx.table.cell(rx.text(item["inicial"], size="2", color="#cbd5e1")),
        rx.table.cell(rx.text(item["atual"], size="2", color="white", weight="medium")),
        rx.table.cell(rx.badge(item["delta"], color_scheme="cyan", variant="soft")),
        rx.table.cell(rx.badge(item["variacao_pct"], color_scheme="teal", variant="soft")),
    )


def painel_graficos_evolucao() -> rx.Component:
    return rx.cond(
        ClinicoState.dados_grafico_evolucao.length() > 0,
        rx.vstack(
            rx.grid(
                # Gráfico 1: Composição Corporal & Peso
                rx.box(
                    rx.vstack(
                        rx.hstack(
                            rx.icon("trending-down", size=18, color="#06b6d4"),
                            rx.text(
                                "Curva de Composição Corporal",
                                weight="bold",
                                size="3",
                                color="white",
                            ),
                            align="center",
                            spacing="2",
                        ),
                        rx.recharts.line_chart(
                            rx.recharts.line(
                                data_key="peso",
                                name="Peso (kg)",
                                stroke="#06b6d4",
                                stroke_width=2,
                            ),
                            rx.recharts.line(
                                data_key="gordura_corporal",
                                name="Gordura (%)",
                                stroke="#f59e0b",
                                stroke_width=2,
                            ),
                            rx.recharts.line(
                                data_key="massa_muscular",
                                name="Massa Muscular (kg)",
                                stroke="#22c55e",
                                stroke_width=2,
                            ),
                            rx.recharts.x_axis(data_key="data", stroke="#94a3b8"),
                            rx.recharts.y_axis(stroke="#94a3b8"),
                            rx.recharts.cartesian_grid(stroke_dasharray="3 3", stroke="#1e293b"),
                            rx.recharts.tooltip(),
                            rx.recharts.legend(),
                            data=ClinicoState.dados_grafico_evolucao,
                            width="100%",
                            height=240,
                        ),
                        spacing="2",
                        width="100%",
                    ),
                    padding="16px",
                    border_radius="12px",
                    bg=BG_CARD,
                    border=f"1px solid {BORDER_SUBTLE}",
                ),
                # Gráfico 2: Perfil Metabólico & Lipídico
                rx.box(
                    rx.vstack(
                        rx.hstack(
                            rx.icon("activity", size=18, color="#14b8a6"),
                            rx.text(
                                "Evolução Metabólica & Lipídica",
                                weight="bold",
                                size="3",
                                color="white",
                            ),
                            align="center",
                            spacing="2",
                        ),
                        rx.recharts.line_chart(
                            rx.recharts.line(
                                data_key="glicemia",
                                name="Glicemia (mg/dL)",
                                stroke="#ec4899",
                                stroke_width=2,
                            ),
                            rx.recharts.line(
                                data_key="ldl",
                                name="LDL (mg/dL)",
                                stroke="#f97316",
                                stroke_width=2,
                            ),
                            rx.recharts.line(
                                data_key="hdl",
                                name="HDL (mg/dL)",
                                stroke="#10b981",
                                stroke_width=2,
                            ),
                            rx.recharts.line(
                                data_key="triglicerideos",
                                name="Triglicerídeos",
                                stroke="#8b5cf6",
                                stroke_width=2,
                            ),
                            rx.recharts.x_axis(data_key="data", stroke="#94a3b8"),
                            rx.recharts.y_axis(stroke="#94a3b8"),
                            rx.recharts.cartesian_grid(stroke_dasharray="3 3", stroke="#1e293b"),
                            rx.recharts.tooltip(),
                            rx.recharts.legend(),
                            data=ClinicoState.dados_grafico_evolucao,
                            width="100%",
                            height=240,
                        ),
                        spacing="2",
                        width="100%",
                    ),
                    padding="16px",
                    border_radius="12px",
                    bg=BG_CARD,
                    border=f"1px solid {BORDER_SUBTLE}",
                ),
                columns="2",
                spacing="4",
                width="100%",
            ),
            # Tabela Comparativa de Melhora (Delta e %)
            rx.cond(
                ClinicoState.tabela_comparativa_evolucao.length() > 0,
                rx.box(
                    rx.vstack(
                        rx.hstack(
                            rx.icon("git-compare", size=18, color=ACCENT_CYAN),
                            rx.text(
                                "Cruzamento Comparativo de Evolução (Primeira Coleta vs. Atual)",
                                weight="bold",
                                size="3",
                                color="white",
                            ),
                            align="center",
                            spacing="2",
                        ),
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("Biomarcador / Métrica"),
                                    rx.table.column_header_cell("Unidade"),
                                    rx.table.column_header_cell("1ª Avaliação"),
                                    rx.table.column_header_cell("Avaliação Atual"),
                                    rx.table.column_header_cell("Variação (Δ)"),
                                    rx.table.column_header_cell("Evolução (%)"),
                                )
                            ),
                            rx.table.body(
                                rx.foreach(
                                    ClinicoState.tabela_comparativa_evolucao,
                                    linha_comparativa_evolucao,
                                )
                            ),
                            width="100%",
                        ),
                        spacing="3",
                        width="100%",
                    ),
                    padding="16px",
                    border_radius="12px",
                    bg=BG_CARD,
                    border=f"1px solid {BORDER_SUBTLE}",
                    width="100%",
                ),
            ),
            spacing="4",
            width="100%",
        ),
    )


def item_historico(item: dict[str, str]) -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.badge(item["data"], color_scheme="cyan", variant="soft"),
                rx.text(item["modulo"], weight="bold", size="2", color="white"),
                rx.spacer(),
                rx.button(
                    rx.icon("download", size=14),
                    "Baixar PDF",
                    on_click=lambda: ClinicoState.baixar_laudo_historico(
                        item["laudo"], item["data"]
                    ),
                    size="1",
                    variant="soft",
                    color_scheme="cyan",
                    cursor="pointer",
                ),
                width="100%",
                align="center",
            ),
            rx.box(
                rx.markdown(item["laudo"]),
                max_height="260px",
                overflow_y="auto",
                padding="12px",
                border_radius="8px",
                bg=BG_INPUT,
                width="100%",
            ),
            spacing="2",
            width="100%",
        ),
        padding="16px",
        border_radius="10px",
        bg=BG_CARD,
        border=f"1px solid {BORDER_SUBTLE}",
        width="100%",
    )


def workspace_clinico() -> rx.Component:
    return rx.flex(
        sidebar_clinica(),
        rx.box(
            rx.vstack(
                rx.hstack(
                    rx.vstack(
                        rx.text("PACIENTE EM ATENDIMENTO", size="1", color="#64748b"),
                        rx.heading(
                            rx.cond(
                                ClinicoState.paciente_ativo != "",
                                ClinicoState.paciente_ativo,
                                "Nenhum paciente selecionado",
                            ),
                            size="6",
                            color="white",
                        ),
                        spacing="0",
                        align="start",
                    ),
                    rx.spacer(),
                    rx.cond(
                        ClinicoState.laudo_texto != "",
                        rx.button(
                            rx.icon("file-down", size=16),
                            "Exportar Dossiê PDF",
                            on_click=ClinicoState.baixar_pdf,
                            color_scheme="green",
                            size="2",
                            cursor="pointer",
                        ),
                    ),
                    width="100%",
                    align="center",
                    padding="16px 20px",
                    border_radius="12px",
                    bg=BG_CARD,
                    border=f"1px solid {BORDER_SUBTLE}",
                ),
                rx.tabs.root(
                    rx.tabs.list(
                        rx.tabs.trigger("Nova Análise Clínica", value="analise"),
                        rx.tabs.trigger(
                            "Gráficos & Histórico Longitudinal", value="historico"
                        ),
                    ),
                    rx.tabs.content(
                        rx.vstack(
                            card_upload_exames(),
                            card_configuracao_analise(),
                            rx.cond(
                                ClinicoState.laudo_texto != "",
                                rx.box(
                                    rx.vstack(
                                        rx.hstack(
                                            rx.icon("file-check-2", size=20, color="#22c55e"),
                                            rx.heading(
                                                "Dossiê Clínico Gerado",
                                                size="4",
                                                color="white",
                                            ),
                                            rx.spacer(),
                                            rx.button(
                                                rx.icon("download", size=15),
                                                "Baixar PDF",
                                                on_click=ClinicoState.baixar_pdf,
                                                color_scheme="green",
                                                size="2",
                                                cursor="pointer",
                                            ),
                                            width="100%",
                                            align="center",
                                        ),
                                        rx.divider(border_color=BORDER_SUBTLE),
                                        rx.markdown(ClinicoState.laudo_texto),
                                        spacing="3",
                                        width="100%",
                                    ),
                                    padding="24px",
                                    border_radius="12px",
                                    bg=BG_CARD,
                                    border="1px solid #166534",
                                    width="100%",
                                ),
                            ),
                            spacing="4",
                            padding_top="16px",
                            width="100%",
                        ),
                        value="analise",
                    ),
                    rx.tabs.content(
                        rx.vstack(
                            painel_graficos_evolucao(),
                            rx.cond(
                                ClinicoState.historico_consultas.length() > 0,
                                rx.foreach(
                                    ClinicoState.historico_consultas,
                                    item_historico,
                                ),
                                rx.center(
                                    rx.text(
                                        "Nenhum registro clínico encontrado para este paciente.",
                                        color="#64748b",
                                        size="2",
                                    ),
                                    padding="40px",
                                    width="100%",
                                ),
                            ),
                            spacing="4",
                            padding_top="16px",
                            width="100%",
                        ),
                        value="historico",
                    ),
                    default_value="analise",
                    width="100%",
                ),
                spacing="4",
                width="100%",
                max_width="1150px",
                margin="0 auto",
            ),
            flex="1",
            padding="24px",
            min_height="100vh",
            bg=BG_DARK,
        ),
        width="100%",
        min_height="100vh",
    )


def index() -> rx.Component:
    return rx.cond(
        ClinicoState.esta_autenticado,
        workspace_clinico(),
        tela_autenticacao(),
    )


# ==============================================================================
# ROTA /ADMIN — GOVERNANÇA, PESQUISA CIENTÍFICA (TCC/ARTIGOS) E EXPORTAÇÃO CSV
# ==============================================================================
def kpi_admin(titulo: str, valor: int, icone: str, cor: str) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.vstack(
                rx.text(titulo, size="2", color="#94a3b8"),
                rx.heading(valor, size="7", color="white"),
                spacing="1",
                align="start",
            ),
            rx.spacer(),
            rx.icon(icone, size=28, color=cor),
            width="100%",
            align="center",
        ),
        padding="20px",
        border_radius="12px",
        bg=BG_CARD,
        border=f"1px solid {BORDER_SUBTLE}",
        width="100%",
    )


def linha_profissional(prof: dict[str, str]) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(prof["nome"], weight="bold", color="white")),
        rx.table.cell(rx.text(prof["email"], color="#cbd5e1")),
        rx.table.cell(rx.text(prof["criado_em"], color="#94a3b8")),
        rx.table.cell(rx.text(prof["ultimo_acesso"], color="#94a3b8")),
        rx.table.cell(rx.badge(prof["total_pacientes"], color_scheme="cyan")),
        rx.table.cell(rx.badge(prof["total_laudos"], color_scheme="green")),
    )


def linha_paciente_admin(pac: dict[str, str]) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(pac["nome"], weight="bold", color="white")),
        rx.table.cell(rx.text(pac["profissional"], color="#cbd5e1")),
        rx.table.cell(rx.badge(pac["total_laudos"], color_scheme="teal")),
    )


def linha_log_acesso(log: dict[str, str]) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(log["data"], size="1", color="#94a3b8")),
        rx.table.cell(rx.text(log["email"], size="2", color="white")),
        rx.table.cell(rx.badge(log["acao"], color_scheme="amber", variant="soft")),
        rx.table.cell(rx.text(log["detalhes"], size="2", color="#cbd5e1")),
    )


def linha_laudo_admin(item: dict[str, str]) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(item["data"], size="1", color="#94a3b8")),
        rx.table.cell(rx.text(item["profissional"], size="2", color="#cbd5e1")),
        rx.table.cell(rx.text(item["paciente"], weight="bold", color="white")),
        rx.table.cell(rx.badge(item["modulo"], color_scheme="cyan", variant="soft")),
        rx.table.cell(
            rx.hstack(
                rx.button(
                    rx.icon("eye", size=14),
                    "Ler",
                    on_click=lambda: ClinicoState.abrir_laudo_admin(
                        f"{item['paciente']} ({item['data']})", item["laudo"]
                    ),
                    size="1",
                    variant="soft",
                    color_scheme="cyan",
                    cursor="pointer",
                ),
                rx.button(
                    rx.icon("download", size=14),
                    "PDF",
                    on_click=lambda: ClinicoState.baixar_pdf_admin(
                        item["laudo"], item["paciente"], item["data"]
                    ),
                    size="1",
                    variant="soft",
                    color_scheme="green",
                    cursor="pointer",
                ),
                spacing="2",
            )
        ),
    )


def admin_page() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.hstack(
                    rx.icon("shield-check", size=26, color="#f59e0b"),
                    rx.vstack(
                        rx.heading(
                            "Governança, Pesquisa & Auditoria — Nexus Clínico",
                            size="6",
                            color="white",
                        ),
                        rx.text(
                            "Acesso total para pesquisa científica (TCC/Artigos), auditoria LGPD e exportação de dados",
                            size="2",
                            color="#94a3b8",
                        ),
                        spacing="0",
                        align="start",
                    ),
                    spacing="3",
                    align="center",
                ),
                rx.spacer(),
                rx.hstack(
                    rx.button(
                        rx.icon("file-spreadsheet", size=15),
                        "Exportar CSV (TCC / Artigos)",
                        on_click=ClinicoState.exportar_csv_pesquisa,
                        color_scheme="green",
                        cursor="pointer",
                    ),
                    rx.button(
                        rx.icon("refresh-cw", size=15),
                        "Atualizar",
                        on_click=ClinicoState.carregar_dados_admin,
                        loading=ClinicoState.admin_carregando,
                        variant="soft",
                        color_scheme="amber",
                        cursor="pointer",
                    ),
                    rx.button(
                        rx.icon("arrow-left", size=15),
                        "Voltar à Clínica",
                        on_click=rx.redirect("/"),
                        variant="outline",
                        color_scheme="gray",
                        cursor="pointer",
                    ),
                    spacing="2",
                ),
                width="100%",
                align="center",
                padding="20px",
                border_radius="12px",
                bg=BG_CARD,
                border=f"1px solid {BORDER_SUBTLE}",
            ),
            rx.grid(
                kpi_admin(
                    "Profissionais Cadastrados",
                    ClinicoState.admin_total_profissionais,
                    "users",
                    "#06b6d4",
                ),
                kpi_admin(
                    "Pacientes na Base Total",
                    ClinicoState.admin_total_pacientes,
                    "heart-pulse",
                    "#14b8a6",
                ),
                kpi_admin(
                    "Dossiês Clínicos Emitidos",
                    ClinicoState.admin_total_laudos,
                    "file-check-2",
                    "#22c55e",
                ),
                columns="3",
                spacing="4",
                width="100%",
            ),
            rx.tabs.root(
                rx.tabs.list(
                    rx.tabs.trigger("Profissionais", value="profissionais"),
                    rx.tabs.trigger("Todos os Pacientes", value="pacientes"),
                    rx.tabs.trigger("Todos os Laudos Emitidos", value="laudos"),
                    rx.tabs.trigger("Auditoria LGPD (logs_acesso)", value="logs"),
                ),
                rx.tabs.content(
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("Profissional"),
                                    rx.table.column_header_cell("E-mail"),
                                    rx.table.column_header_cell("Cadastro"),
                                    rx.table.column_header_cell("Último Acesso"),
                                    rx.table.column_header_cell("Pacientes"),
                                    rx.table.column_header_cell("Laudos"),
                                )
                            ),
                            rx.table.body(
                                rx.foreach(
                                    ClinicoState.admin_profissionais,
                                    linha_profissional,
                                )
                            ),
                            width="100%",
                        ),
                        padding="16px",
                        border_radius="12px",
                        bg=BG_CARD,
                        border=f"1px solid {BORDER_SUBTLE}",
                        margin_top="12px",
                    ),
                    value="profissionais",
                ),
                rx.tabs.content(
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("Paciente"),
                                    rx.table.column_header_cell("Profissional Responsável"),
                                    rx.table.column_header_cell("Laudos Gerados"),
                                )
                            ),
                            rx.table.body(
                                rx.foreach(
                                    ClinicoState.admin_pacientes_todos,
                                    linha_paciente_admin,
                                )
                            ),
                            width="100%",
                        ),
                        padding="16px",
                        border_radius="12px",
                        bg=BG_CARD,
                        border=f"1px solid {BORDER_SUBTLE}",
                        margin_top="12px",
                    ),
                    value="pacientes",
                ),
                rx.tabs.content(
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("Data"),
                                    rx.table.column_header_cell("Profissional"),
                                    rx.table.column_header_cell("Paciente"),
                                    rx.table.column_header_cell("Módulo"),
                                    rx.table.column_header_cell("Ações"),
                                )
                            ),
                            rx.table.body(
                                rx.foreach(
                                    ClinicoState.admin_laudos,
                                    linha_laudo_admin,
                                )
                            ),
                            width="100%",
                        ),
                        padding="16px",
                        border_radius="12px",
                        bg=BG_CARD,
                        border=f"1px solid {BORDER_SUBTLE}",
                        margin_top="12px",
                    ),
                    value="laudos",
                ),
                rx.tabs.content(
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("Data / Hora (UTC)"),
                                    rx.table.column_header_cell("Usuário"),
                                    rx.table.column_header_cell("Evento"),
                                    rx.table.column_header_cell("Detalhes"),
                                )
                            ),
                            rx.table.body(
                                rx.foreach(
                                    ClinicoState.admin_logs,
                                    linha_log_acesso,
                                )
                            ),
                            width="100%",
                        ),
                        padding="16px",
                        border_radius="12px",
                        bg=BG_CARD,
                        border=f"1px solid {BORDER_SUBTLE}",
                        margin_top="12px",
                    ),
                    value="logs",
                ),
                default_value="profissionais",
                width="100%",
            ),
            rx.dialog.root(
                rx.dialog.content(
                    rx.dialog.title(ClinicoState.admin_laudo_titulo),
                    rx.box(
                        rx.markdown(ClinicoState.admin_laudo_selecionado),
                        max_height="65vh",
                        overflow_y="auto",
                        padding="16px",
                        border_radius="8px",
                        bg=BG_INPUT,
                    ),
                    rx.flex(
                        rx.dialog.close(
                            rx.button(
                                "Fechar",
                                on_click=ClinicoState.fechar_modal_laudo_admin,
                                color_scheme="gray",
                                cursor="pointer",
                            )
                        ),
                        justify="end",
                        margin_top="16px",
                    ),
                    max_width="800px",
                ),
                open=ClinicoState.admin_laudo_selecionado != "",
            ),
            spacing="4",
            width="100%",
            max_width="1250px",
            margin="0 auto",
        ),
        min_height="100vh",
        padding="24px",
        bg=BG_DARK,
    )


app = rx.App(
    theme=rx.theme(
        appearance="dark",
        has_background=True,
        accent_color="cyan",
    )
)
app.add_page(index, route="/", title="Nexus Clínico | Inteligência Médica")
app.add_page(
    admin_page,
    route="/admin",
    title="Admin & Pesquisa | Nexus Clínico",
    on_load=ClinicoState.carregar_dados_admin,
)