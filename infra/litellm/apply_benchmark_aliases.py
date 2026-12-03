#!/usr/bin/env python3
"""
Adiciona 2 aliases novos pro benchmark do seminario (Clube de Robotica/ML),
mantendo TODOS os aliases existentes intactos (baseado no config.yaml atual,
lido em 2026-12-02):

  - openrouter/qwen3-30b-a3b-fixed: MESMO modelo que roda no Kaggle
    (ollama-kaggle/qwen3-30b-a3b), servido pela DeepInfra via OpenRouter.
    Serve pra comparar o mesmo modelo em infra diferente (Kaggle T4x2 vs
    OpenRouter), em vez do roteador aleatorio openrouter/free (que sorteia
    um modelo DIFERENTE a cada chamada - nao da pra comparar "mesmo modelo,
    infra diferente" com ele).
  - openrouter/glm-5.3: GLM-5.3 (Zhipu AI/Z.ai, 753B parametros) via
    OpenRouter - ponto de comparacao com uma arquitetura bem maior/diferente
    dos Qwen3-A3B que ja estao na malha.

Nenhum segredo novo: os dois reutilizam a MESMA OPENROUTER_API_KEY que ja
esta configurada no ambiente do container (usada por openrouter/free).

Custo real (nao e mais gratis desde jul/2026 pro Qwen3-30B-A3B, e o GLM-5.3
nunca teve tier gratis): poucos centavos de dolar pro volume do benchmark
(alguns MB de tokens de entrada/saida no total).

Rodar NO HOST do TrueNAS (via SSH), nunca daqui do PC - usa o socket local
do middleware:

    scp ~/malha-llms/litellm/apply_benchmark_aliases.py truenas_admin@192.168.15.200:/tmp/
    ssh truenas_admin@192.168.15.200 "python3 /tmp/apply_benchmark_aliases.py"
"""

import sys

try:
    from truenas_api_client import Client
except ImportError:
    print("truenas_api_client não encontrado — rodar este script no host do TrueNAS, não no PC.")
    sys.exit(1)

APP_NAME = "litellm"

