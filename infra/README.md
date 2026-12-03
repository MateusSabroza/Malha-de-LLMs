# Infraestrutura da malha de LLMs (sanitizada)

Esta pasta documenta, sem nenhum segredo real, como a malha de LLMs pessoal usada neste benchmark é montada. É um **projeto separado** do usuário (`~/malha-llms/`, não faz parte do curso), incluído aqui só como estudo de caso de infraestrutura real por trás dos números medidos — não é entregável do seminário em si, é contexto de apoio.

## Arquitetura

```
Clientes (benchmark deste repo, OpenCode, Claude Code via MCP)
        |  1 endpoint + 1 chave virtual por cliente
        v
Gateway LiteLLM + Postgres (self-hosted, só acessível pela rede privada/Tailscale)
        | alias (convencao "origem/modelo")
        |- ollama-kaggle/qwen3-30b-a3b   -> Ollama em 2x GPU T4 gratuitas do Kaggle (tunel Cloudflare)
        |- colibri/*                     -> colibri local (GPU AMD, engine Vulkan, 1 modelo por vez)
        |- ollama-pc/*                   -> Ollama nativo local (mesmo PC, engine ROCm, varios modelos)
        `- openrouter/*                  -> OpenRouter (roteador gratuito OU modelo fixo pago barato)
```

Nenhum cliente fala direto com um provedor: todos passam pelo gateway usando um **alias** lógico (ex.: `colibri/qwen3.6-35b-a3b`). Trocar de provedor por trás de um alias é só mudar uma linha de config no gateway — nenhum cliente precisa saber.

## Arquivos nesta pasta

- `litellm/config.yaml` — configuração do gateway (aliases, roteamento). Todas as credenciais aparecem como `os.environ/NOME_DA_VARIAVEL`, nunca como valor literal.
- `litellm/apply_benchmark_aliases.py` — script de deploy incremental (adiciona aliases novos sem derrubar os existentes). Mostra o padrão usado pra evoluir a configuração em produção sem downtime: lê a config atual via API, substitui só o bloco relevante, reaplica.
- `litellm/kaggle_waker_callback.py` — callback do gateway que acorda o executor do Kaggle sob demanda quando uma chamada falha (em vez de depender de alguém notar que ele está dormindo).
- `kaggle-waker/wake_server.py` — serviço HTTP simples (stdlib, sem framework) que recebe o aviso do callback acima e dispara a subida do notebook do Kaggle.
- `colibri-scripts/` — scripts de ciclo de vida do colibri (ligar/desligar, trocar de modelo, status) usados como atalhos no desktop.

## O que foi deixado de fora (propositalmente)

- Qualquer arquivo com credencial real (`.generated_secrets`, etc.) — ficam só na máquina do usuário, nunca neste repositório.
- Scripts de deploy histórico (`apply_rename_aliases.py`, `apply_ollama_pc_aliases.py` etc.) — só o mais recente (`apply_benchmark_aliases.py`) entrou, pra não poluir o repo com um histórico que não agrega ao entendimento da arquitetura atual.
- Qualquer detalhe específico de outro projeto do usuário que usa essa mesma malha (ex.: regras de acesso a dados de um cliente) — fora do escopo deste benchmark.
