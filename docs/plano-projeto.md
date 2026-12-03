# Plano do projeto — Benchmark da malha de LLMs

## Contexto

Seminário final da disciplina (Clube de Robótica/ML, Infnet, 2026.2). Apresentação até 10 min, 03/12 ou 10/12/2026 (dia a confirmar). Requisitos: slides no Moodle, apresentação oral, link do GitHub nos slides.

O projeto usa infraestrutura **já existente e já funcionando** (não depende de hardware físico novo nem de dataset externo incerto).

## Objetivo (escopo final, 02/12)

Medir, com rigor estatístico (N=20 por combinação, média **e** desvio padrão, não uma amostra única), o desempenho do **mesmo modelo** (Qwen3-30B-A3B ou equivalente) em 3 infraestruturas diferentes:

- `ollama-kaggle/qwen3-30b-a3b` — Ollama em 2x GPU T4 gratuitas do Kaggle, via túnel Cloudflare.
- `colibri/qwen3.6-35b-a3b` — colibri local (GPU AMD RX 7600, 8GB, engine Vulkan). Modelo um pouco diferente (Qwen3.6 em vez de Qwen3 puro), mesma classe MoE/~3B ativos — documentado como limitação conhecida, não escondido.
- `openrouter/qwen3-30b-a3b-fixed` — **o mesmo modelo exato** do Kaggle, servido pela DeepInfra via OpenRouter (pago, barato).

Métricas: TTFT (aproxima prefill), tempo total, tokens/segundo (geral e de decode), por 3 tamanhos de prompt (curto/médio/longo ~15k tokens).

**Grupo exploratório (GLM-5.3, Phi-3 Mini, demais `ollama-pc/*`): concluído, N=10 por combinação** — ver seção própria abaixo para os números completos.

## Por que isso é "sólido" e não "número mocado"

- Dados vêm de requisições HTTP reais contra o gateway de produção do usuário, não de valores inventados.
- N=20 por combinação permite reportar média **e** desvio padrão, não um único número de sorte (4x mais amostras que o artigo acadêmico citado abaixo, que usou N=5).
- Metodologia documentada e auditável (`src/benchmark.py` usa `requests` puro, sem SDK escondendo o que está sendo medido).
- Limitações conhecidas são documentadas explicitamente (ver `README.md`), não escondidas.

## Resultados (grupo principal, N=20 por combinação, 180/180 trials, 0% erro)

| Executor | tokens/s geral (média) | TTFT (média) | Consistência (desvio) |
|---|---|---|---|
| `colibri` (PC local, RX 7600) | ~5-6 | 0,25s (curto/médio), 4,1s (longo, desvio alto) | Alta em tokens/s; TTFT do longo varia muito |
| `ollama-kaggle` (Kaggle T4x2) | ~69 (curto/médio), ~30 (longo) | **15-38s** (alto em TODOS os tamanhos) | Boa em tokens/s; TTFT sempre alto |
| `openrouter/qwen3-30b-a3b-fixed` (DeepInfra) | **113-164** (o mais rápido) | 2,4-2,8s (baixo e estável) | Alta nos dois — o mais consistente |

**Leitura 1 — infra importa mais que "onde a GPU está":** o MESMO modelo (Qwen3-30B-A3B) rodando no Kaggle (GPU T4 dedicada, gratuita) é **bem mais lento** que o mesmo modelo rodando na DeepInfra via OpenRouter (pago, mas barato) — 69 vs 113-164 tokens/s. Isso não é sobre "GPU melhor", é sobre a infraestrutura de serving por trás: a DeepInfra provavelmente usa um motor de inferência otimizado pra alto throughput (batching, kernels otimizados), enquanto o Kaggle só roda Ollama "cru".

**Leitura 2 — o TTFT do Kaggle é alto até pra prompt curto, e isso é a pista de que o gargalo é REDE, não processamento:** um prompt curto (~50 tokens) não deveria levar 15+ segundos só pra COMEÇAR a responder numa GPU T4 — isso é tempo demais pra "prefill" de verdade. O suspeito mais provável é o caminho de rede (túnel Cloudflare + Cloudflare Access na frente do Kaggle) e/ou fila de processamento do próprio Kaggle, não o modelo em si. Vale testar/mencionar como hipótese, não fato 100% confirmado (não medimos a rede isoladamente).

