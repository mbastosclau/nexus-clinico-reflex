import asyncio
import os
import re
from datetime import datetime
from typing import Any
from anthropic import Anthropic


def _obter_modelos_candidatos() -> list[str]:
    """Retorna lista ordenada de modelos Claude com fallback seguro e econômico."""
    modelo_env = os.getenv("ANTHROPIC_MODEL", "").strip()
    candidatos = [
        modelo_env,
        "claude-sonnet-4-20250514",
        "claude-3-7-sonnet-latest",
        "claude-3-5-sonnet-latest",
        "claude-3-5-haiku-latest",
    ]
    modelos_unicos: list[str] = []
    for m in candidatos:
        if m and m not in modelos_unicos:
            modelos_unicos.append(m)
    return modelos_unicos


def _compactar_texto_exame(texto_bruto: str) -> str:
    """Remove ruídos repetitivos de cabeçalho/rodapé de laboratórios para economizar tokens."""
    linhas_filtradas: list[str] = []
    vistas_recentes: set[str] = set()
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
        # Evita linhas administrativas duplicadas idênticas (mantém linhas numéricas de exames)
        if not any(ch.isdigit() for ch in limpa):
            if lower in vistas_recentes:
                continue
            vistas_recentes.add(lower)
        linhas_filtradas.append(limpa)

    return "\n".join(linhas_filtradas)


def _montar_system_prompt(modulo_analise: str, literatura_base: str) -> str:
    """Constrói a diretriz clínica especializada enxuta e completa."""
    base_conhecimento = (
        f"\n\n### REFERÊNCIAS CLÍNICAS ###\n{literatura_base[:4500]}"
        if literatura_base.strip()
        else ""
    )
    data_hoje = datetime.now().strftime("%d/%m/%Y")

    return (
        "Você é um Especialista Sênior em Biomedicina Clínica, Patologia Clínica, "
        "Endocrinologia, Metabolismo e Fisiologia do Exercício.\n"
        f"Diretriz ativa: **{modulo_analise}** | Data da análise: **{data_hoje}**.\n\n"
        "Regras obrigatórias (seja objetivo, denso e completo até o fim sem prolixidade):\n"
        "1. **Cronologia Real:** Identifique a **Data de Coleta** de CADA PDF anexado e compare com a data atual "
        f"({data_hoje}), informando o intervalo exato entre as coletas.\n"
        "2. **Comparação Evolutiva Obrigatória:** Se houver 2+ exames de datas distintas ou histórico anterior, "
        "inclua uma tabela Markdown comparando: Analito | Coleta Anterior | Coleta Recente | Variação | Status.\n"
        "3. **Correlação Fisiopatológica:** Cruze perfil glicêmico, lipídico, inflamatório, hormonal, "
        "hematológico, hepático, renal e bioimpedância com medicamentos e suplementos da anamnese.\n"
        "4. **Estrutura Obrigatória (conclua todas as 5 seções dentro do limite de espaço):**\n"
        "   - **1. SÍNTESE CLÍNICA, CRONOLOGIA & ACHADOS PRIORITÁRIOS**\n"
        "   - **2. ANÁLISE INTEGRADA POR SISTEMAS (Hematologia, Metabolismo, Endócrino, Hepático/Renal)**\n"
        "   - **3. EVOLUÇÃO COMPARATIVA LONGITUDINAL (Tabela por Data de Coleta)**\n"
        "   - **4. ESTRATÉGIA NUTRICIONAL, SUPLEMENTAÇÃO E CONDUTA SUGERIDA**\n"
        "   - **5. EXAMES COMPLEMENTARES SUGERIDOS & RESSALVA LEGAL**\n"
        "5. Não use emojis Unicode; utilize tags textuais ([ALTO], [MEDIO], [ATENCAO], [OK])."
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
        "Elabore o Dossiê Clínico Completo cobrindo rigorosamente as seções 1 a 5."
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
    modulo_analise: str = "Clínica Geral & Longevidade",
    literatura_base: str = "",
) -> str:
    """Ponto de entrada assíncrono chamado pelo ClinicoState."""
    if not texto_exames or not texto_exames.strip():
        return "Erro: Nenhum texto válido foi extraído dos exames enviados."

    system_prompt = _montar_system_prompt(modulo_analise, literatura_base)
    user_prompt = _montar_user_prompt(texto_exames, paciente_dados)

    return await asyncio.to_thread(_chamar_anthropic_sincrono, system_prompt, user_prompt)