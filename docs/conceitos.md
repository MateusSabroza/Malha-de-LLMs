# Conceitos — referência pra escrever os slides

Este documento explica, em profundidade mas em linguagem direta, cada conceito usado no projeto. A ideia é você conseguir montar qualquer slide puxando direto daqui, sem precisar reconstruir o raciocínio do zero.

## 1. Como um LLM gera texto: prefill e decode

Quando você manda um prompt pra um LLM, ele faz duas fases bem diferentes:

- **Prefill**: o modelo lê o prompt inteiro de uma vez (processa todos os tokens de entrada em paralelo, numa única passada pela rede). É uma operação de matemática pesada, mas altamente paralelizável — por isso GPUs são boas nisso.
- **Decode**: depois do prefill, o modelo gera a resposta **um token de cada vez**. Cada novo token depende do anterior (é sequencial, não dá pra paralelizar entre tokens), então essa fase é limitada pela velocidade de "uma rodada" da rede, repetida N vezes.

**TTFT (Time To First Token)** mede o prefill (+ qualquer fila/latência de rede antes dele). **Tokens/segundo** mede a velocidade do decode. Um prompt longo (mais texto de entrada) aumenta o TTFT porque há mais pra processar antes de começar a escrever; o tamanho da *resposta* é que afeta quantos tokens o decode precisa gerar.

**Como o benchmark mede isso na prática:** a chamada à API usa `stream: True` (a resposta chega em pedacinhos, não tudo de uma vez) — o cronômetro roda desde o envio do prompt até o primeiro pedaço de texto chegar (isso é o TTFT) e continua até o último pedaço (tempo total). Também é pedido `stream_options: {"include_usage": True}`, que faz a API devolver, ao final, a contagem exata de tokens de entrada/saída processados — sem isso, o benchmark teria que *estimar* o número de tokens (por contagem de palavras, bem menos preciso); quando a API não manda essa informação, o campo `token_count_is_exact` nos dados fica `False`, avisando que aquele valor é aproximado.

## 2. Tensores e parâmetros

Um LLM é, por baixo, uma pilha de operações matriciais (multiplicação de tensores) com pesos (parâmetros) aprendidos no treino. "30 bilhões de parâmetros" significa 30 bilhões de números (pesos) guardados nesses tensores. Mais parâmetros geralmente significa mais capacidade de representar padrões complexos — mas também mais memória (VRAM) e mais computação por token gerado.

## 3. MoE (Mixture of Experts) — por que um modelo "grande" roda numa GPU pequena

Os modelos usados neste projeto (Qwen3-30B-A3B, Qwen3.6-35B-A3B) são **MoE**: em vez de UMA rede densa gigante onde todo parâmetro participa de todo cálculo, o modelo é dividido em vários sub-blocos especializados ("experts"). Pra cada token, um mecanismo de roteamento escolhe só **alguns** experts pra ativar — o resto fica parado naquele passo.

- "30B" = total de parâmetros armazenados (todos os experts somados).
- "A3B" = "Activated 3B" — só ~3 bilhões de parâmetros são realmente usados (ativados) pra gerar cada token específico.

**Consequência prática:** a quantidade de *computação* por token é parecida com a de um modelo denso de 3B (rápido), mas a *capacidade*/qualidade se aproxima de um modelo bem maior, porque o conhecimento total armazenado é de 30B+. E, já que só uma fração pequena precisa estar "ativa" por vez, dá pra fazer truques de engenharia pra manter só os experts realmente usados na memória rápida (VRAM) da GPU, com o resto esperando em RAM — é isso que permite rodar um modelo "de 30-35B" numa placa de vídeo de 8GB, que normalmente só caberia um modelo denso de 7-8B.

## 4. Vulkan vs ROCm — dois jeitos de falar com a mesma GPU

Uma GPU precisa de uma API/driver de baixo nível pra receber instruções de cálculo. Neste projeto, duas ferramentas diferentes rodam no mesmo hardware (AMD RX 7600) por caminhos diferentes:

