"""Experimento: reconhecimento de imagem (CNN) nos dados públicos do CD36, para comparar com
`tools/experimento_cd36.py` (catálogo de 15 algoritmos sobre a curva como série numérica).

Ideia testada (ver `claude/artigos-modelos-publicados.md`): em vez da curva como série, reconstruir o
espaço de fase do sinal — i(t) × i(t+atraso), como no PSRCNN citado em ADMA-37-2417520 — e rasterizar
essa reconstrução numa imagem N×N, treinando uma CNN pequena para branco × RNA.

Precisa do extra opcional "experimentos" (só para este teste; não entra no deploy, que não precisa de
rede neural pesada na VPS da Resiquant):

    pip install -e .[experimentos]
    git clone --depth 1 https://github.com/miralab-ai/biosensors-AI /tmp/biosensors-AI
    python tools/experimento_imagem_cnn.py /tmp/biosensors-AI

Mesmas duas tarefas e os mesmos dois cenários de grupo do experimento_cd36.py (para comparar lado a
lado) e a mesma validação por grupo (eletrodo) do resto do pipeline — ver `fiep.modelagem._dobras`.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from experimento_cd36 import ler
from fiep.modelagem import metricas

N_PIXELS = 32           # lado da imagem
ATRASO = 3              # pontos de atraso na reconstrução do espaço de fase
SEED = 42


def para_imagem(i: np.ndarray, atraso: int = ATRASO, n: int = N_PIXELS) -> np.ndarray:
    """Reconstrução do espaço de fase i(t) × i(t+atraso), rasterizada numa imagem n×n (0/1)."""
    x, y = i[:-atraso], i[atraso:]
    amp = max(float(np.ptp(i)), 1e-9)
    xb = np.clip(((x - i.min()) / amp * (n - 1)).astype(int), 0, n - 1)
    yb = np.clip(((y - i.min()) / amp * (n - 1)).astype(int), 0, n - 1)
    img = np.zeros((n, n), dtype="float32")
    img[yb, xb] = 1.0
    return img


class _CNNPequena:
    """2 conv + maxpool, bem pequena (poucos eletrodos nos dados reais do FIEP)."""

    def __new__(cls):
        import torch.nn as nn

        class Rede(nn.Module):
            def __init__(self):
                super().__init__()
                self.conv = nn.Sequential(
                    nn.Conv2d(1, 8, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
                    nn.Conv2d(8, 16, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
                )
                lado = N_PIXELS // 4
                self.fc = nn.Sequential(nn.Flatten(), nn.Linear(16 * lado * lado, 32), nn.ReLU(),
                                        nn.Linear(32, 1))

            def forward(self, x):
                return self.fc(self.conv(x)).squeeze(-1)

        return Rede()


def _treinar_cnn(X: np.ndarray, y: np.ndarray, epocas: int = 200, seed: int = SEED):
    import torch

    torch.set_num_threads(1)     # rede e dados minúsculos: várias threads só trazem contenção (~10x mais lento)
    torch.manual_seed(seed)
    modelo = _CNNPequena()
    otim = torch.optim.Adam(modelo.parameters(), lr=1e-3)
    # classes balanceadas (como class_weight="balanced" no resto do catálogo): sem isso a rede só
    # aprende a prever a classe majoritária quando branco e RNA estão desbalanceados.
    pos_weight = torch.tensor([(y == 0).sum() / max((y == 1).sum(), 1)], dtype=torch.float32)
    perda = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    Xt = torch.tensor(X).unsqueeze(1)
    yt = torch.tensor(y, dtype=torch.float32)
    modelo.train()
    for _ in range(epocas):
        otim.zero_grad()
        perda(modelo(Xt), yt).backward()
        otim.step()
    return modelo


def _prever_cnn(modelo, X: np.ndarray) -> np.ndarray:
    import torch

    modelo.eval()
    with torch.no_grad():
        return torch.sigmoid(modelo(torch.tensor(X).unsqueeze(1))).numpy()


def avaliar(df: pd.DataFrame, grupo_col: str, seed: int = SEED) -> dict:
    """Balanced accuracy / ROC AUC da CNN, validação cruzada por grupo (como o resto do pipeline)."""
    from sklearn.model_selection import StratifiedGroupKFold

    y = (df["tipo"] == "rna").to_numpy(int)
    grupos = df[grupo_col].astype(str).to_numpy()
    X = np.stack([para_imagem(np.asarray(i, float)) for i in df["current_ua"]])
    n_grupos = len(set(grupos))
    k = min(5, n_grupos) if n_grupos >= 3 else max(2, min(5, int(np.bincount(y, minlength=2).min())))
    p = np.full(len(y), np.nan)
    for tr, te in StratifiedGroupKFold(n_splits=k, shuffle=True, random_state=seed).split(X, y, grupos):
        if len(set(y[tr])) < 2:                        # dobra de treino com uma classe só
            p[te] = float(y[tr][0])
            continue
        p[te] = _prever_cnn(_treinar_cnn(X[tr], y[tr], seed=seed), X[te])
    return metricas(y, p)


def main(pasta: str) -> None:
    base = ler(Path(pasta))
    res = []
    for tarefa, df in [("branco x todas", base), ("branco x <= 0,05 ng/mL", base[base.concentracao <= 0.05])]:
        for cenario, grupo in [("arquivo = eletrodo", "arquivo"), ("repetição = eletrodo", "rep")]:
            m = avaliar(df, grupo)
            res.append({"tarefa": tarefa, "grupo": cenario, "BA_cv": m["balanced_accuracy"],
                        "roc_auc": m["roc_auc"]})
    pd.set_option("display.width", 300)
    print(pd.DataFrame(res).round(3).to_string(index=False))
    print("\nCompare com `python tools/experimento_cd36.py` (catálogo de 15 algoritmos sobre a curva).")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/biosensors-AI")