**Leitura 3 — PC local é o mais lento em tokens/s, mas também o mais "honesto" (sem rede no meio):** faz sentido ser o mais lento (GPU de 8GB, consumer, sem otimização de throughput), mas seu TTFT pros prompts curto/médio é o MENOR dos três (~0,25s) — sem rede nem fila de terceiros no caminho. Só no prompt longo o TTFT do colibri varia bastante (desvio de 11,8s) — processar ~15k tokens de contexto nessa GPU não é sempre previsível.

## Achados metodológicos (documentar na apresentação — mostram rigor, não são "ruído")

1. **Kaggle dormindo + fallback silencioso.** A primeira tentativa de medir o Kaggle veio contaminada — ele estava dormindo e o gateway caiu no fallback do OpenRouter *sem avisar* (resposta disfarçada com o nome do alias certo). Só foi pego comparando o campo `model`/formato real da resposta, não confiando no nome do alias pedido. (O gateway não tem mais fallback configurado desde 02/12 — decisão do usuário — então esse problema específico não se repete mais.)
2. **`openrouter/free` não é um modelo fixo.** É um roteador que sorteia um modelo grátis diferente a cada chamada — comparar "infra" contra isso não faz sentido, porque o *modelo* também muda. Corrigido trocando por `openrouter/qwen3-30b-a3b-fixed`, o mesmo modelo exato do Kaggle.
3. **Cooldown do gateway amplificando 1 erro em 44.** O gateway tem `allowed_fails: 1` + `cooldown_time: 120`s — um único erro de rede (500) colocou o alias do colibri "em cooldown" por 2 minutos, e como o script rodava sem pausa, as 44 tentativas seguintes caíram todas no período de bloqueio (429), derrubando a rodada inteira. Corrigido com retry que espera o cooldown passar + uma pausa de 2s entre chamadas.

## Arquitetura das LLMs: colibri vs Ollama (mesma GPU, motores diferentes)

Achado técnico real, confirmado no log do systemd (`journalctl -u ollama`), não suposição:

| | colibri | Ollama (ollama-pc) |
|---|---|---|
| Backend de GPU | Vulkan | **ROCm** (confirmado no log — apesar da env var `OLLAMA_VULKAN=true` estar ligada, o log mostra `library=ROCm` vencendo) |
| Estratégia pra modelo maior que a VRAM | Streaming específico de "experts" do MoE (só carrega os ~3B parâmetros ativos por token, troca via RAM) | Layer-splitting genérico do llama.cpp (preenche quantas camadas cabem na VRAM, "estoura" o resto pra CPU — ex.: 33 camadas, 27 "overflowing" num modelo visto no log) |
| Modelos por vez | Só 1 (troca via `coli stop`/`setup`/`start`) | Vários (carrega/descarrega sob demanda) |

**Por que isso importa:** os modelos Qwen3/Qwen3.6 usados são todos **MoE (Mixture of Experts)** — 30-35B parâmetros no total, mas só ~3B ("A3B" = Activated 3B) usados por token. É por isso que um modelo "de 35B" roda numa GPU de 8GB. Mencionar rapidamente nos slides como contexto conceitual (tensores/MoE) — a comparação colibri×Ollama em si de resultado medido é a diferença de tokens/s entre `colibri` (grupo principal) e os `ollama-pc/*` (grupo exploratório, abaixo), ambos na mesma GPU.

## Grupo exploratório — concluído (N=10 por combinação, 170/180 trials ok)

Pra ampliar a comparação além do "mesmo modelo, infra diferente", foram registrados no gateway (sem segredo novo, reaproveitando a `OPENROUTER_API_KEY` já existente):
- `openrouter/glm-5.3` — GLM-5.3 (Zhipu AI, 753B parâmetros), arquitetura bem maior/diferente.
- `ollama-pc/phi3-mini` — Phi-3 Mini (3,8B), o mesmo modelo do artigo SEMISH citado abaixo — ângulo de aplicabilidade em robótica (SLM pequeno o suficiente pra embarcar).
- `ollama-pc/*` (dolphin-mixtral-8x7b, deepseek-coder-v2-16b, gemma2-9b, llama3.1-8b) — já estavam no gateway, mais pontos de comparação, todos rodando no mesmo PC/GPU que o colibri (mas via Ollama/ROCm, não Vulkan).

