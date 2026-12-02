# Um jogo ficar gratuito na Epic influencia seu volume de vendas na Steam?

import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats

v = df["var_vendas"].dropna()
print(v.describe())

stat, p = stats.wilcoxon(v)
print(f"Wilcoxon: p = {p:.4g}")

fig, ax = plt.subplots(1, 2, figsize=(12, 4))
sns.histplot(v.clip(upper=300), bins=40, ax=ax[0])
ax[0].axvline(0, color="red", ls="--")
ax[0].set_title("Variação de vendas na Steam (Valores acima de 300% agrupados)")
ax[0].set_xlabel("Variação (%)")
ax[0].set_ylabel("Contagem")
sns.boxplot(x=v, ax=ax[1], showfliers=False)
ax[1].axvline(0, color="red", ls="--")
ax[1].set_title("Boxplot da variação (sem outliers)")
ax[1].set_xlabel("Variação: (%)")
ax[1].set_ylabel("Contagem")


plt.tight_layout()
plt.show()