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
    """Constrói diretriz clínica executiva focada apenas em desvios, riscos e conduta."""
    base_conhecimento = (
        f"\n\n### REFERÊNCIAS CLÍNICAS E TABELA TACO ###\n{literatura_base[:4000]}"
        if literatura_base.strip()
        else ""
    )
    data_hoje = datetime.now().strftime("%d/%m/%Y")

    return (
        "Você é um Especialista Sênior em Biomedicina Clínica, Patologia Clínica, "
        "Endocrinologia, Metabolismo e Fisiologia do Exercício.\n"
        f"Diretriz ativa: **{modulo_analise}** | Data da análise: **{data_hoje}**.\n\n"
        "REGRAS OBRIGATÓRIAS DE OBJETIVIDADE (DOSSIÊ EXECUTIVO DE 2 A 3 PÁGINAS):\n"
        "1. **NÃO liste exames normais ([OK]):** Omita completamente analitos dentro da normalidade e "
        "NÃO crie tabelas longas por sistemas (elas já ficam na aba Gráficos & Histórico Longitudinal). "
        "Cite um parâmetro normal apenas se for indispensável para explicar um diagnóstico alterado.\n"
        "2. **Foco total no que está FORA DO PADRÃO ou em TENDÊNCIA DE PIORA:** Destaque obrigatoriamente "
        "todos os exames alterados, limítrofes, em deterioração entre coletas ou incompatíveis com o protocolo "
        "e queixas do paciente.\n"
        "3. **Cronologia Real:** Identifique a Data de Coleta de cada PDF anexado e calcule com precisão os "
        f"dias decorridos entre as coletas e até hoje ({data_hoje}).\n"
        "4. **Estrutura Obrigatória em 4 Seções Enxutas (conclua todas até a Ressalva Legal):**\n"
        "   - **1. CRONOLOGIA & PONTOS DE ATENÇÃO PRIORITÁRIOS:** Tabela única contendo APENAS os analitos "
        "alterados, limítrofes ou com piora evolutiva (Colunas: Prioridade | Analito/Queixa | Coleta Anterior | "
        "Coleta Recente | Impacto Clínico).\n"
        "   - **2. CORRELAÇÃO FISIOPATOLÓGICA DOS DESVIOS ENCONTRADOS:** Explicação técnica direta conectando "
        "os exames alterados às queixas, medicamentos, hormônios, suplementos e rotina de treino do paciente.\n"
        "   - **3. CONDUTA SUGERIDA, ESTRATÉGIA NUTRICIONAL (TACO) E SUPLEMENTAÇÃO:** Ajustes práticos e "
        "individualizados para corrigir cada desvio apontado na Seção 1.\n"
        "   - **4. EXAMES COMPLEMENTARES SUGERIDOS & RESSALVA LEGAL:** Solicitações pontuais para elucidação "
        "diagnóstica e aviso legal padrão de apoio à decisão clínica.\n"
        "5. Não use emojis Unicode; utilize rótulos textuais ([ALTO], [MEDIO], [ATENCAO])."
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
            f"\n### REGISTRO ANTERIOR NO PRONTUÁRIO ({data_anterior}) ###\n"
            f"{laudo_anterior[:2500]}\n"
        )

    exames_compactados = _compactar_texto_exame(texto_exames)

    return (
        f"### PACIENTE (ANÁLISE EM {data_hoje}) ###\n"
        f"Nome: {nome} | Idade: {idade} anos | Sexo: {sexo} | Peso: {peso} kg\n"
        f"Atividade Física: {atividade} | Objetivo: {objetivo}\n"
        f"Anamnese/Protocolo: {contexto}\n"
        f"{bloco_historico}\n"
        f"### EXAMES ANEXADOS ###\n"
        f"{exames_compactados[:26000]}\n\n"
        "Gere o Dossiê Executivo focado exclusivamente nos desvios, riscos e condutas (Seções 1 a 4), "
        "sem listar resultados normais."
    )


def _chamar_anthropic_sincrono(system_prompt: str, user_prompt: str) -> str:
    """Executa chamada única síncrona à API da Anthropic com economia de tokens."""
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        return "Erro: Variável ANTHROPIC_API_KEY não configurada no ambiente."

    client = Anthropic(api_key=api_key, timeout=150.0)
    modelos = _obter_modelos_candidatos()
    ultimo_erro: Exception | None = None

    for modelo in modelos:
        try:
            resposta = client.messages.create(
                model=modelo,
                max_tokens=4500,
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
    """Ponto de entrada assíncrono chamado pelo ClinicoState."""
    if not texto_exames or not texto_exames.strip():
        return "Erro: Nenhum conteúdo de exame foi fornecido para análise."

    base = literatura_base if literatura_base.strip() else conhecimento.carregar_base_conhecimento()
    system_prompt = _montar_system_prompt(modulo_analise, base)
    user_prompt = _montar_user_prompt(texto_exames, paciente_dados)

    return await asyncio.to_thread(_chamar_anthropic_sincrono, system_prompt, user_prompt)