"""Experimento: o pipeline do FIEP nos dados públicos do imunossensor de CD36.

Dados: https://github.com/miralab-ai/biosensors-AI (licença MIT; Yeke et al. 2026, Biosensors and
Bioelectronics: X 28:100733). SPCE + ferricianeto 5 mM, DPV; 12 concentrações (0–25 ng/mL) × 5 repetições.
Mesmo princípio do genossensor: o alvo bloqueia a sonda e o pico cai. Os dados NÃO vão para este repositório.

    git clone --depth 1 https://github.com/miralab-ai/biosensors-AI /tmp/biosensors-AI
    python tools/experimento_cd36.py /tmp/biosensors-AI

Tarefas: branco × qualquer concentração, e branco × concentrações baixas (≤ 0,05 ng/mL, perto do LOD clássico de
0,034 ng/mL). O artigo não diz se as 5 repetições são eletrodos diferentes, então há dois cenários de grupo:
cada arquivo um eletrodo (otimista) e o número da repetição como eletrodo (5 grupos). Para cada um, sem e com
aumento de dados (mistura). Saída: melhor acurácia balanceada por representação e a média dos 15 algoritmos.
"""
import re
import sys
from pathlib import Path

import pandas as pd

from fiep import modelagem as m


def ler(pasta: Path) -> pd.DataFrame:
    linhas = []
    for f in sorted((pasta / "data" / "lab_measurements").glob("*/*.xlsx")):
        d = pd.read_excel(f, header=None, skiprows=2).iloc[:, :2].dropna().astype(float)
        conc = float(re.match(r"([\d.]+)", f.parent.name).group(1))
        linhas.append({"arquivo": f.name, "rep": re.search(r"(\d)\s*\.xlsx$", f.name).group(1),
                       "concentracao": conc, "tipo": "branco" if conc == 0 else "rna", "qc_flag": None,
                       "potential_v": d[0].tolist(), "current_ua": d[1].tolist()})
    return pd.DataFrame(linhas)


def main(pasta: str) -> None:
    base = ler(Path(pasta))
    res = []
    for tarefa, df in [("branco x todas", base), ("branco x <= 0,05 ng/mL", base[base.concentracao <= 0.05])]:
        for cenario, grupo in [("arquivo = eletrodo", "arquivo"), ("repetição = eletrodo", "rep")]:
            for aumento in (False, True):
                c = m.treinar(df.assign(eletrodo_id=df[grupo]), aumento=aumento, seed=42)["cartao"]
                pl = pd.DataFrame(c["placar"])
                res.append({"tarefa": tarefa, "grupo": cenario, "aumento": aumento,
                            "vencedor": f"{c['representacao']} + {c['algoritmo']}",
                            "BA_cv": c["metricas_cv"]["balanced_accuracy"],
                            "BA_teste": (c["metricas_teste"] or {}).get("balanced_accuracy"),
                            **{f"melhor_{k}": v for k, v in pl.groupby("representacao")["balanced_accuracy"].max().items()},
                            **{f"media_{k}": v for k, v in pl.groupby("representacao")["balanced_accuracy"].mean().items()
                               if k in ("curva", "janela")}})
    pd.set_option("display.width", 300)
    print(pd.DataFrame(res).round(3).to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/biosensors-AI")
