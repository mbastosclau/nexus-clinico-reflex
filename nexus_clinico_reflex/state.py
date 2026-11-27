import asyncio
import csv
import io
import os
import re
import time
from datetime import datetime, timezone
from typing import Any

import reflex as rx
from dotenv import load_dotenv
from supabase import Client, create_client

from .backend import analisador, conhecimento
from .backend.extrator import extrair_texto_pdf_bytes
from .backend.pdf_gerador import gerar_pdf_simples

load_dotenv()

SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "").strip()
SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "").strip().lower()
COTA_MENSAL_PADRAO: int = int(os.getenv("COTA_MENSAL_LAUDOS", "50"))

# ==============================================================================
# CACHE EM MEMÓRIA COM TTL PARA LITERATURA CLÍNICA / TABELA TACO
# ==============================================================================
_CACHE_LITERATURA: dict[str, Any] = {"texto": "", "expira_em": 0.0}
_TTL_LITERATURA_SEGUNDOS: int = 3600
_CARREGAR_BASE_ORIGINAL = conhecimento.carregar_base_conhecimento


def obter_literatura_com_cache() -> str:
    """Retorna a base de conhecimento em cache ou recarrega do disco se expirado."""
    agora = time.monotonic()
    if _CACHE_LITERATURA["texto"] and agora < _CACHE_LITERATURA["expira_em"]:
        return _CACHE_LITERATURA["texto"]

    texto_carregado = _CARREGAR_BASE_ORIGINAL()
    _CACHE_LITERATURA["texto"] = texto_carregado
    _CACHE_LITERATURA["expira_em"] = agora + _TTL_LITERATURA_SEGUNDOS
    return texto_carregado


conhecimento.carregar_base_conhecimento = obter_literatura_com_cache  # type: ignore[assignment]


# ==============================================================================
# EXTRAÇÃO DE DATA REAL DE COLETA E BIOMARCADORES (CUSTO ZERO)
# ==============================================================================
def _extrair_data_coleta_pdf(texto_pdf: str) -> str:
    """Identifica a data real de coleta/realização dentro do PDF laboratorial (ISO UTC)."""
    padroes_data = [
        r"(?:data\s*(?:da\s*)?coleta|coletado\s*em|data\s*(?:do\s*)?exame|cadastro|atendimento|emissão|emissao)\D{0,25}(\d{2})[/.-](\d{2})[/.-](20\d{2})",
        r"\b(\d{2})[/.-](\d{2})[/.-](20\d{2})\b",
    ]
    for padrao in padroes_data:
        for match in re.finditer(padrao, texto_pdf.lower()):
            dia, mes, ano = match.group(1), match.group(2), match.group(3)
            try:
                dt = datetime(int(ano), int(mes), int(dia), 12, 0, tzinfo=timezone.utc)
                if 2015 <= dt.year <= datetime.now().year + 1:
                    return dt.isoformat()
            except ValueError:
                continue
    return datetime.now(timezone.utc).isoformat()


_PADROES_BIOMARCADORES: dict[str, tuple[str, str]] = {
    "glicemia": (
        r"(?:glicemia(?:\s+de\s+jejum)?|glicose)\D{0,25}(\d+(?:[.,]\d+)?)",
        "mg/dL",
    ),
    "hba1c": (
        r"(?:hemoglobina\s+glicada|hba1c)\D{0,25}(\d+(?:[.,]\d+)?)",
        "%",
    ),
    "insulina": (
        r"(?:insulina(?:\s+basal)?)\D{0,25}(\d+(?:[.,]\d+)?)",
        "µUI/mL",
    ),
    "ldl": (
        r"(?:colesterol\s+ldl|ldl\s*-?\s*c(?:olesterol)?)\D{0,25}(\d+(?:[.,]\d+)?)",
        "mg/dL",
    ),
    "hdl": (
        r"(?:colesterol\s+hdl|hdl\s*-?\s*c(?:olesterol)?)\D{0,25}(\d+(?:[.,]\d+)?)",
        "mg/dL",
    ),
    "triglicerideos": (
        r"(?:triglicer[ií]deos|triglic[eé]rides)\D{0,25}(\d+(?:[.,]\d+)?)",
        "mg/dL",
    ),
    "ferritina": (
        r"(?:ferritina)\D{0,25}(\d+(?:[.,]\d+)?)",
        "ng/mL",
    ),
    "vitamina_d": (
        r"(?:vitamina\s*d|25\s*-?\s*oh\s*-?\s*vitamina\s*d)\D{0,25}(\d+(?:[.,]\d+)?)",
        "ng/mL",
    ),
    "pcr": (
        r"(?:pcr\s*(?:ultra\s*sens[ií]vel)?|prote[ií]na\s+c\s+reativa)\D{0,25}(\d+(?:[.,]\d+)?)",
        "mg/L",
    ),
    "gordura_corporal": (
        r"(?:percentual\s+de\s+gordura|gordura\s+corporal|pgc)\D{0,25}(\d+(?:[.,]\d+)?)",
        "%",
    ),
    "massa_muscular": (
        r"(?:massa\s+muscular\s+esquel[eé]tica|mme)\D{0,25}(\d+(?:[.,]\d+)?)",
        "kg",
    ),
}

_ROTULOS_BIOMARCADORES: dict[str, str] = {
    "peso": "Peso Corporal",
    "gordura_corporal": "Gordura Corporal (%)",
    "massa_muscular": "Massa Muscular (kg)",
    "glicemia": "Glicemia de Jejum",
    "hba1c": "Hemoglobina Glicada (HbA1c)",
    "insulina": "Insulina Basal",
    "ldl": "Colesterol LDL",
    "hdl": "Colesterol HDL",
    "triglicerideos": "Triglicerídeos",
    "ferritina": "Ferritina",
    "vitamina_d": "Vitamina D (25-OH)",
    "pcr": "PCR Ultra-Sensível",
}