- **colibri** usa **Vulkan** — uma API gráfica/computação multiplataforma (não é exclusiva da AMD), que funciona em várias GPUs sem precisar dos drivers proprietários completos de cada fabricante.
- **Ollama (nativo)**, neste PC, usa **ROCm** — a stack de computação da própria AMD (equivalente ao CUDA da Nvidia), feita especificamente pra GPUs AMD, geralmente com otimizações mais profundas pra esse hardware específico.

Confirmado no log do systemd (`journalctl -u ollama`), não suposição: `library=ROCm`, `AMD Radeon RX 7600`. Cada motor também decide diferente **o que fazer quando o modelo não cabe inteiro na VRAM**:
- colibri: carrega só os experts do MoE que estão sendo usados naquele momento, trocando via RAM conforme o roteamento muda (estratégia específica pra MoE).
- Ollama/llama.cpp: conta quantas *camadas* da rede cabem na VRAM, carrega essas, e deixa o resto "transbordar" pra rodar na CPU (estratégia genérica, não é ciente de MoE especificamente).

## 5. Por que repetir a medição (estatística básica)

Uma única medida pode vir de sorte ou azar (uma rede congestionada naquele segundo, um GC do servidor, etc.). Repetindo N vezes e calculando:

- **Média**: o valor "central" esperado.
- **Desvio padrão**: o quanto os valores variam em torno da média — `sqrt(soma((x_i - média)²) / (N-1))`.

...dá pra diferenciar "esse executor é consistentemente mais rápido" de "esse executor teve um resultado bom uma vez". Quanto maior o N, menor o erro padrão da média (cai com `1/sqrt(N)`) — por isso usamos N=20 no grupo principal (4x mais que o artigo acadêmico citado, que usou N=5).

## 6. Arquitetura da malha (gateway, aliases, roteamento)

Em vez de cada aplicação cliente precisar saber o endereço/chave de cada provedor de LLM, existe **um gateway único** (LiteLLM) no meio. O cliente manda a requisição pro gateway usando um **alias** (um nome lógico, tipo `colibri/qwen3.6-35b-a3b`), e o gateway traduz isso pro `model`/`api_base`/`api_key` reais do backend. Vantagem: trocar de provedor é mudar uma linha de configuração no gateway, nenhum cliente precisa saber.

**Fallback** (removido nesta malha em 02/12, por decisão do usuário): o gateway podia, antes, redirecionar automaticamente uma chamada pra outro alias se o primeiro falhasse — útil pra disponibilidade, mas perigoso pra benchmark (um resultado pode vir de um backend diferente do que você pensa que mediu, como aconteceu com o Kaggle dormindo).

**Cooldown** (`allowed_fails`/`cooldown_time`): depois de N falhas seguidas, o gateway "desiste" temporariamente de um alias por um tempo, pra não martelar um backend que já está com problema. Útil em produção, mas pode amplificar 1 erro isolado em dezenas de falhas se o cliente não esperar o cooldown passar antes de tentar de novo (foi exatamente o que aconteceu no benchmark — documentado como achado metodológico).

## 7. SLM (Small Language Model) e aplicabilidade em robótica

"SLM" é só um LLM pequeno o suficiente (tipicamente abaixo de ~7B parâmetros densos) pra rodar em hardware modesto — incluindo, em tese, embarcado dentro de um robô, sem depender de internet/nuvem. O artigo citado (SEMISH/SBC) testou exatamente isso: Phi-3 Mini (3,8B) rodando só em CPU, sem GPU, num PC comum, pra um sistema de robótica educacional com voz. A pergunta que isso levanta pro nosso projeto: dos modelos que testamos, qual seria realmente viável de embarcar fisicamente num robô (latência, consumo de energia, footprint), em vez de depender de nuvem/Kaggle?

## Referência completa (citação)

> "Educational Robotics With On-Device AI: An Interactive System Based on the Phi-3 Mini Small Language Model Running on Conventional Hardware" — SEMISH/SBC (Sociedade Brasileira de Computação).