### Resultados (tokens/s geral, média ± desvio, N=10)

| Executor | curto (~50 tok) | médio (~500 tok) | longo (~15k tok) |
|---|---|---|---|
| `openrouter/glm-5.3` | 110 ± 41 | 143 ± 50 | 82 ± 25 |
| `ollama-pc/phi3-mini` | 66 ± 11 | 69 ± 18 | 52 ± 7 |
| `ollama-pc/deepseek-coder-v2-16b` | 38 ± 10 | 32 ± 1 | **falhou (10/10)** |
| `ollama-pc/gemma2-9b` | 33 ± 6 | 37 ± 0,3 | 25 ± 5 |
| `ollama-pc/llama3.1-8b` | 41 ± 7 | 45 ± 0,3 | 37 ± 7 |
| `ollama-pc/dolphin-mixtral-8x7b` | 6,0 ± 0,7 | 6,2 ± 0,05 | 5,9 ± 0,9 |

TTFT de todos os `ollama-pc/*` ficou abaixo de ~1s em quase toda combinação (sem rede no meio, mesma GPU local) — bem diferente do padrão do grupo principal. GLM-5.3 (via OpenRouter/cloud) teve TTFT mais alto (3,8-14s), consistente com os outros executores cloud do grupo principal. Gráficos completos em `data/grafico_tokens_por_segundo_exploratorio.png` e `data/grafico_ttft_exploratorio.png`, dados em `data/summary_exploratorio.csv`.

**Leitura 4 — dolphin-mixtral-8x7b (46,7B parâmetros densos, não-MoE) é o mais lento de longe (~6 tok/s), mesma ordem de grandeza do `colibri` no grupo principal (~5-6 tok/s):** ambos são modelos grandes demais pra GPU de 8GB, só que por motivos diferentes — colibri usa MoE com streaming de experts (eficiente, mas Vulkan sem otimização de throughput), dolphin-mixtral é denso e estoura boa parte das camadas pra CPU via Ollama/ROCm (confirmado: "30%/70% CPU/GPU" no `ollama ps`). Os outros `ollama-pc/*` (Phi-3 Mini 3,8B, DeepSeek-Coder-V2 15,7B efetivos, Gemma2 9B, Llama3.1 8B) cabem melhor na VRAM e ficam na faixa de 25-70 tok/s — bem mais rápidos que o colibri, mostrando que tamanho de modelo importa tanto quanto a infra de serving.

### Achados metodológicos adicionais (grupo exploratório)

4. **`ollama-pc/deepseek-coder-v2-16b` falha de forma determinística no prompt "longo" (~15k tokens) — não é bug do nosso lado.** O próprio gateway retorna o erro real do backend: `"the prompt is longer than the context length currently available to the model"`. O modelo suporta até 163840 tokens de contexto nativamente, mas o Ollama aloca um contexto bem menor em tempo de execução quando o modelo não cabe inteiro na VRAM de 8GB (confirmado: esse modelo roda em split 30%/70% CPU/GPU). Os outros `ollama-pc/*` (Phi-3 Mini, Dolphin-Mixtral, Gemma2, Llama3.1) suportaram o prompt longo sem erro. Reportado como está (10/10 falhas documentadas em `data/results.jsonl`, `ok:false`), não escondido — é um limite real do deployment atual, não do modelo em si.
5. **Processo "zumbi" após kill por memória baixa derrubou 2 rodadas de medição por contenção de GPU — detectado e corrigido antes de reportar.** Durante a madrugada, uma rodada do grupo exploratório foi encerrada pelo monitor de memória baixa do ambiente (o modelo `dolphin-mixtral-8x7b`, 26GB, é bem maior que os demais). Ao relançar a continuação, o processo anterior na verdade **não tinha morrido de verdade** — continuou rodando em paralelo, sem ser percebido a princípio. Isso causou duas rodadas simultâneas disputando a mesma GPU, inflando artificialmente o TTFT medido (ex.: `gemma2-9b` no prompt curto chegou a aparecer com TTFT médio de ~25s, quando o valor real — medido depois, sem contenção — é ~0,4s). Detectado comparando a contagem de linhas em `data/results.jsonl` com o total esperado (vieram em dobro, com `(executor, prompt, repeat)` duplicados byte-a-byte) — os dados contaminados foram descartados e a medição foi refeita de forma limpa (sem processo concorrente) antes de fechar os números acima. Acontece até com script automatizado: rigor também é verificar que a medição não teve "ruído de instrumento".

