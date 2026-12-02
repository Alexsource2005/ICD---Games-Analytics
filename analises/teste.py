import re
import numpy as np
import pandas as pd
import os
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats

DIRETORIO_ANA = os.path.dirname(os.path.abspath(__file__))
PASTA_RAIZ = os.path.dirname(DIRETORIO_ANA)
DIRETORIO_PROCESSED = os.path.join(PASTA_RAIZ, "dados", "processed")

df = pd.read_csv(os.path.join(DIRETORIO_PROCESSED, "tabela_comparativa_jogos.csv"), encoding="utf-8-sig")
df.columns = df.columns.str.strip()

# Define uma função que converte um texto de preço em número
def preco(s):
    if pd.isna(s): return np.nan
    s = str(s)
    if "Grátis" in s: return 0.0
    s = s.split("(")[0].replace("R$", "").replace(".", "").replace(",", ".").strip()
    try: return float(s)
    except ValueError: return np.nan # "Indisponível na época"

# Define uma função que extrai o percentual de desconto de um texto de preço
def desconto(s):
    m = re.search(r"\(-(\d+)%\)", str(s))
    return int(m.group(1)) if m else 0

# Define uma função que converte a faixa de donos "10,470 - 17,450" no ponto médio da faixa
def donos(s):
    if "-" not in str(s): return np.nan # "Desconhecido"
    lo, hi = [int(x.replace(",", "")) for x in s.split(" - ")]
    # Devolve a média entre o limite inferior e o superior
    return (lo + hi) / 2

# Cria colunas numéricas de preço para cada loja, aplicando a função preco() em cada linha
for c in ["Preço Steam", "Preço Epic", "Preço GOG"]:
    df[c + " (num)"] = df[c].apply(preco)

#cria a coluna com o preço da Steam durante a gratuicidade da Epic, já como número
df["preco_steam_gratis"] = df["Preço Steam Durante Data de Aquisição Gratuita Epic"].apply(preco)
# Cria a coluna com o percentual de desconto da Steam nessa mesma época
df["desconto_steam"] = df["Preço Steam Durante Data de Aquisição Gratuita Epic"].apply(desconto)

# Pega a coluna de variação de vendas
df["var_vendas"] = pd.to_numeric(
    df["Variação Vendas Steam Durante Data de Aquisição Gratuita Epic"].str.replace("%", "").str.replace("+", ""), errors="coerce"
) # "Indisponivel" -> NaN

# Converte a faixa de donos para o ponto médio numérico
df["donos_medio"] = df["Estimativa Donos Steam"].apply(donos)
# Crua o log10 dos donos, que deixa a distribuição menos assimétrica
df["log_donos"] = np.log10(df["donos_medio"])

#Converte a data de lançamento (texto dd/mm/aaaa) para data de verdade; erros viram NaT (data ausente)
df["lancamento"] = pd.to_datetime(df["Data de lançamento"], dayfirst=True, errors="coerce")
df["ano"] = df["lancamento"].dt.year

# Separa o período gratuito em duas colunas: início e fim
datas = df["Data Aquisição Gratuita Epic"].str.split(" - ", expand=True)
# Cibverte o início do período gratuito para data
df["gratis_inicio"] = pd.to_datetime(datas[0], dayfirst=True, errors="coerce")
# Cria uma coluna True/False indicando se o jogo ficou gratuito na Epic
df["foi_gratis_epic"] = df["gratis_inicio"].notna()


# Pergunta 1

v = df["var_vendas"].dropna()
print(v.describe())

stat, p = stats.wilcoxon(v)
print(f"Wilcoxon: p = {p:.4g}")

fig, ax = plt.subplots(1, 2, figsize=(12, 4))
sns.histplot(v.clip(upper=300), bins=40, ax=ax[0])
ax[0].axvline(0, color="red", ls="--")
ax[0].set_title("Variação de vendas na Steam (Valores acima de 300% agrupados)")
ax[0].set_xlabel("Variação (%)")
ax[0].set_ylabel("Jogos")
sns.boxplot(x=v, ax=ax[1], showfliers=False)
ax[1].axvline(0, color="red", ls="--")
ax[1].set_title("Boxplot da variação (sem outliers)")
ax[1].set_xlabel("Variação: (%)")
ax[1].set_ylabel("Jogos")


plt.tight_layout()
plt.show()