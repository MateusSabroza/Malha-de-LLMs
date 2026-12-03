"""Conjunto de prompts padronizado do benchmark: curto, medio e longo.

A ideia de ter 3 tamanhos e separar dois efeitos diferentes:
- Prompt curto/medio: domina o tempo de DECODE (gerar token por token).
- Prompt longo (~15k tokens): domina o tempo de PREFILL (processar o
  contexto de entrada antes de gerar a primeira palavra) - e exatamente
  a medida que a Fase 4 do projeto da malha deixou pendente.

O texto do prompt longo e gerado repetindo um paragrafo neutro escrito do
zero (sem copiar nenhum texto protegido por direitos autorais) ate chegar
perto do tamanho alvo. A contagem e aproximada (por caracteres, ~4 por
token em portugues/ingles) - nao e a contagem exata do tokenizer de cada
modelo, e o benchmark deixa isso explicito em vez de fingir precisao.
"""

SHORT_PROMPT = "Explique em duas frases o que e uma API REST."

MEDIUM_PROMPT = """\
Voce e um assistente tecnico. Um colega pediu ajuda para entender a
diferenca entre um banco de dados relacional e um banco de dados
orientado a documentos. Ele ja sabe o que e uma tabela e uma linha, mas
nunca trabalhou com bancos NoSQL. Explique, em poucos paragrafos, as
principais diferencas de modelo de dados, quando cada um costuma ser mais
adequado, e cite um exemplo de sistema real de cada categoria. Termine com
uma recomendacao pratica para um projeto pequeno que precisa decidir entre
os dois agora.
"""

_FILLER_PARAGRAPH = (
    "Um sistema distribuido precisa lidar com atrasos de rede, falhas "
    "parciais e nos que saem do ar sem aviso. Um bom projeto assume que "
    "qualquer chamada remota pode falhar, define um comportamento claro de "
    "retentativa e usa timeouts explicitos em vez de esperar para sempre. "
    "Monitoramento honesto importa mais do que otimismo: metricas de "
    "latencia, taxa de erro e saturacao de recursos revelam problemas "
    "antes que o usuario final perceba. "
)


def build_long_prompt(target_chars: int = 62000) -> str:
    """Repete o paragrafo neutro acima ate passar de target_chars, depois
    adiciona a pergunta real no final (pra garantir que o modelo precisa
    "ler" o contexto inteiro antes de responder, nao so a ultima frase)."""
    repeats = target_chars // len(_FILLER_PARAGRAPH) + 1
    body = _FILLER_PARAGRAPH * repeats
    question = (
        "\n\nCom base no texto acima, resuma em uma frase a ideia central "
        "sobre como projetar sistemas distribuidos de forma realista."
    )
    return body + question


LONG_PROMPT = build_long_prompt()

PROMPTS = {
    "curto": SHORT_PROMPT,
    "medio": MEDIUM_PROMPT,
    "longo": LONG_PROMPT,
}
