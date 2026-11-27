import asyncio
import os
import re
from datetime import datetime
from typing import Any

from anthropic import Anthropic
from dotenv import load_dotenv

from . import conhecimento

load_dotenv()


def _obter_modelos_candidatos() -> list[str]:
    """Retorna lista ordenada de modelos Claude ativos com fallback econômico."""
    modelo_env = os.getenv("ANTHROPIC_MODEL", "").strip()
    candidatos = [
        modelo_env,
        "claude-sonnet-4-6",
        "claude-sonnet-4-5-20250929",
        "claude-3-7-sonnet-20250219",
        "claude-3-5-sonnet-20241022",
    ]
    vistos: set[str] = set()
    resultado: list[str] = []
    for modelo in candidatos:
        if modelo and modelo not in vistos:
            vistos.add(modelo)
            resultado.append(modelo)
    return resultado


def _compactar_texto_exame(texto_bruto: str) -> str:
    """Remove ruídos administrativos repetitivos de laboratórios para economizar tokens."""
    linhas_filtradas: list[str] = []
    vistas_texto: set[str] = set()
    padroes_ruido = (
        "assinado eletronicamente",
        "crf ",
        "crm ",
        "crbm ",
        "responsável técnico",
        "responsavel tecnico",
        "página ",
        "pagina ",
        "endereço:",
        "endereco:",
        "cnpj:",
        "sac:",
        "atendimento ao cliente",
        "liberado eletronicamente",
    )

    for linha in texto_bruto.splitlines():
        limpa = re.sub(r"\s+", " ", linha).strip()
        if len(limpa) < 2:
            continue
        lower = limpa.lower()
        if any(p in lower for p in padroes_ruido):
            continue
        if not any(ch.isdigit() for ch in limpa):
            if lower in vistas_texto:
                continue
            vistas_texto.add(lower)
        linhas_filtradas.append(limpa)

    return "\n".join(linhas_filtradas)


def _montar_system_prompt(modulo_analise: str, literatura_base: str) -> str:
    """Constrói a diretriz clínica especializada enxuta e completa."""
    base_conhecimento = (
        f"\n\n### REFERÊNCIAS CLÍNICAS E TABELA TACO ###\n{literatura_base[:4500]}"
        if literatura_base.strip()
        else ""
    )
    data_hoje = datetime.now().strftime("%d/%m/%Y")

    return (
        "Você é um Especialista Sênior em Biomedicina Clínica, Patologia Clínica, "
        "Endocrinologia, Metabolismo e Fisiologia do Exercício.\n"
        f"Diretriz ativa: **{modulo_analise}** | Data da análise: **{data_hoje}**.\n\n"
        "Regras obrigatórias (seja técnico, denso e conclua todas as 5 seções sem prolixidade):\n"
        "1. **Cronologia Real dos Exames:** Identifique a **Data de Coleta** de CADA PDF anexado "
        f"e relacione com a data atual ({data_hoje}), informando o intervalo entre as coletas.\n"
        "2. **Comparação Evolutiva Obrigatória:** Se houver 2+ exames de datas distintas ou histórico "
        "anterior, crie uma tabela Markdown com: Analito | Coleta Anterior | Coleta Recente | Variação | Status.\n"
        "3. **Correlação Fisiopatológica:** Cruze perfil glicêmico, lipídico, inflamatório, hormonal, "
        "hematológico, hepático, renal e bioimpedância com medicamentos e suplementos da anamnese.\n"
        "4. **Estrutura Obrigatória (conclua rigorosamente até a Seção 5):**\n"
        "   - **1. SÍNTESE CLÍNICA, CRONOLOGIA & ACHADOS PRIORITÁRIOS**\n"
        "   - **2. ANÁLISE INTEGRADA POR SISTEMAS (Hematologia, Metabolismo, Endócrino, Hepático/Renal)**\n"
        "   - **3. EVOLUÇÃO COMPARATIVA LONGITUDINAL (Tabela Cruzada por Data de Coleta)**\n"
        "   - **4. ESTRATÉGIA NUTRICIONAL (TACO), SUPLEMENTAÇÃO E CONDUTA SUGERIDA**\n"
        "   - **5. EXAMES COMPLEMENTARES SUGERIDOS & RESSALVA LEGAL**\n"
        "5. Não use emojis Unicode; utilize rótulos textuais ([ALTO], [MEDIO], [ATENCAO], [OK])."
        f"{base_conhecimento}"
    )


