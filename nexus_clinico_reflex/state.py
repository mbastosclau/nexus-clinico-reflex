import asyncio
import os
import re
from datetime import datetime, timezone
from typing import Any
import reflex as rx
from dotenv import load_dotenv
from supabase import Client, create_client

from .backend import analisador, pdf_gerador
from .backend.extrator import extrair_texto_pdf_bytes

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "").strip()


def _criar_cliente_supabase(usar_service_role: bool = False) -> Client:
    if not SUPABASE_URL:
        raise ValueError("SUPABASE_URL não configurada no ambiente.")
    chave = SUPABASE_SERVICE_KEY if (usar_service_role and SUPABASE_SERVICE_KEY) else SUPABASE_KEY
    if not chave:
        raise ValueError("SUPABASE_KEY não configurada no ambiente.")
    return create_client(SUPABASE_URL, chave)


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


def _extrair_marcadores_texto(texto: str) -> dict[str, float | None]:
    """Extrai valores numéricos dos principais biomarcadores laboratoriais e de bioimpedância."""
    texto_lower = texto.lower()

    def buscar_valor(padroes: list[str], minimo: float, maximo: float) -> float | None:
        for padrao in padroes:
            match = re.search(padrao, texto_lower)
            if match:
                bruto = match.group(1).replace(".", "").replace(",", ".")
                try:
                    val = float(bruto)
                    if minimo <= val <= maximo:
                        return round(val, 2)
                except ValueError:
                    continue
        return None

    return {
        "glicose": buscar_valor(
            [r"glicose(?:\s+em\s+jejum|\s+jejum)?\D{0,35}?(\d{2,3}(?:[.,]\d+)?)"], 40.0, 600.0
        ),
        "hba1c": buscar_valor(
            [r"(?:hemoglobina\s+glicada|hba1c)\D{0,35}?(\d{1,2}[.,]\d{1,2})"], 3.5, 18.0
        ),
        "ldl": buscar_valor(
            [r"ldl(?:-c|\s+colesterol)?\D{0,35}?(\d{2,3}(?:[.,]\d+)?)"], 20.0, 400.0
        ),
        "hdl": buscar_valor(
            [r"hdl(?:-c|\s+colesterol)?\D{0,35}?(\d{2,3}(?:[.,]\d+)?)"], 15.0, 150.0
        ),
        "triglicerideos": buscar_valor(
            [r"triglicer[ií]deos\D{0,35}?(\d{2,4}(?:[.,]\d+)?)"], 20.0, 1500.0
        ),
        "pcr": buscar_valor(
            [r"(?:pcr(?:-us)?|prote[ií]na\s+c\s+reativa)\D{0,35}?(\d{1,2}[.,]\d{1,2})"], 0.01, 50.0
        ),
        "vitamina_d": buscar_valor(
            [r"(?:vitamina\s*d|25-oh-vitamina\s*d|25\s*hidroxivitamina)\D{0,35}?(\d{1,3}(?:[.,]\d+)?)"],
            5.0,
            150.0,
        ),
        "ferritina": buscar_valor(
            [r"ferritina\D{0,35}?(\d{1,4}(?:[.,]\d+)?)"], 5.0, 2000.0
        ),
        "peso": buscar_valor(
            [r"peso(?:\s+atual)?\D{0,25}?(\d{2,3}(?:[.,]\d{1,2})?)\s*kg"], 30.0, 250.0
        ),
        "gordura": buscar_valor(
            [r"(?:percentual\s+de\s+gordura|gordura\s+corporal|pgc)\D{0,25}?(\d{1,2}[.,]\d{1,2})"],
            3.0,
            65.0,
        ),
        "massa_muscular": buscar_valor(
            [r"(?:massa\s+muscular\s+esquel[eé]tica|mme|massa\s+magra)\D{0,25}?(\d{2,3}[.,]\d{1,2})"],
            15.0,
            100.0,
        ),
    }