def _extrair_marcadores_texto(texto: str, biometria: dict[str, Any] | None = None) -> dict[str, float]:
    """Extrai valores numéricos de biometria e laudos para séries temporais e estatística."""
    valores: dict[str, float] = {}
    if isinstance(biometria, dict):
        peso_raw = str(biometria.get("peso", "")).replace(",", ".").strip()
        try:
            peso_val = float(peso_raw)
            if 20.0 <= peso_val <= 350.0:
                valores["peso"] = round(peso_val, 2)
        except ValueError:
            pass

    if not texto:
        return valores

    texto_limpo = texto.lower()
    for chave, (padrao, _) in _PADROES_BIOMARCADORES.items():
        match = re.search(padrao, texto_limpo)
        if match:
            num_str = match.group(1).replace(",", ".")
            try:
                val = float(num_str)
                if 0.0 < val < 5000.0:
                    valores[chave] = round(val, 2)
            except ValueError:
                continue
    return valores


class ClinicoState(rx.State):
    # --- Autenticação & Sessão Isolada ---
    esta_autenticado: bool = False
    usuario_id: str = ""
    email_usuario: str = ""
    nome_profissional: str = ""
    email_login: str = ""
    senha_login: str = ""
    nome_registro: str = ""

    # Variáveis privadas (_) nunca trafegam pelo WebSocket para o frontend
    _access_token: str = ""
    _refresh_token: str = ""
    _texto_exames_acumulado: str = ""
    _exames_individuais: list[dict[str, str]] = []

    # --- Gestão de Pacientes e Biometria ---
    lista_pacientes: list[str] = []
    paciente_ativo: str = ""
    modo_paciente: str = "Selecionar Existente"
    novo_nome_paciente: str = ""

    idade_paciente: str = "45"
    sexo_paciente: str = "Masculino"
    peso_paciente: str = "85.0"
    objetivo_paciente: str = "Emagrecimento (Foco Clínico / Síndrome Metabólica)"
    atividade_fisica: str = "Moderado (Musculação 3-4x)"
    contexto_clinico: str = ""
    modulo_analise: str = "Performance, Emagrecimento e Endocrinologia"

    # --- Histórico, Evolução & Análise Clínica ---
    historico_consultas: list[dict[str, str]] = []
    dados_grafico_evolucao: list[dict[str, Any]] = []
    tabela_comparativa_evolucao: list[dict[str, str]] = []
    em_processamento: bool = False
    laudo_texto: str = ""

    arquivos_processados: list[str] = []
    arquivos_sangue: list[str] = []
    arquivos_bio: list[str] = []

    # --- Controle de Cota Mensal (Sidebar) ---
    laudos_mes_atual: int = 0
    cota_mensal_limite: int = COTA_MENSAL_PADRAO

    # --- Painel Administrativo & Pesquisa TCC (/admin) ---
    admin_carregando: bool = False
    admin_total_profissionais: int = 0
    admin_total_pacientes: int = 0
    admin_total_laudos: int = 0
    admin_profissionais: list[dict[str, str]] = []
    admin_pacientes_todos: list[dict[str, str]] = []
    admin_logs: list[dict[str, str]] = []
    admin_laudos: list[dict[str, str]] = []
    admin_laudo_selecionado: str = ""
    admin_laudo_titulo: str = ""

    # ==========================================================================
    # COMPUTED VARS (TRANSFORMAÇÕES LEVES EM MEMÓRIA)
    # ==========================================================================
    @rx.var
    def is_admin(self) -> bool:
        return bool(
            self.esta_autenticado
            and ADMIN_EMAIL
            and self.email_usuario.strip().lower() == ADMIN_EMAIL
        )

    @rx.var
    def percentual_cota(self) -> int:
        if self.cota_mensal_limite <= 0:
            return 0
        pct = int((self.laudos_mes_atual / self.cota_mensal_limite) * 100)
        return min(pct, 100)

    @rx.var
    def cor_barra_cota(self) -> str:
        if self.percentual_cota >= 90:
            return "red"
        if self.percentual_cota >= 70:
            return "amber"
        return "cyan"

    # ==========================================================================
    # CLIENTES SUPABASE ISOLADOS POR REQUISIÇÃO (100% RLS)
    # ==========================================================================
    def _get_anon_client(self) -> Client:
        if not SUPABASE_URL or not SUPABASE_KEY:
            raise RuntimeError("Credenciais do Supabase ausentes no ambiente.")
        return create_client(SUPABASE_URL, SUPABASE_KEY)

    def _get_db_client(self) -> Client:
        if not SUPABASE_URL or not SUPABASE_KEY:
            raise RuntimeError("Credenciais do Supabase ausentes no ambiente.")
        if not self._access_token:
            raise PermissionError("Sessão expirada ou não autenticada.")

        client = create_client(SUPABASE_URL, SUPABASE_KEY)
        client.postgrest.auth(self._access_token)
        return client

    def _get_admin_client(self) -> Client:
        if not self.is_admin:
            raise PermissionError("Acesso restrito ao administrador do sistema.")
        if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
            raise RuntimeError("Chave administrativa do servidor não configurada.")

        return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

    async def _registrar_log_acesso(self, acao: str, detalhes: str = "") -> None:
        if not self.usuario_id or not self._access_token:
            return
        try:
            db = self._get_db_client()
            payload = {
                "user_id": self.usuario_id,
                "email": self.email_usuario,
                "acao": acao,
                "detalhes": detalhes[:200],
            }
            await asyncio.to_thread(
                lambda: db.table("logs_acesso").insert(payload).execute()
            )
        except Exception:
            pass

    # ==========================================================================
    # SETTERS EXPLÍCITOS
    # ==========================================================================
    def set_email_login(self, email: str):
        self.email_login = email

    def set_senha_login(self, senha: str):
        self.senha_login = senha

    def set_nome_registro(self, nome: str):
        self.nome_registro = nome

    def set_modo_paciente(self, modo: str | list[str]):
        self.modo_paciente = modo[0] if isinstance(modo, list) else modo

    def set_novo_nome_paciente(self, nome: str):
        self.novo_nome_paciente = nome

    def set_idade_paciente(self, idade: str):
        self.idade_paciente = idade

    def set_sexo_paciente(self, sexo: str):
        self.sexo_paciente = sexo

    def set_peso_paciente(self, peso: str):
        self.peso_paciente = peso

    def set_objetivo_paciente(self, obj: str):
        self.objetivo_paciente = obj

    def set_atividade_fisica(self, ativ: str):
        self.atividade_fisica = ativ

    def set_contexto_clinico(self, contexto: str):
        self.contexto_clinico = contexto

    def set_modulo_analise(self, modulo: str):
        self.modulo_analise = modulo

    def fechar_modal_laudo_admin(self):
        self.admin_laudo_selecionado = ""
        self.admin_laudo_titulo = ""

    def abrir_laudo_admin(self, titulo: str, conteudo: str):
        self.admin_laudo_titulo = titulo
        self.admin_laudo_selecionado = conteudo

    # ==========================================================================
    # AUTENTICAÇÃO E GESTÃO DE SESSÃO
    # ==========================================================================
    async def fazer_login(self):
        if not self.email_login or not self.senha_login:
            yield rx.toast.warning("Preencha seu e-mail profissional e senha.")
            return

        self.em_processamento = True
        yield

        try:
            anon = self._get_anon_client()
            res = await asyncio.to_thread(
                lambda: anon.auth.sign_in_with_password(
                    {
                        "email": self.email_login.strip(),
                        "password": self.senha_login,
                    }
                )
            )

            if not res or not res.user or not res.session:
                yield rx.toast.error("Não foi possível iniciar a sessão. Verifique suas credenciais.")
                return

            self.usuario_id = str(res.user.id)
            self.email_usuario = res.user.email or self.email_login.strip()
            meta = res.user.user_metadata or {}
            self.nome_profissional = str(meta.get("nome", self.email_usuario.split("@")[0]))
            self._access_token = res.session.access_token
            self._refresh_token = res.session.refresh_token or ""
            self.esta_autenticado = True
            self.senha_login = ""

            await self._registrar_log_acesso("LOGIN", "Acesso realizado à plataforma clínica")
            await self._carregar_pacientes_interno()
            await self._atualizar_cota_mensal()
            yield rx.toast.success("Sessão autenticada com sucesso.")

        except Exception:
            yield rx.toast.error("Falha na autenticação. Verifique e-mail e senha.")
        finally:
            self.em_processamento = False
            yield

    async def registrar_profissional(self):
        if not self.nome_registro.strip():
            yield rx.toast.warning("Informe seu nome completo para o registro profissional.")
            return
        if not self.email_login or len(self.senha_login) < 6:
            yield rx.toast.warning("Informe um e-mail válido e senha com no mínimo 6 caracteres.")
            return

        self.em_processamento = True
        yield

        try:
            anon = self._get_anon_client()
            await asyncio.to_thread(
                lambda: anon.auth.sign_up(
                    {
                        "email": self.email_login.strip(),
                        "password": self.senha_login,
                        "options": {"data": {"nome": self.nome_registro.strip()}},
                    }
                )
            )
            self.senha_login = ""
            yield rx.toast.success("Cadastro realizado! Faça login com suas credenciais.")
        except Exception:
            yield rx.toast.error("Não foi possível concluir o cadastro. Verifique se o e-mail já está em uso.")
        finally:
            self.em_processamento = False
            yield

    async def logout(self):
        await self._registrar_log_acesso("LOGOUT", "Encerramento de sessão")
        self.esta_autenticado = False
        self.usuario_id = ""
        self.email_usuario = ""
        self.nome_profissional = ""
        self._access_token = ""
        self._refresh_token = ""
        self.paciente_ativo = ""
        self.lista_pacientes = []
        self.historico_consultas = []
        self.dados_grafico_evolucao = []
        self.tabela_comparativa_evolucao = []
        self.laudo_texto = ""
        self._exames_individuais = []
        self._texto_exames_acumulado = ""
        self.laudos_mes_atual = 0
        self.admin_profissionais = []
        self.admin_pacientes_todos = []
        self.admin_logs = []
        self.admin_laudos = []
        self.admin_laudo_selecionado = ""
        return [
            rx.clear_selected_files("up_sangue"),
            rx.clear_selected_files("up_bio"),
            rx.redirect("/"),
        ]

    # ==========================================================================
    # CONSTRUÇÃO DE SÉRIES EVOLUTIVAS E CRUZAMENTO DE MELHORA
    # ==========================================================================
    def _recalcular_evolucao_paciente(self, registros_desc: list[dict[str, Any]]) -> None:
        """Processa os prontuários do paciente para alimentar gráficos e tabela Delta."""
        if not registros_desc:
            self.dados_grafico_evolucao = []
            self.tabela_comparativa_evolucao = []
            return

        registros_asc = list(reversed(registros_desc))
        serie_grafico: list[dict[str, Any]] = []
        historico_por_marcador: dict[str, list[tuple[str, float]]] = {}

        for reg in registros_asc:
            data_curta = str(reg.get("data_atendimento", ""))[:10]
            biometria = reg.get("biometria") or {}
            texto = str(reg.get("laudo_texto", ""))

            marcadores = _extrair_marcadores_texto(texto, biometria)
            if not marcadores:
                continue

            ponto: dict[str, Any] = {"data": data_curta}
            for k, val in marcadores.items():
                ponto[k] = val
                historico_por_marcador.setdefault(k, []).append((data_curta, val))
            serie_grafico.append(ponto)

        self.dados_grafico_evolucao = serie_grafico

        comparativo: list[dict[str, str]] = []
        for chave, pontos in historico_por_marcador.items():
            if len(pontos) < 1:
                continue
            data_ini, val_ini = pontos[0]
            data_fim, val_fim = pontos[-1]

            if len(pontos) == 1:
                delta_str = "Aguardando 2ª coleta"
                pct_str = "Linha de base"
            else:
                delta = round(val_fim - val_ini, 2)
                pct = round(((val_fim - val_ini) / val_ini) * 100, 1) if val_ini != 0 else 0.0
                sinal = "+" if delta > 0 else ""
                delta_str = f"{sinal}{delta}"
                pct_str = f"{sinal}{pct}%"

            unidade = _PADROES_BIOMARCADORES[chave][1] if chave in _PADROES_BIOMARCADORES else "kg"
            comparativo.append(
                {
                    "marcador": _ROTULOS_BIOMARCADORES.get(chave, chave),
                    "unidade": unidade,
                    "inicial": f"{val_ini} ({data_ini})",
                    "atual": f"{val_fim} ({data_fim})",
                    "delta": delta_str,
                    "variacao_pct": pct_str,
                }
            )

        self.tabela_comparativa_evolucao = comparativo

    # ==========================================================================
    # COTA MENSAL E CARREGAMENTO DE PACIENTES (RLS ATIVO)
    # ==========================================================================
    async def _atualizar_cota_mensal(self) -> None:
        if not self.usuario_id or not self._access_token:
            return
        try:
            db = self._get_db_client()
            inicio_mes = datetime.now(timezone.utc).replace(
                day=1, hour=0, minute=0, second=0, microsecond=0
            ).isoformat()

            res = await asyncio.to_thread(
                lambda: db.table("prontuarios")
                .select("id", count="exact")
                .eq("profissional_id", self.usuario_id)
                .neq("modulo", "Atualização de Perfil")
                .gte("data_atendimento", inicio_mes)
                .execute()
            )
            self.laudos_mes_atual = res.count if res.count is not None else len(res.data or [])
        except Exception:
            pass

    async def _carregar_pacientes_interno(self) -> None:
        if not self.usuario_id or not self._access_token:
            return
        try:
            db = self._get_db_client()
            res = await asyncio.to_thread(
                lambda: db.table("pacientes")
                .select("id, nome")
                .eq("user_id", self.usuario_id)
                .order("nome")
                .execute()
            )
            self.lista_pacientes = [str(p["nome"]) for p in (res.data or [])]
            if not self.paciente_ativo and self.lista_pacientes:
                await self._selecionar_paciente_interno(self.lista_pacientes[0])
        except Exception:
            pass

    async def _selecionar_paciente_interno(self, nome: str) -> None:
        self.paciente_ativo = nome
        self.modo_paciente = "Selecionar Existente"
        self.laudo_texto = ""
        self._texto_exames_acumulado = ""
        self._exames_individuais = []
        self.arquivos_processados = []
        self.arquivos_sangue = []
        self.arquivos_bio = []
        self.historico_consultas = []
        self.dados_grafico_evolucao = []
        self.tabela_comparativa_evolucao = []

        if not nome or not self._access_token:
            return

        db = self._get_db_client()
        pac_res = await asyncio.to_thread(
            lambda: db.table("pacientes")
            .select("id")
            .eq("nome", nome)
            .eq("user_id", self.usuario_id)
            .limit(1)
            .execute()
        )
        if not pac_res.data:
            return

        paciente_id = pac_res.data[0]["id"]
        pront_res = await asyncio.to_thread(
            lambda: db.table("prontuarios")
            .select("data_atendimento, modulo, laudo_texto, biometria")
            .eq("paciente_id", paciente_id)
            .order("data_atendimento", desc=True)
            .execute()
        )

        if pront_res.data:
            self._recalcular_evolucao_paciente(pront_res.data)
            self.historico_consultas = [
                {
                    "data": str(p.get("data_atendimento", ""))[:10],
                    "modulo": str(p.get("modulo", "Análise Clínica")),
                    "laudo": str(p.get("laudo_texto", "")),
                }
                for p in pront_res.data
            ]

            ultimo_pront = pront_res.data[0]
            biometria = ultimo_pront.get("biometria") or {}
            if isinstance(biometria, dict) and biometria:
                self.idade_paciente = str(biometria.get("idade", "45"))
                self.sexo_paciente = str(biometria.get("sexo", "Masculino"))
                self.peso_paciente = str(biometria.get("peso", "85.0"))
                self.objetivo_paciente = str(
                    biometria.get("objetivo", "Emagrecimento (Foco Clínico / Síndrome Metabólica)")
                )
                self.atividade_fisica = str(
                    biometria.get("atividade", "Moderado (Musculação 3-4x)")
                )
        else:
            self.idade_paciente = "45"
            self.sexo_paciente = "Masculino"
            self.peso_paciente = "85.0"

    async def set_paciente_ativo(self, nome: str):
        try:
            await self._selecionar_paciente_interno(nome)
            await self._registrar_log_acesso("VISUALIZAR_PRONTUARIO", "Abertura de prontuário clínico")
            return [
                rx.clear_selected_files("up_sangue"),
                rx.clear_selected_files("up_bio"),
            ]
        except Exception:
            return rx.toast.error("Não foi possível carregar os dados clínicos do paciente.")

    async def confirmar_novo_paciente(self):
        nome_limpo = self.novo_nome_paciente.strip()
        if not nome_limpo:
            return rx.toast.warning("Digite o nome completo do paciente.")

        try:
            db = self._get_db_client()
            res = await asyncio.to_thread(
                lambda: db.table("pacientes")
                .insert({"user_id": self.usuario_id, "nome": nome_limpo})
                .execute()
            )
            if not res.data:
                return rx.toast.error("Permissão negada pela política RLS ao cadastrar paciente.")

            await self._registrar_log_acesso("CRIAR_PACIENTE", "Novo cadastro de paciente criado")
            self.novo_nome_paciente = ""
            if nome_limpo not in self.lista_pacientes:
                self.lista_pacientes = sorted([*self.lista_pacientes, nome_limpo])

            await self._selecionar_paciente_interno(nome_limpo)
            return rx.toast.success("Paciente cadastrado com sucesso.")
        except Exception:
            return rx.toast.error("Erro ao salvar paciente. Verifique se já existe um cadastro com este nome.")

    async def excluir_paciente(self):
        if not self.paciente_ativo:
            return
        try:
            db = self._get_db_client()
            pac_res = await asyncio.to_thread(
                lambda: db.table("pacientes")
                .select("id")
                .eq("nome", self.paciente_ativo)
                .eq("user_id", self.usuario_id)
                .limit(1)
                .execute()
            )
            if pac_res.data:
                pac_id = pac_res.data[0]["id"]
                await asyncio.to_thread(
                    lambda: db.table("prontuarios").delete().eq("paciente_id", pac_id).execute()
                )
                await asyncio.to_thread(
                    lambda: db.table("pacientes").delete().eq("id", pac_id).execute()
                )

            await self._registrar_log_acesso("EXCLUIR_PACIENTE", "Exclusão definitiva de prontuário (LGPD)")
            self.paciente_ativo = ""
            self.historico_consultas = []
            self.dados_grafico_evolucao = []
            self.tabela_comparativa_evolucao = []
            self.laudo_texto = ""
            await self._carregar_pacientes_interno()
            await self._atualizar_cota_mensal()
            return rx.toast.success("Paciente e histórico clínico removidos permanentemente.")
        except Exception:
            return rx.toast.error("Não foi possível excluir o paciente.")

    async def salvar_perfil_biometrico(self):
        if not self.paciente_ativo:
            return rx.toast.warning("Selecione um paciente primeiro.")
        try:
            db = self._get_db_client()
            pac_res = await asyncio.to_thread(
                lambda: db.table("pacientes")
                .select("id")
                .eq("nome", self.paciente_ativo)
                .eq("user_id", self.usuario_id)
                .limit(1)
                .execute()
            )
            if not pac_res.data:
                return rx.toast.error("Paciente não encontrado no banco de dados.")

            pac_id = pac_res.data[0]["id"]
            payload = {
                "paciente_id": pac_id,
                "profissional_id": self.usuario_id,
                "data_atendimento": datetime.now(timezone.utc).isoformat(),
                "modulo": "Atualização de Perfil",
                "laudo_texto": "Perfil biométrico atualizado.",
                "biometria": {
                    "idade": self.idade_paciente,
                    "sexo": self.sexo_paciente,
                    "peso": self.peso_paciente,
                    "objetivo": self.objetivo_paciente,
                    "atividade": self.atividade_fisica,
                },
            }
            await asyncio.to_thread(
                lambda: db.table("prontuarios").insert(payload).execute()
            )
            await self._registrar_log_acesso("ATUALIZAR_BIOMETRIA", "Atualização de parâmetros biométricos")
            await self._selecionar_paciente_interno(self.paciente_ativo)
            return rx.toast.success("Perfil biométrico salvo e registrado na curva evolutiva.")
        except Exception:
            return rx.toast.error("Erro ao salvar perfil biométrico.")

    # ==========================================================================
    # UPLOAD E EXTRAÇÃO ASSÍNCRONA DE PDFS COM DATA DE COLETA
    # ==========================================================================
    def limpar_uploads(self):
        self.arquivos_processados = []
        self._texto_exames_acumulado = ""
        self._exames_individuais = []
        self.arquivos_sangue = []
        self.arquivos_bio = []
        return [
            rx.clear_selected_files("up_sangue"),
            rx.clear_selected_files("up_bio"),
        ]

    async def confirmar_sangue(self, files: list[rx.UploadFile]):
        if not files:
            return rx.toast.warning("Selecione ao menos um PDF laboratorial antes de confirmar.")
        novos = 0
        for file in files:
            if file.filename and file.filename not in self.arquivos_processados:
                upload_data = await file.read()
                texto_extraido = await asyncio.to_thread(extrair_texto_pdf_bytes, upload_data)
                if texto_extraido:
                    data_coleta_iso = _extrair_data_coleta_pdf(texto_extraido)
                    data_br = f"{data_coleta_iso[8:10]}/{data_coleta_iso[5:7]}/{data_coleta_iso[:4]}"
                    self._exames_individuais.append(
                        {
                            "arquivo": file.filename,
                            "data_iso": data_coleta_iso,
                            "data_br": data_br,
                            "texto": texto_extraido,
                        }
                    )
                    self._texto_exames_acumulado += (
                        f"\n=== EXAME DE SANGUE: {file.filename} | DATA DE COLETA: {data_br} ===\n"
                        f"{texto_extraido}\n"
                    )
                self.arquivos_processados.append(file.filename)
                self.arquivos_sangue.append(file.filename)
                novos += 1
        if novos:
            return rx.toast.success(f"{novos} exame(s) laboratorial(is) processado(s) com data identificada.")

    async def confirmar_bio(self, files: list[rx.UploadFile]):
        if not files:
            return rx.toast.warning("Selecione ao menos um PDF de bioimpedância antes de confirmar.")
        novos = 0
        for file in files:
            if file.filename and file.filename not in self.arquivos_processados:
                upload_data = await file.read()
                texto_extraido = await asyncio.to_thread(extrair_texto_pdf_bytes, upload_data)
                if texto_extraido:
                    data_coleta_iso = _extrair_data_coleta_pdf(texto_extraido)
                    data_br = f"{data_coleta_iso[8:10]}/{data_coleta_iso[5:7]}/{data_coleta_iso[:4]}"
                    self._texto_exames_acumulado += (
                        f"\n=== BIOIMPEDÂNCIA/COMPOSIÇÃO: {file.filename} | DATA: {data_br} ===\n"
                        f"{texto_extraido}\n"
                    )
                self.arquivos_processados.append(file.filename)
                self.arquivos_bio.append(file.filename)
                novos += 1
        if novos:
            return rx.toast.success(f"{novos} exame(s) de bioimpedância processado(s).")

    # ==========================================================================
    # PROCESSAMENTO CLÍNICO COM IA (ASYNC) E GERAÇÃO DE PDF
    # ==========================================================================
    async def processar_laudo(self):
        if not self.paciente_ativo:
            yield rx.toast.warning("Selecione ou cadastre um paciente primeiro.")
            return
        if not self._texto_exames_acumulado.strip():
            yield rx.toast.warning("Anexe e confirme pelo menos um exame antes de analisar.")
            return
        if self.laudos_mes_atual >= self.cota_mensal_limite and not self.is_admin:
            yield rx.toast.error("Cota mensal de dossiês atingida. Contate o suporte para ampliar seu plano.")
            return

        self.em_processamento = True
        yield

        try:
            db = self._get_db_client()
            pac_res = await asyncio.to_thread(
                lambda: db.table("pacientes")
                .select("id")
                .eq("nome", self.paciente_ativo)
                .eq("user_id", self.usuario_id)
                .limit(1)
                .execute()
            )
            if not pac_res.data:
                yield rx.toast.error("Paciente não localizado no banco. Cadastre-o novamente antes de analisar.")
                return

            paciente_id = pac_res.data[0]["id"]

            # Ordena os exames anexados cronologicamente pela data real da coleta
            exames_ordenados = sorted(
                self._exames_individuais,
                key=lambda x: x.get("data_iso", ""),
            )

            # Se anexou múltiplos exames na mesma sessão, registra os anteriores como linha de base
            if len(exames_ordenados) > 1:
                for ex_ant in exames_ordenados[:-1]:
                    data_ant_iso = ex_ant["data_iso"]
                    ja_existe = any(
                        h.get("data", "") == data_ant_iso[:10]
                        for h in self.historico_consultas
                    )
                    if not ja_existe:
                        payload_base = {
                            "paciente_id": paciente_id,
                            "profissional_id": self.usuario_id,
                            "data_atendimento": data_ant_iso,
                            "modulo": f"Coleta Laboratorial ({ex_ant['data_br']})",
                            "laudo_texto": ex_ant["texto"][:12000],
                            "biometria": {
                                "idade": self.idade_paciente,
                                "sexo": self.sexo_paciente,
                                "peso": self.peso_paciente,
                                "objetivo": self.objetivo_paciente,
                                "atividade": self.atividade_fisica,
                            },
                        }
                        await asyncio.to_thread(
                            lambda p=payload_base: db.table("prontuarios").insert(p).execute()
                        )

            laudo_anterior = ""
            data_anterior = ""
            for item in self.historico_consultas:
                if item.get("modulo") != "Atualização de Perfil" and item.get("laudo"):
                    laudo_anterior = item["laudo"]
                    data_anterior = item["data"]
                    break

            paciente_dados = {
                "nome": self.paciente_ativo,
                "idade": self.idade_paciente,
                "sexo": self.sexo_paciente,
                "peso": self.peso_paciente,
                "atividade": self.atividade_fisica,
                "objetivo": self.objetivo_paciente,
                "contexto": self.contexto_clinico,
                "laudo_anterior": laudo_anterior,
                "data_anterior": data_anterior,
            }

            literatura_base = obter_literatura_com_cache()
            resultado_ia = await analisador.processar_exames_clinicos(
                self._texto_exames_acumulado,
                paciente_dados,
                self.modulo_analise,
                literatura_base,
            )

            if resultado_ia.startswith("Erro"):
                yield rx.toast.error(resultado_ia, duration=12000)
                return

            self.laudo_texto = resultado_ia
            data_exame_mais_recente = (
                exames_ordenados[-1]["data_iso"]
                if exames_ordenados
                else datetime.now(timezone.utc).isoformat()
            )

            try:
                payload = {
                    "paciente_id": paciente_id,
                    "profissional_id": self.usuario_id,
                    "data_atendimento": data_exame_mais_recente,
                    "modulo": self.modulo_analise,
                    "laudo_texto": self.laudo_texto,
                    "biometria": {
                        "idade": self.idade_paciente,
                        "sexo": self.sexo_paciente,
                        "peso": self.peso_paciente,
                        "objetivo": self.objetivo_paciente,
                        "atividade": self.atividade_fisica,
                    },
                }
                await asyncio.to_thread(
                    lambda: db.table("prontuarios").insert(payload).execute()
                )
                await self._registrar_log_acesso("GERAR_LAUDO", f"Módulo: {self.modulo_analise}")
                await self._atualizar_cota_mensal()

                laudo_atual_backup = self.laudo_texto
                await self._selecionar_paciente_interno(self.paciente_ativo)
                self.laudo_texto = laudo_atual_backup
                yield rx.toast.success("Dossiê clínico e gráficos comparativos gerados!", duration=6000)
            except Exception as err_db:
                yield rx.toast.warning(
                    f"Dossiê gerado, mas falha ao salvar no banco: {str(err_db)[:100]}",
                    duration=12000,
                )

        except Exception as err:
            yield rx.toast.error(
                f"Falha no processamento: {type(err).__name__} - {str(err)[:180]}",
                duration=12000,
            )
        finally:
            self.em_processamento = False
            yield

    async def baixar_pdf(self):
        if not self.laudo_texto:
            return rx.toast.warning("Nenhum dossiê disponível para download.")
        await self._registrar_log_acesso("EXPORTAR_PDF", "Download de dossiê clínico atual")
        pdf_bytes = await asyncio.to_thread(
            gerar_pdf_simples, self.laudo_texto, self.paciente_ativo
        )
        nome_arq = f"Dossie_{self.paciente_ativo.replace(' ', '_')}.pdf"
        return rx.download(data=pdf_bytes, filename=nome_arq)

    async def baixar_laudo_historico(self, laudo_texto: str, data_str: str):
        if not laudo_texto:
            return rx.toast.warning("Laudo histórico vazio.")
        await self._registrar_log_acesso("EXPORTAR_PDF_HISTORICO", f"Download de dossiê ({data_str})")
        pdf_bytes = await asyncio.to_thread(
            gerar_pdf_simples, laudo_texto, self.paciente_ativo
        )
        nome_arq = f"Dossie_{self.paciente_ativo.replace(' ', '_')}_{data_str}.pdf"
        return rx.download(data=pdf_bytes, filename=nome_arq)

    # ==========================================================================
    # ROTA /ADMIN — GOVERNANÇA, PESQUISA CIENTÍFICA (TCC/ARTIGOS) E EXPORTAÇÃO CSV
    # ==========================================================================
    async def baixar_pdf_admin(self, laudo_texto: str, nome_paciente: str, data_str: str):
        if not self.is_admin or not laudo_texto:
            return rx.toast.warning("Laudo indisponível para exportação.")
        pdf_bytes = await asyncio.to_thread(
            gerar_pdf_simples, laudo_texto, nome_paciente
        )
        data_limpa = data_str[:10].replace(":", "-")
        nome_arq = f"Dossie_{nome_paciente.replace(' ', '_')}_{data_limpa}.pdf"
        return rx.download(data=pdf_bytes, filename=nome_arq)

    async def exportar_csv_pesquisa(self):
        if not self.is_admin:
            return rx.toast.error("Acesso restrito ao pesquisador administrador.")

        try:
            admin_db = self._get_admin_client()
            pacs_res = await asyncio.to_thread(
                lambda: admin_db.table("pacientes").select("id, user_id, nome").execute()
            )
            pronts_res = await asyncio.to_thread(
                lambda: admin_db.table("prontuarios")
                .select("id, profissional_id, paciente_id, data_atendimento, modulo, biometria, laudo_texto")
                .order("data_atendimento", desc=False)
                .execute()
            )

            pacs_map = {str(p["id"]): str(p.get("nome", "N/A")) for p in (pacs_res.data or [])}

            output = io.StringIO()
            writer = csv.writer(output, delimiter=";")
            colunas_biomarcadores = list(_ROTULOS_BIOMARCADORES.keys())
            header = [
                "paciente_id",
                "paciente_nome",
                "profissional_id",
                "data_atendimento",
                "modulo",
                "idade",
                "sexo",
                "objetivo",
                "atividade_fisica",
                *colunas_biomarcadores,
            ]
            writer.writerow(header)

            for pr in pronts_res.data or []:
                pac_id = str(pr.get("paciente_id", ""))
                bio = pr.get("biometria") or {}
                if not isinstance(bio, dict):
                    bio = {}
                texto = str(pr.get("laudo_texto", ""))
                marcadores = _extrair_marcadores_texto(texto, bio)

                linha = [
                    pac_id,
                    pacs_map.get(pac_id, "Paciente Removido"),
                    str(pr.get("profissional_id", "")),
                    str(pr.get("data_atendimento", ""))[:19],
                    str(pr.get("modulo", "")),
                    str(bio.get("idade", "")),
                    str(bio.get("sexo", "")),
                    str(bio.get("objetivo", "")),
                    str(bio.get("atividade", "")),
                ]
                for k in colunas_biomarcadores:
                    val = marcadores.get(k, "")
                    linha.append(str(val).replace(".", ",") if val != "" else "")
                writer.writerow(linha)

            csv_bytes = output.getvalue().encode("utf-8-sig")
            await self._registrar_log_acesso("EXPORTAR_CSV_TCC", "Exportação de dataset científico")
            data_hoje = datetime.now().strftime("%Y-%m-%d")
            return rx.download(data=csv_bytes, filename=f"NexusClinico_Dataset_Pesquisa_{data_hoje}.csv")
        except Exception as err:
            return rx.toast.error(f"Erro ao gerar CSV: {type(err).__name__} - {str(err)[:120]}")

    async def carregar_dados_admin(self):
        if not self.esta_autenticado or not self.is_admin:
            yield rx.toast.error("Acesso não autorizado ao painel administrativo.")
            yield rx.redirect("/")
            return

        self.admin_carregando = True
        yield

        try:
            admin_db = self._get_admin_client()
            erros_parciais: list[str] = []

            lista_users = []
            try:
                users_resp = await asyncio.to_thread(lambda: admin_db.auth.admin.list_users())
                lista_users = (
                    users_resp
                    if isinstance(users_resp, list)
                    else getattr(users_resp, "users", []) or []
                )
            except Exception as e_users:
                erros_parciais.append(f"Auth: {e_users}")

            pacs_data = []
            try:
                pacs_res = await asyncio.to_thread(
                    lambda: admin_db.table("pacientes").select("id, user_id, nome").order("nome").execute()
                )
                pacs_data = pacs_res.data or []
            except Exception as e_pacs:
                erros_parciais.append(f"Pacientes: {e_pacs}")

            pronts_data = []
            try:
                pronts_res = await asyncio.to_thread(
                    lambda: admin_db.table("prontuarios")
                    .select("id, profissional_id, paciente_id, data_atendimento, modulo, laudo_texto")
                    .order("data_atendimento", desc=True)
                    .limit(500)
                    .execute()
                )
                pronts_data = pronts_res.data or []
            except Exception as e_pronts:
                erros_parciais.append(f"Prontuarios: {e_pronts}")

            logs_data = []
            try:
                logs_res = await asyncio.to_thread(
                    lambda: admin_db.table("logs_acesso")
                    .select("id, email, acao, detalhes, criado_em")
                    .order("criado_em", desc=True)
                    .limit(150)
                    .execute()
                )
                logs_data = logs_res.data or []
            except Exception as e_logs:
                erros_parciais.append(f"Logs: {e_logs}")

            mapa_pacientes = {str(p["id"]): str(p.get("nome", "N/A")) for p in pacs_data}
            mapa_emails: dict[str, str] = {}

            profissionais_formatados: list[dict[str, str]] = []
            for u in lista_users:
                uid = str(getattr(u, "id", ""))
                u_email = str(getattr(u, "email", ""))
                u_meta = getattr(u, "user_metadata", {}) or {}
                u_nome = str(u_meta.get("nome", u_email.split("@")[0]))
                u_criado = str(getattr(u, "created_at", ""))[:10]
                u_ultimo = str(getattr(u, "last_sign_in_at", "Nunca"))[:16].replace("T", " ")

                mapa_emails[uid] = u_email
                qtd_pacs = sum(1 for p in pacs_data if str(p.get("user_id")) == uid)
                qtd_laudos = sum(
                    1
                    for pr in pronts_data
                    if str(pr.get("profissional_id")) == uid
                    and pr.get("modulo") != "Atualização de Perfil"
                )

                profissionais_formatados.append(
                    {
                        "id": uid,
                        "nome": u_nome,
                        "email": u_email,
                        "criado_em": u_criado,
                        "ultimo_acesso": u_ultimo,
                        "total_pacientes": str(qtd_pacs),
                        "total_laudos": str(qtd_laudos),
                    }
                )

            pacientes_todos_formatados: list[dict[str, str]] = []
            for p in pacs_data:
                pid = str(p.get("id", ""))
                uid = str(p.get("user_id", ""))
                qtd_consultas = sum(
                    1
                    for pr in pronts_data
                    if str(pr.get("paciente_id")) == pid
                    and pr.get("modulo") != "Atualização de Perfil"
                )
                pacientes_todos_formatados.append(
                    {
                        "id": pid,
                        "nome": str(p.get("nome", "Sem Nome")),
                        "profissional": mapa_emails.get(uid, uid[:8] if uid else "Sem vínculo"),
                        "total_laudos": str(qtd_consultas),
                    }
                )

            laudos_formatados: list[dict[str, str]] = []
            for pr in pronts_data:
                if pr.get("modulo") == "Atualização de Perfil":
                    continue
                prof_id = str(pr.get("profissional_id", ""))
                pac_id = str(pr.get("paciente_id", ""))
                laudos_formatados.append(
                    {
                        "id": str(pr.get("id", "")),
                        "data": str(pr.get("data_atendimento", ""))[:16].replace("T", " "),
                        "profissional": mapa_emails.get(prof_id, prof_id[:8] if prof_id else "N/A"),
                        "paciente": mapa_pacientes.get(pac_id, "Paciente Removido"),
                        "modulo": str(pr.get("modulo", "Análise Clínica")),
                        "laudo": str(pr.get("laudo_texto", "")),
                    }
                )

            logs_formatados: list[dict[str, str]] = [
                {
                    "data": str(lg.get("criado_em", ""))[:19].replace("T", " "),
                    "email": str(lg.get("email", "")),
                    "acao": str(lg.get("acao", "")),
                    "detalhes": str(lg.get("detalhes", "")),
                }
                for lg in logs_data
            ]

            self.admin_profissionais = profissionais_formatados
            self.admin_pacientes_todos = pacientes_todos_formatados
            self.admin_laudos = laudos_formatados
            self.admin_logs = logs_formatados
            self.admin_total_profissionais = len(profissionais_formatados)
            self.admin_total_pacientes = len(pacs_data)
            self.admin_total_laudos = len(laudos_formatados)

            if erros_parciais:
                yield rx.toast.warning("Aviso parcial: " + " | ".join(erros_parciais)[:180])
            else:
                await self._registrar_log_acesso("ACESSO_ADMIN", "Consulta ao painel administrativo")

        except Exception as err:
            yield rx.toast.error(f"Erro crítico no admin: {type(err).__name__} - {str(err)[:140]}")
        finally:
            self.admin_carregando = False
            yield