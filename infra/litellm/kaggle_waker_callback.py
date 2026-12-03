"""
Callback registrado em litellm_settings.callbacks (config.yaml) como
"kaggle_waker_callback.kaggle_waker_logger". Dispara o kaggle-waker quando
uma chamada ao model_group "executor-kaggle" falha, pra acordar o Kaggle
sob demanda em vez de esperar alguém rodar `kaggle-up` à mão.
"""

import httpx
from litellm.integrations.custom_logger import CustomLogger
from litellm.proxy.common_utils.callback_utils import (
    get_model_group_from_litellm_kwargs,
)

WAKER_URL = "http://kaggle-waker:8000/wake"
WATCHED_MODEL_GROUP = "executor-kaggle"


class KaggleWakerLogger(CustomLogger):
    async def async_log_failure_event(self, kwargs, response_obj, start_time, end_time):
        model_group = get_model_group_from_litellm_kwargs(kwargs)
        if model_group != WATCHED_MODEL_GROUP:
            return
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(WAKER_URL)
        except Exception:
            # best-effort: nunca deixa o proxy cair por causa do waker estar fora
            pass


kaggle_waker_logger = KaggleWakerLogger()