## Comparação extra: alinhamento (padrão vs abliterated) — isolada do grupo principal

**Importante — por que isso é um gráfico separado e não uma 4ª barra no grupo principal:** comparar categorias diferentes de modelo (infra vs edição de pesos) na mesma barra confundiria duas variáveis experimentais distintas. Aqui a variável isolada é **só** a remoção de alinhamento/recusa (abliteration), mantendo a MESMA GPU e o MESMO motor (colibri, RX 7600, Vulkan) — não é uma comparação de infraestrutura.

Executor adicional: `colibri/qwen3-30b-a3b-abliterated` (Huihui-Qwen3-30B-A3B abliterated, huihui-ai), N=20, mesma rigor do grupo principal. Modelos não são byte-idênticos (Qwen3.6-35B-A3B padrão vs Qwen3-30B-A3B abliterated — mesma classe MoE/~3B ativos), mesma limitação já documentada para o resto do projeto.

### Duas exclusões de dados, documentadas (não escondidas)

- **Prompt "curto": excluído do gráfico.** O modelo abliterated gerou resposta degenerada (0 ou 2 tokens) em **20/20 tentativas** nesse prompt — contra 49-75 tokens do modelo padrão em todas as 20. Não é uma medida de velocidade válida (seria comparar "tempo pra não responder" com "tempo pra responder de verdade") — é evidência de que a abliteration quebrou a capacidade do modelo de responder a esse prompt específico.
- **1 trial de "longo" excluído** (de 20): a primeira chamada deste executor, feita logo após trocar o modelo no colibri, teve TTFT de **1129 segundos** — ~30x o pior caso natural do modelo padrão no mesmo prompt (41,5s). Claramente um cold-start de troca de modelo (carregar/preparar o modelo novo pela primeira vez), não desempenho em regime. As outras 19 chamadas desse grupo são consistentes entre si (TTFT 0,10-0,20s).

### Resultados (tokens/s, média ± desvio, N=20 exceto onde anotado)

| Prompt | padrão (qwen3.6-35b-a3b) | abliterated (qwen3-30b-a3b) | diferença |
|---|---|---|---|
| médio | 5,97 ± 1,43 | 8,09 ± 0,22 | **+35,5%** (abliterated mais rápido) |
| longo (N=19) | 5,29 ± 1,72 | 0,88 ± 0,22 | **-83,3%** (abliterated bem mais lento) |

TTFT no longo também inverte: padrão 4,08s (desvio alto, 11,76) vs abliterated 0,15s (desvio baixo) — o abliterated começa a responder mais rápido, mas depois **gera muito mais devagar** (contexto longo parece pesar muito mais no decode dele do que no padrão).

**Leitura 5 — o efeito de abliteration na velocidade não é uniforme, e isso é mais interessante do que um "sim/não":** no prompt médio o abliterated é ~35% mais rápido (dentro da variação normal de medir duas vezes o mesmo tipo de modelo, mas a diferença é maior que o desvio de ambos, então parece real). No prompt longo ele é ~6x mais lento pra gerar, apesar de começar a responder mais rápido (TTFT menor). E no prompt curto ele simplesmente não responde de forma válida. Conclusão honesta: "abliteration deixa mais rápido" não é uma afirmação que se sustenta sem especificar o cenário — depende muito do tamanho do contexto e, nesse caso, até da capacidade do modelo de responder de forma coerente.

