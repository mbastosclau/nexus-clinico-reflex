import asyncio
import os
from typing import Any

from anthropic import Anthropic
from dotenv import load_dotenv

from . import conhecimento

load_dotenv()


def _obter_modelos_candidatos() -> list[str]:
    """Retorna lista ordenada de modelos Claude ativos para tentativa com fallback."""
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


def _montar_system_prompt(modulo_analise: str, literatura_base: str) -> str:
    """Constrói a diretriz clínica especializada com base no módulo selecionado."""
    base_conhecimento = (
        f"\n\n### BASE DE CONHECIMENTO E REFERÊNCIAS CLÍNICAS ###\n{literatura_base[:18000]}"
        if literatura_base.strip()
        else ""
    )

    return (
        "Você é um Especialista Sênior em Biomedicina Clínica, Patologia Clínica, "
        "Endocrinologia, Metabolismo e Fisiologia do Exercício.\n"
        f"Diretriz ativa da consulta: **{modulo_analise}**.\n\n"
        "Regras obrigatórias de elaboração do Dossiê Clínico:\n"
        "1. **Correlação Fisiopatológica Integrada:** Nunca analise biomarcadores isoladamente. "
        "Cruze perfil glicêmico, lipídico, inflamatório, hormonal, hematológico, hepático, renal "
        "e composição corporal (bioimpedância).\n"
        "2. **Avaliação Longitudinal (Retorno):** Caso seja fornecido um laudo anterior, compare "
        "objetivamente a evolução dos marcadores, apontando melhoras, estagnações ou pontos de atenção.\n"
        "3. **Interações Fármaco-Nutriente e Suplementação:** Avalie medicamentos, hormônios e "
        "suplementos relatados na anamnese quanto a sinergias, riscos hepáticos/renais e depleções nutricionais.\n"
        "4. **Estrutura Profissional em Markdown:** Organize o dossiê em seções claras:\n"
        "   - **1. Síntese Clínica & Achados Prioritários**\n"
        "   - **2. Análise Integrada por Sistemas (Hematologia, Metabolismo, Endócrino e Bioimpedância)**\n"
        "   - **3. Evolução Comparativa Longitudinal** (quando houver histórico anterior)\n"
        "   - **4. Estratégia Nutricional, Suplementação e Conduta Sugerida**\n"
        "   - **5. Exames Complementares Sugeridos para Acompanhamento**\n"
        "5. Seja técnico, preciso, objetivo e baseie-se em diretrizes clínicas atualizadas."
        f"{base_conhecimento}"
    )


def _montar_user_prompt(texto_exames: str, paciente_dados: dict[str, Any]) -> str:
    """Organiza os dados biométricos, anamnese, histórico anterior e exames extraídos."""
    nome = paciente_dados.get("nome", "Paciente")
    idade = paciente_dados.get("idade", "Não informada")
    sexo = paciente_dados.get("sexo", "Não informado")
    peso = paciente_dados.get("peso", "Não informado")
    atividade = paciente_dados.get("atividade", "Não informada")
    objetivo = paciente_dados.get("objetivo", "Não informado")
    contexto = str(paciente_dados.get("contexto", "")).strip() or "Sem observações adicionais."

    laudo_anterior = str(paciente_dados.get("laudo_anterior", "")).strip()
    data_anterior = str(paciente_dados.get("data_anterior", "")).strip()

    bloco_historico = ""
    if laudo_anterior:
        bloco_historico = (
            f"\n### HISTÓRICO CLÍNICO ANTERIOR ({data_anterior}) ###\n"
            f"{laudo_anterior[:6000]}\n"
        )

    return (
        f"### DADOS DO PACIENTE ###\n"
        f"- **Paciente:** {nome}\n"
        f"- **Idade:** {idade} anos | **Sexo Biológico:** {sexo} | **Peso Atual:** {peso} kg\n"
        f"- **Nível de Atividade Física:** {atividade}\n"
        f"- **Objetivo Clínico:** {objetivo}\n"
        f"- **Anamnese, Sintomas, Medicamentos e Suplementos:** {contexto}\n"
        f"{bloco_historico}\n"
        f"### RESULTADOS DOS EXAMES ATUAIS (EXTRAÍDOS DE PDF) ###\n"
        f"{texto_exames[:45000]}\n\n"
        "Elabore o Dossiê Clínico Completo seguindo rigorosamente a estrutura solicitada."
    )


def _chamar_anthropic_sincrono(system_prompt: str, user_prompt: str) -> str:
    """Executa chamada síncrona à API da Anthropic com fallback e continuação automática."""
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        return "Erro: Variável ANTHROPIC_API_KEY não configurada no ambiente."

    client = Anthropic(api_key=api_key, timeout=120.0)
    modelos = _obter_modelos_candidatos()
    ultimo_erro: Exception | None = None

    for modelo in modelos:
        try:
            mensagens: list[dict[str, str]] = [{"role": "user", "content": user_prompt}]
            texto_acumulado = ""

            for _ in range(3):  # Até 3 continuações caso atinja o limite de tokens
                resposta = client.messages.create(
                    model=modelo,
                    max_tokens=8192,
                    system=system_prompt,
                    messages=mensagens,
                )
                blocos_texto = [
                    bloco.text
                    for bloco in resposta.content
                    if getattr(bloco, "type", "") == "text" and getattr(bloco, "text", "")
                ]
                trecho = "\n".join(blocos_texto).strip()
                if trecho:
                    texto_acumulado = f"{texto_acumulado}\n{trecho}".strip() if texto_acumulado else trecho

                if getattr(resposta, "stop_reason", "") != "max_tokens":
                    break

                mensagens = [
                    {"role": "user", "content": user_prompt},
                    {"role": "assistant", "content": texto_acumulado},
                    {
                        "role": "user",
                        "content": (
                            "Continue o dossiê clínico exatamente de onde parou, sem repetir "
                            "nada do texto anterior, concluindo todas as seções restantes."
                        ),
                    },
                ]

            if texto_acumulado:
                return texto_acumulado
            return "Erro: A API retornou uma resposta vazia."
        except Exception as err:
            ultimo_erro = err
            msg_erro = str(err).lower()
            if "not_found_error" in msg_erro or "404" in msg_erro or "model:" in msg_erro:
                continue
            return f"Erro na comunicação com a API do Claude: {err}"

    return f"Erro na comunicação com a API do Claude: nenhum modelo disponível ({ultimo_erro})"


async def processar_exames_clinicos(
    texto_exames: str,
    paciente_dados: dict[str, Any],
    modulo_analise: str,
) -> str:
    """Ponto de entrada assíncrono chamado pelo ClinicoState para gerar o dossiê."""
    if not texto_exames or not texto_exames.strip():
        return "Erro: Nenhum conteúdo de exame foi fornecido para análise."

    literatura_base = conhecimento.carregar_base_conhecimento()
    system_prompt = _montar_system_prompt(modulo_analise, literatura_base)
    user_prompt = _montar_user_prompt(texto_exames, paciente_dados)

    return await asyncio.to_thread(_chamar_anthropic_sincrono, system_prompt, user_prompt)