def _calcular_delta(atual: float | None, anterior: float | None) -> str:
    if atual is None or anterior is None:
        return "—"
    diff = round(atual - anterior, 2)
    if diff == 0:
        return "0.0 (Estável)"
    sinal = "+" if diff > 0 else ""
    pct = round((diff / anterior) * 100, 1) if anterior != 0 else 0.0
    return f"{sinal}{diff} ({sinal}{pct}%)"


class ClinicoState(rx.State):
    """Estado reativo global do Nexus Clínico."""

    # --- Autenticação e Perfil ---
    autenticado: bool = False
    usuario_id: str = ""
    usuario_email: str = ""
    usuario_nome: str = ""
    is_admin: bool = False
    _access_token: str = ""

    @rx.var
    def esta_autenticado(self) -> bool:
        return self.autenticado

    auth_modo: str = "login"
    email_input: str = ""
    senha_input: str = ""
    nome_profissional_input: str = ""
    carregando_auth: bool = False
    erro_auth: str = ""

    # --- Navegação ---
    aba_ativa: str = "analise"

    # --- Gestão de Pacientes ---
    pacientes: list[str] = []
    paciente_ativo: str = ""
    novo_paciente_nome: str = ""

    idade_paciente: int = 35
    sexo_paciente: str = "Feminino"
    peso_paciente: float = 70.0
    atividade_fisica: str = "Moderado (3-4x/semana)"
    objetivo_paciente: str = "Longevidade e Saúde Metabólica"
    contexto_clinico: str = ""

    # --- Uploads e Exames ---
    arquivos_sangue: list[str] = []
    arquivos_bio: list[str] = []
    arquivos_processados: list[str] = []
    _texto_exames_acumulado: str = ""
    _exames_individuais: list[dict[str, str]] = []

    # --- Análise IA e Laudo ---
    modulo_analise: str = "Clínica Geral & Longevidade"
    em_processamento: bool = False
    laudo_texto: str = ""

    # --- Histórico e Gráficos Longitudinais ---
    historico_consultas: list[dict[str, Any]] = []
    dados_evolucao_glicemica: list[dict[str, Any]] = []
    dados_evolucao_lipidica: list[dict[str, Any]] = []
    dados_evolucao_inflamatoria: list[dict[str, Any]] = []
    dados_evolucao_corporal: list[dict[str, Any]] = []
    comparativo_analitos: list[dict[str, str]] = []

    # --- Administração e Governança ---
    cota_mensal_limite: int = 50
    laudos_mes_atual: int = 0
    lista_usuarios_admin: list[dict[str, Any]] = []
    logs_auditoria: list[dict[str, Any]] = []

    # --- Setters explícitos ---
    def set_auth_modo(self, modo: str):
        self.auth_modo = modo
        self.erro_auth = ""

    def set_email_input(self, val: str):
        self.email_input = val

    def set_senha_input(self, val: str):
        self.senha_input = val

    def set_nome_profissional_input(self, val: str):
        self.nome_profissional_input = val

    def set_aba_ativa(self, aba: str):
        self.aba_ativa = aba

    def set_novo_paciente_nome(self, val: str):
        self.novo_paciente_nome = val

    def set_idade_paciente(self, val: str):
        try:
            self.idade_paciente = int(val) if val else 0
        except ValueError:
            pass

    def set_sexo_paciente(self, val: str):
        self.sexo_paciente = val

    def set_peso_paciente(self, val: str):
        try:
            self.peso_paciente = float(val.replace(",", ".")) if val else 0.0
        except ValueError:
            pass

    def set_atividade_fisica(self, val: str):
        self.atividade_fisica = val

    def set_objetivo_paciente(self, val: str):
        self.objetivo_paciente = val

    def set_contexto_clinico(self, val: str):
        self.contexto_clinico = val

    def set_modulo_analise(self, val: str):
        self.modulo_analise = val

    def set_laudo_texto(self, val: str):
        self.laudo_texto = val

    # --- Helpers Internos ---
    def _get_db_client(self) -> Client:
        client = _criar_cliente_supabase(usar_service_role=bool(SUPABASE_SERVICE_KEY))
        if not SUPABASE_SERVICE_KEY and self._access_token:
            client.postgrest.auth(self._access_token)
        return client

    async def _registrar_log_acesso(self, acao: str, detalhes: str = ""):
        if not self.usuario_id:
            return
        try:
            db = self._get_db_client()
            await asyncio.to_thread(
                lambda: db.table("logs_acesso")
                .insert(
                    {
                        "user_id": self.usuario_id,
                        "email": self.usuario_email,
                        "acao": acao,
                        "detalhes": detalhes,
                    }
                )
                .execute()
            )
        except Exception:
            pass

    # --- Fluxo de Autenticação ---
    async def realizar_login(self):
        email = self.email_input.strip().lower()
        senha = self.senha_input.strip()
        if not email or not senha:
            self.erro_auth = "Informe seu e-mail e senha."
            return

        self.carregando_auth = True
        self.erro_auth = ""
        yield

        try:
            auth_client = _criar_cliente_supabase(usar_service_role=False)
            res = await asyncio.to_thread(
                lambda: auth_client.auth.sign_in_with_password({"email": email, "password": senha})
            )
            if not res.user or not res.session:
                self.erro_auth = "Credenciais inválidas."
                return

            self.usuario_id = res.user.id
            self.usuario_email = res.user.email or email
            self._access_token = res.session.access_token
            meta = res.user.user_metadata or {}
            self.usuario_nome = meta.get("nome_completo") or email.split("@")[0].title()

            db = self._get_db_client()
            perfil_res = await asyncio.to_thread(
                lambda: db.table("perfis_usuarios").select("*").eq("id", self.usuario_id).execute()
            )
            if perfil_res.data:
                perfil = perfil_res.data[0]
                self.is_admin = bool(perfil.get("is_admin", False))
                self.cota_mensal_limite = int(perfil.get("cota_mensal", 50))
                if perfil.get("nome_completo"):
                    self.usuario_nome = perfil["nome_completo"]
            else:
                await asyncio.to_thread(
                    lambda: db.table("perfis_usuarios")
                    .insert(
                        {
                            "id": self.usuario_id,
                            "email": self.usuario_email,
                            "nome_completo": self.usuario_nome,
                            "is_admin": False,
                            "cota_mensal": 50,
                        }
                    )
                    .execute()
                )

            self.autenticado = True
            self.senha_input = ""
            await self._registrar_log_acesso("LOGIN", "Acesso ao sistema Nexus Clínico")
            await self.carregar_pacientes()
            await self._atualizar_cota_mensal()
            if self.is_admin:
                await self.carregar_dados_admin()
            yield rx.toast.success(f"Bem-vindo(a), {self.usuario_nome}!")
        except Exception as err:
            self.erro_auth = f"Falha ao autenticar: {err}"
        finally:
            self.carregando_auth = False
            yield

    async def realizar_cadastro(self):
        email = self.email_input.strip().lower()
        senha = self.senha_input.strip()
        nome = self.nome_profissional_input.strip()
        if not email or not senha or not nome:
            self.erro_auth = "Preencha nome, e-mail e senha para criar sua conta."
            return

        self.carregando_auth = True
        self.erro_auth = ""
        yield

        try:
            auth_client = _criar_cliente_supabase(usar_service_role=False)
            res = await asyncio.to_thread(
                lambda: auth_client.auth.sign_up(
                    {
                        "email": email,
                        "password": senha,
                        "options": {"data": {"nome_completo": nome}},
                    }
                )
            )
            if res.user:
                db = self._get_db_client()
                await asyncio.to_thread(
                    lambda: db.table("perfis_usuarios")
                    .upsert(
                        {
                            "id": res.user.id,
                            "email": email,
                            "nome_completo": nome,
                            "is_admin": False,
                            "cota_mensal": 50,
                        }
                    )
                    .execute()
                )
                self.auth_modo = "login"
                self.senha_input = ""
                yield rx.toast.success("Conta criada! Faça login com suas credenciais.")
        except Exception as err:
            self.erro_auth = f"Não foi possível concluir o cadastro: {err}"
        finally:
            self.carregando_auth = False
            yield

    def realizar_logout(self):
        self.autenticado = False
        self.usuario_id = ""
        self.usuario_email = ""
        self.usuario_nome = ""
        self.is_admin = False
        self._access_token = ""
        self.pacientes = []
        self.paciente_ativo = ""
        self.laudo_texto = ""
        self.historico_consultas = []
        self._exames_individuais = []
        self._texto_exames_acumulado = ""
        return rx.toast.info("Sessão encerrada com segurança.")

    async def _atualizar_cota_mensal(self):
        if not self.usuario_id:
            return
        try:
            db = self._get_db_client()
            inicio_mes = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0).isoformat()
            res = await asyncio.to_thread(
                lambda: db.table("prontuarios")
                .select("id", count="exact")
                .eq("profissional_id", self.usuario_id)
                .gte("data_atendimento", inicio_mes)
                .execute()
            )
            self.laudos_mes_atual = res.count or len(res.data or [])
        except Exception:
            pass

    # --- Gestão de Pacientes ---
    async def carregar_pacientes(self):
        if not self.usuario_id:
            return
        try:
            db = self._get_db_client()
            res = await asyncio.to_thread(
                lambda: db.table("pacientes")
                .select("nome")
                .eq("user_id", self.usuario_id)
                .order("nome")
                .execute()
            )
            nomes = [row["nome"] for row in (res.data or []) if row.get("nome")]
            self.pacientes = nomes
            if nomes and self.paciente_ativo not in nomes:
                await self._selecionar_paciente_interno(nomes[0])
        except Exception as err:
            yield rx.toast.error(f"Erro ao carregar pacientes: {err}")

    async def cadastrar_paciente(self):
        nome = self.novo_paciente_nome.strip().title()
        if not nome:
            yield rx.toast.warning("Digite o nome completo do paciente.")
            return
        if nome in self.pacientes:
            await self._selecionar_paciente_interno(nome)
            self.novo_paciente_nome = ""
            yield rx.toast.info(f"Paciente {nome} selecionado.")
            return

        try:
            db = self._get_db_client()
            await asyncio.to_thread(
                lambda: db.table("pacientes")
                .insert({"user_id": self.usuario_id, "nome": nome})
                .execute()
            )
            self.novo_paciente_nome = ""
            await self.carregar_pacientes()
            await self._selecionar_paciente_interno(nome)
            yield rx.toast.success(f"Paciente {nome} cadastrado com sucesso!")
        except Exception as err:
            yield rx.toast.error(f"Erro ao cadastrar paciente: {err}")

    async def selecionar_paciente(self, nome: str):
        await self._selecionar_paciente_interno(nome)

    async def _selecionar_paciente_interno(self, nome: str):
        self.paciente_ativo = nome
        self.laudo_texto = ""
        self.arquivos_sangue = []
        self.arquivos_bio = []
        self.arquivos_processados = []
        self._texto_exames_acumulado = ""
        self._exames_individuais = []

        if not nome or not self.usuario_id:
            return

        try:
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
                .select("*")
                .eq("paciente_id", paciente_id)
                .order("data_atendimento", desc=True)
                .execute()
            )
            registros = pront_res.data or []
            self._processar_historico_paciente(registros)
        except Exception:
            pass

    def _processar_historico_paciente(self, registros: list[dict[str, Any]]):
        historico_formatado: list[dict[str, Any]] = []
        serie_glicemica: list[dict[str, Any]] = []
        serie_lipidica: list[dict[str, Any]] = []
        serie_inflamatoria: list[dict[str, Any]] = []
        serie_corporal: list[dict[str, Any]] = []
        pontos_marcadores: list[tuple[str, dict[str, float | None]]] = []

        if registros:
            bio_recente = registros[0].get("biometria") or {}
            if isinstance(bio_recente, dict):
                self.idade_paciente = int(bio_recente.get("idade", self.idade_paciente) or self.idade_paciente)
                self.sexo_paciente = str(bio_recente.get("sexo", self.sexo_paciente) or self.sexo_paciente)
                self.peso_paciente = float(bio_recente.get("peso", self.peso_paciente) or self.peso_paciente)
                self.objetivo_paciente = str(
                    bio_recente.get("objetivo", self.objetivo_paciente) or self.objetivo_paciente
                )
                self.atividade_fisica = str(
                    bio_recente.get("atividade", self.atividade_fisica) or self.atividade_fisica
                )
            for reg in registros:
                if reg.get("modulo") != "Atualização de Perfil" and reg.get("laudo_texto"):
                    self.laudo_texto = reg["laudo_texto"]
                    break

        for reg in reversed(registros):
            data_iso = str(reg.get("data_atendimento", ""))[:10]
            data_br = f"{data_iso[8:10]}/{data_iso[5:7]}/{data_iso[:4]}" if len(data_iso) == 10 else data_iso
            laudo = str(reg.get("laudo_texto", ""))
            bio = reg.get("biometria") or {}

            marcadores = _extrair_marcadores_texto(laudo)
            if isinstance(bio, dict) and bio.get("peso"):
                try:
                    marcadores["peso"] = float(bio["peso"])
                except (ValueError, TypeError):
                    pass

            pontos_marcadores.append((data_br, marcadores))

            if marcadores["glicose"] is not None or marcadores["hba1c"] is not None:
                serie_glicemica.append(
                    {
                        "data": data_br,
                        "Glicose": marcadores["glicose"],
                        "HbA1c": marcadores["hba1c"],
                    }
                )
            if any(marcadores[k] is not None for k in ("ldl", "hdl", "triglicerideos")):
                serie_lipidica.append(
                    {
                        "data": data_br,
                        "LDL": marcadores["ldl"],
                        "HDL": marcadores["hdl"],
                        "Triglicerídeos": marcadores["triglicerideos"],
                    }
                )
            if any(marcadores[k] is not None for k in ("pcr", "vitamina_d", "ferritina")):
                serie_inflamatoria.append(
                    {
                        "data": data_br,
                        "PCR": marcadores["pcr"],
                        "Vitamina_D": marcadores["vitamina_d"],
                        "Ferritina": marcadores["ferritina"],
                    }
                )
            if any(marcadores[k] is not None for k in ("peso", "gordura", "massa_muscular")):
                serie_corporal.append(
                    {
                        "data": data_br,
                        "Peso": marcadores["peso"],
                        "Gordura": marcadores["gordura"],
                        "Massa_Muscular": marcadores["massa_muscular"],
                    }
                )

        for reg in registros:
            data_iso = str(reg.get("data_atendimento", ""))[:10]
            data_br = f"{data_iso[8:10]}/{data_iso[5:7]}/{data_iso[:4]}" if len(data_iso) == 10 else data_iso
            historico_formatado.append(
                {
                    "id": str(reg.get("id", "")),
                    "data": data_br,
                    "modulo": str(reg.get("modulo", "Análise Clínica")),
                    "resumo": str(reg.get("laudo_texto", ""))[:140].replace("\n", " ") + "...",
                    "laudo": str(reg.get("laudo_texto", "")),
                }
            )

        self.historico_consultas = historico_formatado
        self.dados_evolucao_glicemica = serie_glicemica
        self.dados_evolucao_lipidica = serie_lipidica
        self.dados_evolucao_inflamatoria = serie_inflamatoria
        self.dados_evolucao_corporal = serie_corporal

        if len(pontos_marcadores) >= 2:
            data_ant, m_ant = pontos_marcadores[-2]
            data_atu, m_atu = pontos_marcadores[-1]
            mapa_labels = [
                ("Glicose Jejum (mg/dL)", "glicose"),
                ("HbA1c (%)", "hba1c"),
                ("LDL-c (mg/dL)", "ldl"),
                ("HDL-c (mg/dL)", "hdl"),
                ("Triglicerídeos (mg/dL)", "triglicerideos"),
                ("PCR Ultrassensível (mg/L)", "pcr"),
                ("Vitamina D (ng/mL)", "vitamina_d"),
                ("Ferritina (ng/mL)", "ferritina"),
                ("Peso Corporal (kg)", "peso"),
                ("Gordura Corporal (%)", "gordura"),
                ("Massa Muscular (kg)", "massa_muscular"),
            ]
            tabela: list[dict[str, str]] = []
            for label, chave in mapa_labels:
                v_ant = m_ant.get(chave)
                v_atu = m_atu.get(chave)
                if v_ant is not None or v_atu is not None:
                    tabela.append(
                        {
                            "analito": label,
                            "anterior": f"{v_ant} ({data_ant})" if v_ant is not None else "—",
                            "atual": f"{v_atu} ({data_atu})" if v_atu is not None else "—",
                            "variacao": _calcular_delta(v_atu, v_ant),
                        }
                    )
            self.comparativo_analitos = tabela
        else:
            self.comparativo_analitos = []

    def carregar_laudo_historico(self, laudo: str):
        self.laudo_texto = laudo
        self.aba_ativa = "analise"
        return rx.toast.info("Laudo histórico carregado no editor.")

    async def salvar_perfil_paciente(self):
        if not self.paciente_ativo:
            yield rx.toast.warning("Selecione um paciente primeiro.")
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
            if not pac_res.data:
                return
            paciente_id = pac_res.data[0]["id"]
            payload = {
                "paciente_id": paciente_id,
                "profissional_id": self.usuario_id,
                "data_atendimento": datetime.now(timezone.utc).isoformat(),
                "modulo": "Atualização de Perfil",
                "laudo_texto": f"Registro de perfil biométrico: Peso {self.peso_paciente} kg | Objetivo: {self.objetivo_paciente}",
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
            await self._selecionar_paciente_interno(self.paciente_ativo)
            yield rx.toast.success("Dados biométricos salvos no prontuário!")
        except Exception as err:
            yield rx.toast.error(f"Erro ao salvar perfil: {err}")

    # --- Uploads de PDFs ---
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
                        f"\n=== BIOIMPEDÂNCIA: {file.filename} | DATA: {data_br} ===\n"
                        f"{texto_extraido}\n"
                    )
                self.arquivos_processados.append(file.filename)
                self.arquivos_bio.append(file.filename)
                novos += 1
        if novos:
            return rx.toast.success(f"{novos} exame(s) de bioimpedância processado(s).")

    # --- Processamento IA e Persistência ---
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
                        h.get("data", "") == f"{data_ant_iso[8:10]}/{data_ant_iso[5:7]}/{data_ant_iso[:4]}"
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

            resultado_ia = await analisador.processar_exames_clinicos(
                self._texto_exames_acumulado,
                paciente_dados,
                self.modulo_analise,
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

    def baixar_pdf_laudo(self):
        if not self.laudo_texto.strip():
            return rx.toast.warning("Nenhum dossiê disponível para exportação.")
        try:
            pdf_bytes = pdf_gerador.gerar_pdf_simples(
                self.laudo_texto,
                self.paciente_ativo or "Paciente",
            )
            nome_arquivo = f"Dossie_{(self.paciente_ativo or 'Paciente').replace(' ', '_')}.pdf"
            return rx.download(data=pdf_bytes, filename=nome_arquivo)
        except Exception as err:
            return rx.toast.error(f"Erro ao gerar PDF: {err}")

    # --- Administração ---
    async def carregar_dados_admin(self):
        if not self.is_admin:
            return
        try:
            db = self._get_db_client()
            users_res = await asyncio.to_thread(
                lambda: db.table("perfis_usuarios").select("*").order("created_at", desc=True).execute()
            )
            self.lista_usuarios_admin = users_res.data or []

            logs_res = await asyncio.to_thread(
                lambda: db.table("logs_acesso").select("*").order("created_at", desc=True).limit(50).execute()
            )
            self.logs_auditoria = logs_res.data or []
        except Exception:
            pass