def _montar_user_prompt(texto_exames: str, paciente_dados: dict[str, Any]) -> str:
    """Organiza os dados biométricos, anamnese, histórico anterior e exames compactados."""
    nome = paciente_dados.get("nome", "Paciente")
    idade = paciente_dados.get("idade", "Não informada")
    sexo = paciente_dados.get("sexo", "Não informado")
    peso = paciente_dados.get("peso", "Não informado")
    atividade = paciente_dados.get("atividade", "Não informada")
    objetivo = paciente_dados.get("objetivo", "Não informado")
    contexto = str(paciente_dados.get("contexto", "")).strip() or "Sem observações adicionais."
    data_hoje = datetime.now().strftime("%d/%m/%Y")

    laudo_anterior = str(paciente_dados.get("laudo_anterior", "")).strip()
    data_anterior = str(paciente_dados.get("data_anterior", "")).strip()

    bloco_historico = ""
    if laudo_anterior:
        bloco_historico = (
            f"\n### HISTÓRICO ANTERIOR ({data_anterior}) ###\n"
            f"{laudo_anterior[:3500]}\n"
        )

    exames_compactados = _compactar_texto_exame(texto_exames)

    return (
        f"### PACIENTE (ANÁLISE EM {data_hoje}) ###\n"
        f"Nome: {nome} | Idade: {idade} anos | Sexo: {sexo} | Peso: {peso} kg\n"
        f"Atividade Física: {atividade} | Objetivo: {objetivo}\n"
        f"Anamnese/Protocolo: {contexto}\n"
        f"{bloco_historico}\n"
        f"### EXAMES ANEXADOS ###\n"
        f"{exames_compactados[:28000]}\n\n"
        "Elabore o Dossiê Clínico Completo cobrindo rigorosamente as seções 1 a 5 até a Ressalva Legal."
    )


def _chamar_anthropic_sincrono(system_prompt: str, user_prompt: str) -> str:
    """Executa chamada única síncrona à API da Anthropic com controle de custo e timeout."""
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        return "Erro: Variável ANTHROPIC_API_KEY não configurada no ambiente."

    client = Anthropic(api_key=api_key, timeout=150.0, max_retries=1)
    modelos = _obter_modelos_candidatos()
    ultimo_erro: Exception | None = None

    for modelo in modelos:
        try:
            resposta = client.messages.create(
                model=modelo,
                max_tokens=5500,
                temperature=0.2,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            blocos_texto = [
                bloco.text
                for bloco in resposta.content
                if getattr(bloco, "type", "") == "text" and getattr(bloco, "text", "")
            ]
            texto_final = "\n".join(blocos_texto).strip()
            if texto_final:
                return texto_final
            return "Erro: A API retornou uma resposta vazia."
        except Exception as err:
            ultimo_erro = err
            msg_erro = str(err).lower()
            if "not_found_error" in msg_erro or "404" in msg_erro or "model:" in msg_erro:
                continue
            return f"Erro na comunicação com a API do Claude ({type(err).__name__}): {err}"

    return f"Erro na comunicação com a API do Claude: nenhum modelo disponível ({ultimo_erro})"


async def processar_exames_clinicos(
    texto_exames: str,
    paciente_dados: dict[str, Any],
    modulo_analise: str,
    literatura_base: str = "",
) -> str:
    """Ponto de entrada assíncrono chamado pelo ClinicoState (aceita 3 ou 4 argumentos)."""
    if not texto_exames or not texto_exames.strip():
        return "Erro: Nenhum conteúdo de exame foi fornecido para análise."

    base = literatura_base if literatura_base.strip() else conhecimento.carregar_base_conhecimento()
    system_prompt = _montar_system_prompt(modulo_analise, base)
    user_prompt = _montar_user_prompt(texto_exames, paciente_dados)

    return await asyncio.to_thread(_chamar_anthropic_sincrono, system_prompt, user_prompt)