Gráficos em `data/grafico_alinhamento_tokens_por_segundo.png` e `data/grafico_alinhamento_ttft.png`, dados em `data/summary_alinhamento.csv`.

## Trabalho relacionado (citar nos slides)

**"Educational Robotics With On-Device AI: An Interactive System Based on the Phi-3 Mini Small Language Model Running on Conventional Hardware"** (SEMISH/SBC). Rodaram Phi-3 Mini (3,8B, 4-bit) via Ollama num CPU **sem GPU** (i5-3570, 16GB RAM), medindo latência em cada etapa de um pipeline de voz (reconhecimento + inferência + síntese): 6,80s + 8,06s + 15,30s = 30,16s total, em 5 interações. Relevante porque valida a prática de quebrar latência em etapas e medir com poucas repetições — nosso N=20 no grupo principal (e N=10 no exploratório) é mais rigoroso.

**Comparação de aplicabilidade (Phi-3 Mini aqui, com GPU, vs CPU puro do artigo):** nosso `ollama-pc/phi3-mini` rodou a 66-69 tokens/s (curto/médio) com TTFT abaixo de 1s, usando a mesma GPU AMD RX 7600 (8GB) do resto do projeto. O artigo não reporta tokens/s diretamente (mede latência por etapa de um pipeline de voz completo), mas uma geração de resposta completa ali leva ~8s de inferência pura — ordem de grandeza compatível com rodar em CPU puro sem aceleração. O ponto prático pra robótica educacional: mesmo um GPU "modesto" de 8GB já tira um SLM como o Phi-3 Mini da faixa de "espera perceptível" pra "quase instantâneo", o que importa bastante numa interação por voz em tempo real com uma criança ou estudante.

## Segurança / segredos

`~/malha-llms/` (onde a malha real vive) **não é git** e tem arquivos de credencial reais (`.generated_secrets` etc.). Este projeto:
- Vive em pasta separada (`2026.2/benchmark-malha-llms/`), nunca dentro de `~/malha-llms/`.
- Só lê credenciais de variável de ambiente (`.env`, fora do git).
- Nunca chama o alias `privado` (reservado pra dados sensíveis de outro projeto do usuário, fora do escopo do seminário).

## Cronograma

| Fase | Tarefa | Status |
|---|---|---|
| 1 | Scaffold do projeto (benchmark script, prompts, config) | ✅ Feito |
| 2 | Benchmark grupo principal (Kaggle, colibri, Qwen fixo via OpenRouter), N=20 | ✅ Feito — 180/180 trials, 0% erro |
| 3 | Analisar resultados (notebook, médias/desvios) + gráficos finais | ✅ Feito — ver seção "Resultados" acima |
| 4 | Deploy dos aliases novos no gateway (GLM-5.3, Phi-3 Mini, Qwen fixo) | ✅ Feito (02/12), sem segredo novo |
| 5 | Grupo exploratório (GLM-5.3, Phi-3 Mini, ollama-pc/*) | ✅ Feito — 170/180 trials ok (10/10 falhas documentadas = limite de contexto do deepseek-coder-v2-16b) |
| 6 | Incluir scripts de infra sanitizados (docker-compose, automação colibri/Kaggle) | ✅ Feito (ver `infra/`) |
| 7 | Roteiro dos slides | ✅ Feito (deck de apresentação, fora deste repositório) |
| 8 | Comparação extra: alinhamento (padrão vs abliterated), N=20 | ✅ Feito — ver seção própria, gráfico isolado do grupo principal |
| 9 | Criar repositório no GitHub e dar push | ⬜ Pendente (confirmar antes de publicar) |
| 10 | Apresentação (03/12 ou 10/12 — a decidir) | ⬜ Pendente |

## Próximos passos imediatos

1. Revisar os slides com os números finais dos três grupos/comparações (principal, exploratório, alinhamento).
2. Decidir o dia da apresentação (03/12 ou 10/12).
3. Criar o repositório no GitHub e dar push (confirmar antes de publicar).
4. Ensaiar a apresentação (10 min).
