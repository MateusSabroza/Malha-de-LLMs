# Benchmark de uma malha de LLMs locais/gratuitos

Seminário da disciplina — Clube de Robótica/ML, Infnet, 2026.2.

## Ideia

Eu já tenho uma infraestrutura pessoal rodando (projeto separado, não deste curso): um **gateway único** (LiteLLM) na frente de várias formas de rodar um LLM sem depender de uma única API paga:

- `ollama-kaggle/qwen3-30b-a3b`: Ollama rodando em 2x GPU T4 gratuitas do Kaggle, exposto por um túnel Cloudflare.
- `colibri/qwen3.6-35b-a3b`: [colibri](https://github.com/JustVugg/colibri) rodando localmente nesta máquina (GPU AMD RX 7600, 8GB, engine Vulkan).
- `ollama-pc/*`: Ollama nativo rodando no mesmo PC (engine ROCm, diferente do colibri), com vários modelos "clássicos" já baixados (dolphin-mixtral, deepseek-coder-v2, gemma2, llama3.1, phi3-mini).
- `openrouter/qwen3-30b-a3b-fixed`: **o mesmo modelo exato** do Kaggle, servido pela DeepInfra via OpenRouter — permite comparar hardware/infra mantendo o modelo constante.
- `openrouter/glm-5.3`: GLM-5.3 (Zhipu AI, 753B parâmetros) via OpenRouter — ponto de comparação com uma arquitetura bem maior.

Essa malha já existia antes do seminário; o que faltava (e virou este projeto) é a **fase de medição**: nunca tinha sido feito um benchmark de verdade comparando tokens/segundo e latência de prefill entre os executores. Em vez de "rodei uma vez e anotei o número", a proposta é medir com repetição, calcular média/desvio padrão, e explicar o resultado pela arquitetura real de cada executor (tensores/MoE, Vulkan vs ROCm) — cobre "análise de dados" e "tensores" do curso usando infraestrutura que já existe e funciona.

Inclui também um ângulo de **aplicabilidade em robótica**: `ollama-pc/phi3-mini` é o mesmo modelo (Phi-3 Mini, 3,8B) usado no artigo acadêmico "Educational Robotics With On-Device AI" (SEMISH/SBC), que rodou só em CPU — aqui roda acelerado por GPU, permitindo comparar o ganho de hardware dedicado num cenário real de robótica educacional.

## O que é medido

Para cada executor × 3 tamanhos de prompt (curto ~50 tokens, médio ~500, longo ~15k) × N repetições:

- **TTFT** (time-to-first-token): aproxima o tempo de *prefill* (processar o prompt de entrada antes de começar a gerar).
- **Tempo total** da resposta.
- **Tokens/segundo** — geral (`tokens / tempo_total`) e de *decode* (ignorando o TTFT, só a fase de geração token-a-token).

Dois grupos com rigor diferente, por tempo disponível:
- **Core** (`colibri`, `ollama-kaggle`, `openrouter/qwen3-30b-a3b-fixed`): N=20 — isola o efeito hardware/infra com o mesmo modelo.
- **Exploratório** (GLM-5.3, Phi-3 Mini, demais `ollama-pc/*`): N=10 — mais pontos de comparação, rigor um pouco menor mas ainda documentado.

Ver `src/benchmark.py` para a implementação (streaming real via HTTP, sem SDK, pra deixar a medição auditável).

## Setup

```
cp .env.example .env
chmod 600 .env
# editar .env: GATEWAY_URL, GATEWAY_API_KEY (chave com escopo pros aliases
# usados — NUNCA usar a chave "privado") e OPENROUTER_API_KEY só se
# for chamar o OpenRouter fora do gateway (nao usado no fluxo atual)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**Antes de rodar:** confirme que o Kaggle está acordado (`kaggle-up` no projeto da malha) e responde de verdade — o gateway **não tem fallback configurado** (removido por decisão do usuário), então Kaggle dormindo dá erro direto no cliente, em vez de contaminar silenciosamente o resultado como acontecia antes.

`openrouter/qwen3-30b-a3b-fixed` e `openrouter/glm-5.3` são **pagos** (baratos: ~$0,0001-0,01 por chamada nos tamanhos de prompt usados aqui) — não são mais gratuitos desde meados de 2026.

## Rodar o benchmark

```
python -m src.benchmark
```

Roda o grupo core (N=20) e depois o exploratório (N=10). Grava cada resultado (sucesso ou erro) em `data/results.jsonl` assim que termina — interromper no meio não perde o que já rodou.

## Análise

`notebooks/01_analise.ipynb` carrega `data/results.jsonl`, calcula média/desvio padrão por executor × tamanho de prompt, e gera os gráficos finais (matplotlib).

## Resultados (grupo principal, N=20, 180/180 trials, 0% erro)

**O mesmo modelo (Qwen3-30B-A3B) varia 1,6-2,4x em tokens/segundo só pela infraestrutura de serving**: 113-164 tok/s na DeepInfra (via OpenRouter) vs ~69 tok/s no Kaggle (Ollama puro) vs ~5-6 tok/s no PC local (colibri, GPU de 8GB sem otimização de throughput).

**Achado inesperado**: o TTFT (tempo até o primeiro token) do Kaggle fica em 15-38 segundos **mesmo pra um prompt curto** — muito mais que os outros dois (abaixo de 3s). Prompt curto não deveria levar tanto tempo só de *prefill* numa GPU T4; o mais provável é que o gargalo seja rede/fila (túnel Cloudflare na frente do Kaggle), não processamento do modelo em si.

Ver `docs/plano-projeto.md` → seção "Resultados" pra tabela completa e discussão, e `docs/conceitos.md` pra entender cada termo técnico usado (tensores, MoE, TTFT, Vulkan vs ROCm, etc.).

## Resultados (grupo exploratório, N=10, 170/180 trials ok)

Seis executores a mais, todos registrados no mesmo gateway: GLM-5.3 (753B, via OpenRouter), e cinco modelos `ollama-pc/*` (Ollama nativo, mesma GPU do `colibri`): Phi-3 Mini, Dolphin-Mixtral-8x7B, DeepSeek-Coder-V2-16B, Gemma2-9B, Llama3.1-8B.

- GLM-5.3 é o mais rápido de todos (82-143 tok/s) — arquitetura maior, mas serving em nuvem otimizado.
- Os `ollama-pc/*` que cabem na VRAM de 8GB ficam entre 25-70 tok/s, com TTFT quase sempre abaixo de 1s (sem rede no meio) — bem mais rápidos que o `colibri` local do grupo principal.
- `dolphin-mixtral-8x7b` (46,7B, denso, não-MoE) cai pra ~6 tok/s — a mesma faixa do `colibri` — por também "estourar" boa parte das camadas pra CPU.
- `deepseek-coder-v2-16b` falha de forma determinística no prompt longo (erro real do backend: contexto insuficiente no deployment atual) — ver `docs/plano-projeto.md` pra detalhes.

Gráficos em `data/grafico_tokens_por_segundo_exploratorio.png` e `data/grafico_ttft_exploratorio.png`, dados em `data/summary_exploratorio.csv`.

## Comparação extra: alinhamento (padrão vs abliterated)

Um 4º executor local, `colibri/qwen3-30b-a3b-abliterated` (Huihui-Qwen3-30B-A3B abliterated), mesma GPU/engine do `colibri` padrão — mas reportado num **gráfico separado** do grupo principal, nunca misturado: infraestrutura e edição de pesos (abliteration) são variáveis diferentes, e comparar categorias de modelo distintas na mesma barra confundiria as duas.

- Prompt curto: abliterated gerou resposta degenerada (0-2 tokens) em 20/20 tentativas — excluído do gráfico por não ser uma medida de velocidade válida.
- Prompt médio: abliterated ~35% mais rápido (8,1 vs 6,0 tok/s).
- Prompt longo (N=19, 1 trial de cold-start excluído): abliterated ~6x mais lento pra gerar (0,9 vs 5,3 tok/s), apesar de TTFT menor.

Gráficos em `data/grafico_alinhamento_*.png`, dados em `data/summary_alinhamento.csv`, discussão completa em `docs/plano-projeto.md`.

## Limitações conhecidas (documentar na apresentação, não esconder)

- Contagem de tokens: usa o campo `usage` da API quando disponível; quando não vem, cai numa aproximação por contagem de palavras (marcada explicitamente como estimativa nos dados, campo `token_count_is_exact`).
- O tamanho do prompt "longo" (~15k tokens) é aproximado por contagem de caracteres (~4 por token em PT/EN), não a contagem exata do tokenizer de cada modelo.
- `ollama-kaggle` depende do Kaggle estar acordado no momento do teste.
- `colibri` roda Qwen3.6 (geração mais nova) em vez do Qwen3 puro usado no Kaggle/OpenRouter-fixo — não é 100% o mesmo modelo, só a mesma classe (MoE, ~3B parâmetros ativos). Documentado, não escondido.
- Rede: `ollama-kaggle` e os aliases `openrouter/*` passam por internet (latência de rede inclusa na medição); os executores locais (`colibri`, `ollama-pc/*`) não têm essa latência — isso já é esperado fazer parte da diferença medida, não um erro de metodologia.
- Grupo exploratório usa N=10 em vez de N=20 (menos rigor estatístico, mas ainda 2x mais que o artigo acadêmico citado, que usou N=5).
- `ollama-pc/deepseek-coder-v2-16b` não suporta o prompt "longo" nesta configuração (contexto efetivo menor que ~15k tokens quando o modelo não cabe inteiro na VRAM) — as 10 tentativas falharam de forma determinística e estão registradas como erro (`ok:false`) em `data/results.jsonl`, não omitidas.
- Na comparação de alinhamento, 21 trials do `colibri/qwen3-30b-a3b-abliterated` foram excluídos das estatísticas reportadas (20 respostas degeneradas no prompt curto + 1 cold-start de troca de modelo no prompt longo) — os dados brutos continuam em `data/results.jsonl` com `ok:true` (a chamada em si não falhou), só não entram no cálculo de média/desvio por não representarem desempenho válido em regime. Ver `docs/plano-projeto.md` para o detalhamento.

## Requisitos do seminário

- [ ] Slides enviados no Moodle
- [ ] Apresentação oral (até 10 min, 03/12 ou 10/12)
- [ ] Link deste repositório nos slides
