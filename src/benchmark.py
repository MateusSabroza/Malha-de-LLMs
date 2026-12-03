"""Roda o benchmark de verdade contra o gateway da malha de LLMs.

Pra cada executor (ver EXECUTORS/EXPLORATORY_EXECUTOR_CONFIGS em config.py) e
cada prompt (ver prompts.py), manda requisicoes com streaming ligado, medindo:
  - tempo ate o primeiro token chegar (TTFT) - aproxima o tempo de PREFILL
  - tempo total da resposta
  - tokens de saida (do campo "usage" da API quando disponivel; senao, uma
    contagem aproximada por palavras, marcada como tal)

Cada resultado (sucesso ou erro) e gravado em data/results.jsonl assim que
termina - se o script for interrompido no meio, o que ja rodou nao se perde.

ATENCAO antes de rodar:
  - GATEWAY_API_KEY precisa estar no .env (nunca commitar o .env real).
  - O executor "ollama-kaggle/qwen3-30b-a3b" so mede o Kaggle de verdade se
    ele estiver ACORDADO antes de comecar (rode `kaggle-up` e confirme antes).
    Sem fallback configurado no gateway (removido 02/12), se o Kaggle estiver
    dormindo a chamada falha direto - o que e bom pra esse benchmark (erro
    visivel em vez de fallback silencioso contaminando o resultado).
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import config
from .prompts import PROMPTS

RESULTS_PATH = Path(__file__).resolve().parents[1] / "data" / "results.jsonl"


def run_one_trial(executor_config: dict, prompt_name: str, prompt_text: str) -> dict:
    """Manda uma requisicao com streaming e mede TTFT/tempo total/tokens.

    executor_config: dict com "label" (nome usado nos resultados/graficos),
    "base_url", "api_key" e "model" (nome real mandado na requisicao).
    """
    label = executor_config["label"]
    body = {
        "model": executor_config["model"],
        "messages": [{"role": "user", "content": prompt_text}],
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    headers = {
        "Authorization": f"Bearer {executor_config['api_key']}",
        "Content-Type": "application/json",
    }

    record = {
        "executor": label,
        "prompt_name": prompt_name,
        "prompt_chars": len(prompt_text),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    start = time.monotonic()
    ttft = None
    completion_text_parts = []
    usage = None

    try:
        with requests.post(
            f"{executor_config['base_url']}/chat/completions",
            headers=headers,
            json=body,
            stream=True,
            timeout=180,
        ) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"):
                    continue
                payload = line[len("data:") :].strip()
                if payload == "[DONE]":
                    break
                chunk = json.loads(payload)
                if chunk.get("usage"):
                    usage = chunk["usage"]
                choices = chunk.get("choices") or []
                if choices:
                    delta = choices[0].get("delta", {})
                    content = delta.get("content")
                    if content:
                        if ttft is None:
                            ttft = time.monotonic() - start
                        completion_text_parts.append(content)
        total_seconds = time.monotonic() - start

        completion_text = "".join(completion_text_parts)
        if usage and usage.get("completion_tokens"):
            completion_tokens = usage["completion_tokens"]
            prompt_tokens = usage.get("prompt_tokens")
            token_count_is_exact = True
        else:
            # fallback aproximado (a API nao devolveu "usage") - contagem por
            # palavras, claramente marcada como estimativa, nao contagem real
            # do tokenizer do modelo.
            completion_tokens = len(completion_text.split())
            prompt_tokens = None
            token_count_is_exact = False

        record.update(
            {
                "ok": True,
                "ttft_seconds": ttft,
                "total_seconds": total_seconds,
                "completion_tokens": completion_tokens,
                "prompt_tokens": prompt_tokens,
                "token_count_is_exact": token_count_is_exact,
                "tokens_per_second_overall": (
                    completion_tokens / total_seconds if total_seconds > 0 else None
                ),
                "tokens_per_second_decode": (
                    (completion_tokens - 1) / (total_seconds - ttft)
                    if ttft is not None and total_seconds > ttft and completion_tokens > 1
                    else None
                ),
            }
        )
    except Exception as exc:  # noqa: BLE001 - queremos registrar qualquer falha e seguir pro proximo trial
        record.update({"ok": False, "error": f"{type(exc).__name__}: {exc}"})

    return record


def append_result(record: dict) -> None:
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(RESULTS_PATH, "a") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


# O gateway da malha tem allowed_fails=1 / cooldown_time=120s (router_settings
# do LiteLLM): um unico erro de rede coloca o alias inteiro "em cooldown" por
# 120s, e qualquer chamada nesse meio tempo volta com 429 (nao e um erro novo,
# e o MESMO erro batendo de novo). Ja aconteceu na pratica: 1 erro real
# derrubou 44 tentativas seguidas em cascata, porque o script tentava de novo
# sem esperar. RETRY_WAIT_SECONDS > 120 garante que o cooldown ja passou antes
# da proxima tentativa.
RETRY_WAIT_SECONDS = 130
MAX_RETRIES = 3
PAUSE_BETWEEN_CALLS_SECONDS = 2  # respiro entre chamadas, evita martelar o backend


def run_one_trial_with_retry(executor_config: dict, prompt_name: str, prompt_text: str) -> dict:
    """Como run_one_trial, mas tenta de novo (esperando o cooldown passar) se
    o erro for rate-limit (429) - ver RETRY_WAIT_SECONDS acima."""
    for attempt in range(MAX_RETRIES):
        record = run_one_trial(executor_config, prompt_name, prompt_text)
        if record.get("ok") or "429" not in str(record.get("error", "")):
            return record
        print(
            f"  429 (cooldown do gateway) - esperando {RETRY_WAIT_SECONDS}s antes de "
            f"tentar de novo (tentativa {attempt + 1}/{MAX_RETRIES})",
            flush=True,
        )
        time.sleep(RETRY_WAIT_SECONDS)
    return record


def run_group(executor_configs: list, repeats: int, group_name: str) -> None:
    total = len(executor_configs) * len(PROMPTS) * repeats
    done = 0
    for executor_config in executor_configs:
        for prompt_name, prompt_text in PROMPTS.items():
            for repeat in range(repeats):
                record = run_one_trial_with_retry(executor_config, prompt_name, prompt_text)
                record["repeat_index"] = repeat
                append_result(record)
                done += 1
                status = "ok" if record.get("ok") else f"ERRO: {record.get('error')}"
                print(
                    f"[{group_name} {done}/{total}] {executor_config['label']} / "
                    f"{prompt_name} / rep {repeat + 1} -> {status}",
                    flush=True,
                )
                time.sleep(PAUSE_BETWEEN_CALLS_SECONDS)


def run_all() -> None:
    """Roda o grupo CORE (N=BENCHMARK_REPEATS) e depois o EXPLORATORIO
    (N=EXPLORATORY_REPEATS, menor - mantem viavel em tempo com mais executores)."""
    run_group(config.EXECUTORS, config.BENCHMARK_REPEATS, "core")
    run_group(config.EXPLORATORY_EXECUTOR_CONFIGS, config.EXPLORATORY_REPEATS, "exploratorio")


if __name__ == "__main__":
    run_all()