NEW_CONFIG_YAML = r"""model_list:
  - model_name: ollama-kaggle/qwen3-30b-a3b
    litellm_params:
      model: openai/qwen3:30b-a3b
      api_base: https://kos.sabroza.com.br/v1
      api_key: "sk-local-noauth"  # Ollama não valida isso; o litellm client exige o campo preenchido
      extra_headers:
        CF-Access-Client-Id: os.environ/CF_ACCESS_ID
        CF-Access-Client-Secret: os.environ/CF_ACCESS_SECRET

  - model_name: openrouter/free
    litellm_params:
      model: openrouter/openrouter/free  # router oficial da OpenRouter: escolhe um modelo grátis disponível, já filtrando por capacidade
      api_key: os.environ/OPENROUTER_API_KEY

  - model_name: openrouter/qwen3-30b-a3b-fixed
    litellm_params:
      # Adicionado 2026-12-02 pro benchmark do seminario (Clube de Robotica/ML).
      # MESMO modelo que roda no Kaggle (ollama-kaggle/qwen3-30b-a3b acima),
      # servido pela DeepInfra via OpenRouter - diferente de openrouter/free
      # (que sorteia um modelo QUALQUER a cada chamada), este fixa o modelo,
      # permitindo comparar "mesmo modelo, infra diferente" de verdade.
      # $0.12/M tokens entrada, $0.50/M saida (nao e mais gratis desde jul/2026).
      model: openrouter/qwen/qwen3-30b-a3b
      api_key: os.environ/OPENROUTER_API_KEY

  - model_name: openrouter/glm-5.3
    litellm_params:
      # Adicionado 2026-12-02 pro benchmark do seminario. GLM-5.3 (Zhipu AI/
      # Z.ai), 753B parametros - arquitetura bem maior/diferente dos Qwen3-A3B
      # (~30-35B total, ~3B ativos) ja presentes na malha, bom ponto de
      # comparacao. Sem tier gratis: ~$0.07-1.40/M entrada, $1.32-4.40/M
      # saida (varia por provider route) - custo real pequeno pro volume
      # do benchmark.
      model: openrouter/z-ai/glm-5.3
      api_key: os.environ/OPENROUTER_API_KEY

  - model_name: colibri/qwen3-coder-30b-a3b
    litellm_params:
      # Renomeado em 2026-12-01: era dois aliases (executor-pc + privado) apontando pro MESMO
      # backend/modelo — mesclados num só porque os litellm_params eram idênticos (o único
      # diferencial era o escopo da chave virtual que podia chamar cada um, não o roteamento).
      # Regra 1 do plano (dado sensível de outro cliente) continua garantida pelo escopo
      # da chave virtual (só este nome) e por este alias não ter fallback em router_settings.
      # Fase 4 (2026-11-28): executor local é colibri (Qwen3-Coder-30B-A3B), engine Vulkan.
      # IP literal (não hostname): "excalibur" NÃO resolve a partir do TrueNAS — getent hosts vazio,
      # resolv.conf do TrueNAS usa DNS público (Quad9), sem MagicDNS. Usar sempre o IP da malha.
      model: openai/qwen3-coder-30b-a3b-colibri
      api_base: http://100.64.0.1:8000/v1
      api_key: os.environ/COLI_API_KEY

  - model_name: colibri/qwen3-30b-a3b-abliterated
    litellm_params:
      # Huihui-Qwen3-30B-A3B abliterated (huihui-ai, importado via `coli import`), servido pelo
      # MESMO colibri/porta 8000 que colibri/qwen3-coder-30b-a3b — colibri só roda UM modelo por
      # vez, trocado via `coli stop` + `coli setup --model-dir` + `coli start` (colibri-switch-model.sh).
      # Esse alias assume que o colibri está com esse modelo carregado no momento da chamada; se
      # alguém trocar de volta pro Qwen3-Coder-30B, este alias passa a responder com o coder também
      # (o nome exposto pelo colibri em /v1/models é fixo por família de arquitetura, não pelo
      # conteúdo real — ver family_registry.py; não dá pra distinguir pelo "model" da resposta).
      # SEM tool calling: testado e a chamada vem como texto dentro de content, não como tool_calls
      # (não serve como executor, só para geração de texto livre — ex.: análise do Osiris).
      # timeout alto (o default do litellm é curto demais): esse modelo mediu ~6-7 tok/s nesse hardware
      # (87.9s pra 552 tokens de resposta), e o prompt do Osiris (system prompt grande + contexto) empurra
      # ainda mais — sem isso o gateway dá timeout ("Timed out waiting for the inference engine") antes
      # do colibri terminar, devolve 429, e o SDK do cliente tenta de novo, piorando a demora percebida.
      model: openai/qwen3-coder-30b-a3b-colibri
      api_base: http://100.64.0.1:8000/v1
      api_key: os.environ/COLI_API_KEY
      timeout: 900

  - model_name: colibri/qwen3.6-35b-a3b
    litellm_params:
      # Qwen3.6-35B-A3B oficial (Apache 2.0), container pré-convertido int4-gs64 da
      # Kreuzzelg (~23GB), mesmo backend colibri (porta 8000) — um modelo por vez.
      # Tool calling nativo confirmado (tool_calls preenchido, protocolo <tool_call> do
      # próprio Qwen3.6 traduzido pelo gateway do colibri). Geração mais nova que o
      # colibri/qwen3-coder-30b-a3b, mas MESMA classe de parâmetros ativos (A3B, ~3B) —
      # não é mais rápido, é mais capaz. Hardware (8GB VRAM) segue sendo o teto de velocidade.
      model: openai/qwen3.6-colibri
      api_base: http://100.64.0.1:8000/v1
      api_key: os.environ/COLI_API_KEY
      timeout: 900

  - model_name: ollama-pc/dolphin-mixtral-8x7b
    litellm_params:
      # Ollama nativo rodando no PC (excalibur), fora do colibri — serve os modelos "clássicos"
      # já baixados aqui (não precisa do colibri pra nada). OLLAMA_HOST configurado via
      # systemd override (/etc/systemd/system/ollama.service.d/override.conf) pra escutar em
      # 100.64.0.1:11434 em vez de só localhost — sem autenticação própria (diferente do
      # colibri, que recusa bind fora de localhost sem COLI_API_KEY). A malha Headscale é o
      # único perímetro de proteção aqui (2026-12-02, decisão: não adicionar firewall extra).
      model: openai/dolphin-mixtral:8x7b
      api_base: http://100.64.0.1:11434/v1
      api_key: "sk-local-noauth"

  - model_name: ollama-pc/deepseek-coder-v2-16b
    litellm_params:
      model: openai/deepseek-coder-v2:16b
      api_base: http://100.64.0.1:11434/v1
      api_key: "sk-local-noauth"

  - model_name: ollama-pc/gemma2-9b
    litellm_params:
      model: openai/gemma2:9b
      api_base: http://100.64.0.1:11434/v1
      api_key: "sk-local-noauth"

  - model_name: ollama-pc/llama3.1-8b
    litellm_params:
      model: openai/llama3.1:8b
      api_base: http://100.64.0.1:11434/v1
      api_key: "sk-local-noauth"

  - model_name: ollama-pc/phi3-mini
    litellm_params:
      # Adicionado 2026-12-02 pro benchmark do seminario. Phi-3 Mini (3.8B,
      # Microsoft) - SLM pequeno o suficiente pra rodar embarcado em robotica
      # (mesmo modelo usado no artigo SEMISH/SBC "Educational Robotics With
      # On-Device AI", que rodou so em CPU; aqui roda acelerado pela GPU do
      # Ollama nativo do PC - ponto de comparacao direto de aplicabilidade).
      model: openai/phi3:mini
      api_base: http://100.64.0.1:11434/v1
      api_key: "sk-local-noauth"

  # - model_name: orquestrador
  #   litellm_params:
  #     # Decisão tomada (2026-11-21): orquestrador vai ser LOCAL (Qwen3.6-35B-A3B no PC, excalibur),
  #     # esperando os 64GB de RAM chegarem — depende da Fase 4, não é um provedor de API pago.
  #     # Comentado de propósito: um model_list com provider desconhecido pode falhar a validação do
  #     # LiteLLM na subida e derrubar o gateway. Descomentar só quando o Qwen3.6-35B-A3B estiver
  #     # baixado — usar o MESMO backend colibri de colibri/qwen3-coder-30b-a3b (porta 8000), não um
  #     # llama-server separado: colibri já serve múltiplos modelos trocando via `coli setup --model`.
  #     model: openai/qwen3.6-35b-a3b-colibri
  #     api_base: http://100.64.0.1:8000/v1
  #     api_key: os.environ/COLI_API_KEY

# TODO (plano em ~/malha-llms/CLAUDE.md):
# - orquestrador: decisão em aberto sobre qual modelo colibri rodar pra esse papel (Fase 4 do PC já pronta)

router_settings:
  # Fallbacks removidos (2026-12-02, pedido do usuário) — nenhum alias cai em outro
  # mais. Kaggle dormindo = erro direto no cliente (o kaggle-waker ainda acorda sob
  # demanda via callback de falha, que não depende de fallback configurado).
  allowed_fails: 1
  cooldown_time: 120

general_settings:
  store_model_in_db: true
  store_prompts_in_spend_logs: true

litellm_settings:
  # Acorda o Kaggle sob demanda: ver kaggle_waker_callback.py (mesmo diretório,
  # montado junto do config.yaml no volume litellm_config) e o sidecar kaggle-waker
  # no compose (~/malha-llms/litellm/build_compose_payload.py).
  callbacks: ["kaggle_waker_callback.kaggle_waker_logger"]
"""

CFGYAML_START = "cat > /config/config.yaml <<'CFGYAML'\n"
CFGYAML_END = "\nCFGYAML\n"


def main():
    with Client() as c:
        current = c.call("app.config", APP_NAME)
        services = current["services"]
        volumes = current["volumes"]
        cmd = services["litellm-config-init"]["command"][0]

        start_idx = cmd.index(CFGYAML_START) + len(CFGYAML_START)
        end_idx = cmd.index(CFGYAML_END, start_idx)
        old_block = cmd[start_idx:end_idx]
        print(f"Bloco antigo do config.yaml tem {len(old_block)} chars, substituindo por {len(NEW_CONFIG_YAML)} chars.")

        new_cmd = cmd[:start_idx] + NEW_CONFIG_YAML + cmd[end_idx:]
        services["litellm-config-init"]["command"][0] = new_cmd

        print("Enviando app.update — se der erro de validação, a mensagem revela o schema certo.")
        payload = {"custom_compose_config": {"services": services, "volumes": volumes}}
        result = c.call("app.update", APP_NAME, payload, job=True)
        print("Resultado:", result.get("state") if isinstance(result, dict) else type(result))


if __name__ == "__main__":
    main()
