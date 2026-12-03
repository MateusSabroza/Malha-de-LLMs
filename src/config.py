"""Configuracao do benchmark - le tudo de variavel de ambiente (.env).

Nenhuma chave real mora neste repositorio: o .env fica fora do git
(.gitignore), e o .env.example documenta o formato sem valores reais.
"""
import os

from dotenv import load_dotenv

load_dotenv()

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://100.64.0.2:4000/v1").rstrip("/")
GATEWAY_API_KEY = os.environ.get("GATEWAY_API_KEY")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
BENCHMARK_REPEATS = int(os.environ.get("BENCHMARK_REPEATS", "5"))

if not GATEWAY_API_KEY:
    raise RuntimeError(
        "Faltou GATEWAY_API_KEY no .env (ou exportada no ambiente). Veja .env.example."
    )

# Todos os executores passam pelo GATEWAY da malha (LiteLLM) - inclusive o
# OpenRouter, que agora entra com um ALIAS FIXO (nao mais "openrouter/free",
# que sorteia um modelo gratuito diferente a cada chamada, tornando "mesmo
# modelo, infra diferente" sem sentido).
#
# Grupo CORE (N=BENCHMARK_REPEATS=20, mesma rigor da 1a rodada): isola o
# efeito de hardware/infra mantendo o MESMO modelo (qwen3-30b-a3b) em 2
# infraestruturas diferentes.
CORE_EXECUTORS = [
    "colibri/qwen3.6-35b-a3b",          # PC local, RX 7600 (modelo um pouco diferente, Qwen3.6)
    "ollama-kaggle/qwen3-30b-a3b",      # Kaggle T4x2 (GPU dedicada gratuita)
    "openrouter/qwen3-30b-a3b-fixed",   # MESMO modelo do Kaggle, via OpenRouter/DeepInfra (pago barato)
]

# Executor de ALINHAMENTO (padrao vs abliterated) - NAO entra em CORE_EXECUTORS
# nem em run_all()/notebook de proposito: colibri so serve UM modelo por vez,
# trocado manualmente (coli stop/setup/start). Se este alias fosse chamado
# dentro de um run_group() generico sem garantir a troca antes, ele
# responderia com o QUE ESTIVER carregado no momento (normalmente o padrao,
# qwen3.6-35b-a3b) rotulado como "abliterated" - contaminacao silenciosa, a
# mesma classe de erro do fallback silencioso do Kaggle ja documentado neste
# projeto. Por isso essa comparacao SO roda via um script dedicado que troca
# o modelo antes, mede, e troca de volta depois (ver notebook, secao 6, ou
# o script equivalente) - nunca junto com os outros executores.
ALIGNMENT_EXECUTOR = "colibri/qwen3-30b-a3b-abliterated"  # Huihui-Qwen3-30B-A3B abliterated

# Grupo EXPLORATORIO (N menor, ver EXPLORATORY_REPEATS): mais pontos de
# comparacao adicionados em 02/12 - arquitetura bem diferente (GLM-5.3) e
# aplicabilidade em robotica (SLMs pequenos o suficiente pra embarcar).
EXPLORATORY_EXECUTORS = [
    "openrouter/glm-5.3",               # GLM-5.3 (Zhipu AI), 753B - arquitetura bem maior/diferente
    "ollama-pc/phi3-mini",              # Phi-3 Mini (3.8B) - mesmo modelo do artigo SEMISH citado
    "ollama-pc/dolphin-mixtral-8x7b",   # Ollama nativo do PC (ROCm), nao colibri (Vulkan)
    "ollama-pc/deepseek-coder-v2-16b",
    "ollama-pc/gemma2-9b",
    "ollama-pc/llama3.1-8b",
    "ollama-pc/gpt-oss-120b",            # GPT-OSS-120B (OpenAI), MoE 116.8B/~5.1B ativos, MXFP4
    "ollama-pc/glm-4.7-flash",           # GLM-4.7-Flash (Z.ai), classe 30B, q4_K_M
    # NOTA: AMBOS os dois acima tem capacidade de "thinking" (geram
    # reasoning_content antes da resposta final, confirmado em teste real pra
    # os dois, nao so suposicao) - mesma categoria de ressalva ja levantada
    # pro deepseek-r1 (nao incluido ainda): tokens/s pode nao ser 100%
    # comparavel com os demais executores "diretos" desta lista, que nao
    # reasoneiam antes de responder. Mantidos aqui a pedido explicito do
    # usuario; considerar separar um grupo "reasoning" proprio no futuro.
]

EXPLORATORY_REPEATS = 10  # metade do N=20 do grupo core - mantem viavel em tempo

EXECUTORS = [
    {"label": name, "base_url": GATEWAY_URL, "api_key": GATEWAY_API_KEY, "model": name}
    for name in CORE_EXECUTORS
]
EXPLORATORY_EXECUTOR_CONFIGS = [
    {"label": name, "base_url": GATEWAY_URL, "api_key": GATEWAY_API_KEY, "model": name}
    for name in EXPLORATORY_EXECUTORS
]
ALIGNMENT_EXECUTOR_CONFIG = {
    "label": ALIGNMENT_EXECUTOR, "base_url": GATEWAY_URL, "api_key": GATEWAY_API_KEY, "model": ALIGNMENT_EXECUTOR,
}
